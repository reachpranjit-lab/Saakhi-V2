"""
Gemini Live Audio bidirectional streaming with tool calling.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from config.persona import build_system_prompt
from config.settings import settings
from utils.logger import log


class GeminiAudioSession:
    """One live audio session with Gemini."""

    def __init__(
        self,
        on_audio: Callable[[bytes], None],
        on_text: Callable[[str], None] | None = None,
        on_user_text: Callable[[str], None] | None = None,
        on_turn_complete: Callable[[], None] | None = None,
        on_tool_call: Callable[[str, str, dict], Any] | None = None,
        tools: list[Any] | None = None,
        system_context: str = "",
    ) -> None:
        self.on_audio = on_audio
        self.on_text = on_text or (lambda _t: None)
        self.on_user_text = on_user_text or (lambda _t: None)
        self.on_turn_complete = on_turn_complete or (lambda: None)
        self.on_tool_call = on_tool_call  # (call_id, fn_name, fn_args) -> result
        self.tools = tools or []
        self.system_context = system_context

        self._client: Any = None
        self._session: Any = None

        self._session_task: asyncio.Task | None = None
        self._audio_queue: asyncio.Queue[bytes | None] = asyncio.Queue()

        self._running = False
        self._reconnect_lock = asyncio.Lock()
        self._reconnecting = False
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 10
        self._pending_user_transcript = ""

    @property
    def is_alive(self) -> bool:
        return bool(self._running and self._session is not None)

    # ------------------------------------------------------------------
    async def connect(self) -> None:
        try:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "google-genai not installed. Run: pip install google-genai"
            ) from exc

        await self._open_session(genai, types, settings.require_gemini())

    async def _open_session(self, genai: Any, types: Any, api_key: str) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

        system_prompt = build_system_prompt()
        if self.system_context:
            system_prompt += (
                "\n\nPrivate remembered context. Use silently; do not read it as a report.\n"
                + self.system_context
            )

        transcription = types.AudioTranscriptionConfig()

        config_kwargs: dict[str, Any] = dict(
            response_modalities=["AUDIO"],
            system_instruction=types.Content(
                parts=[types.Part.from_text(text=system_prompt)]
            ),
            input_audio_transcription=transcription,
            output_audio_transcription=transcription,
            speech_config=types.SpeechConfig(
                language_code="hi-IN",
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=settings.gemini_voice
                    )
                )
            ),
        )

        # Only add tools if any are registered — avoids API error on empty list
        if self.tools:
            config_kwargs["tools"] = self.tools

        config = types.LiveConnectConfig(**config_kwargs)

        ready = asyncio.Event()
        self._audio_queue = asyncio.Queue()
        self._running = True

        self._session_task = asyncio.create_task(
            self._session_runner(config, ready),
            name="gemini-session",
        )

        try:
            await asyncio.wait_for(ready.wait(), timeout=15)
        except asyncio.TimeoutError:
            self._running = False
            self._session_task.cancel()
            raise RuntimeError("Timed out waiting for Gemini session to open.")

        log.info("Gemini live session connected ({}).", settings.gemini_model)

    # ------------------------------------------------------------------
    async def _session_runner(self, config: Any, ready: asyncio.Event) -> None:
        try:
            async with self._client.aio.live.connect(
                model=settings.gemini_model, config=config
            ) as session:
                self._session = session
                ready.set()

                await asyncio.gather(
                    self._send_loop(),
                    self._receive_loop(),
                )
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            log.error("Gemini session runner error: {}", exc)
            self._running = False
            if _is_rate_limit(exc):
                log.warning("Gemini rate limit or quota error: {}", exc)
            elif _is_connection_drop(exc):
                asyncio.create_task(self._reconnect())
        finally:
            self._session = None
            log.debug("Gemini session runner exited.")

    # ------------------------------------------------------------------
    async def _send_loop(self) -> None:
        from google.genai import types  # type: ignore[import-not-found]

        while self._running:
            try:
                chunk = await asyncio.wait_for(self._audio_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            if chunk is None:
                break

            try:
                blob = types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                await self._session.send_realtime_input(audio=blob)
            except Exception as exc:  # noqa: BLE001
                self._running = False
                if _is_rate_limit(exc):
                    log.warning("Gemini rate-limited mid-stream; reconnecting with same key. ({})", exc)
                    asyncio.create_task(self._reconnect())
                elif _is_connection_drop(exc):
                    log.warning("Gemini socket dropped ({}); reconnecting...", exc)
                    asyncio.create_task(self._reconnect())
                else:
                    log.warning("Audio send failed ({}); reconnecting...", exc)
                    asyncio.create_task(self._reconnect())
                break

    # ------------------------------------------------------------------
    async def _receive_loop(self) -> None:
        try:
            while self._running:
                try:
                    async for message in self._session.receive():
                        await self._dispatch(message)
                    log.debug("Gemini receive: turn ended, re-arming for next turn.")
                except asyncio.CancelledError:
                    return
                except Exception as exc:  # noqa: BLE001
                    if _is_connection_drop(exc) or _is_rate_limit(exc):
                        raise
                    log.warning("Gemini receive error (non-fatal): {}", exc)
                    await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            log.error("Gemini receive loop fatal error: {}", exc)
            self._running = False
            if _is_connection_drop(exc) or _is_rate_limit(exc):
                asyncio.create_task(self._reconnect())
        finally:
            log.debug("Gemini receive loop ended.")

    async def _dispatch(self, msg: Any) -> None:
        """Route incoming Gemini messages — audio, text, turn_complete, tool_call."""

        # ── Tool call ────────────────────────────────────────────────────────
        tool_call = getattr(msg, "tool_call", None)
        if tool_call is not None:
            await self._handle_tool_call(tool_call)
            return  # tool_call and server_content are mutually exclusive

        server_content = getattr(msg, "server_content", None)
        if server_content is None:
            return

        input_tx = getattr(server_content, "input_transcription", None)
        if input_tx is not None:
            text = (getattr(input_tx, "text", None) or "").strip()
            if text:
                self._pending_user_transcript = text  # keep latest accumulated text; fire on turn_complete

        # ── Audio ────────────────────────────────────────────────────────────
        model_turn = getattr(server_content, "model_turn", None)
        if model_turn is not None:
            for part in getattr(model_turn, "parts", []):
                inline_data = getattr(part, "inline_data", None)
                if inline_data is not None:
                    audio_bytes = getattr(inline_data, "data", None)
                    if audio_bytes:
                        self.on_audio(audio_bytes)

        # ── Text / transcript ────────────────────────────────────────────────
        output_tx = getattr(server_content, "output_transcription", None)
        if output_tx is not None:
            text = (getattr(output_tx, "text", None) or "").strip()
            if text and getattr(output_tx, "finished", False):
                self.on_text(text)

        # ── Turn complete ────────────────────────────────────────────────────
        if getattr(server_content, "turn_complete", False):
            if self._pending_user_transcript:
                pending = self._pending_user_transcript
                self._pending_user_transcript = ""
                self.on_user_text(pending)  # fire once with the final complete transcript
            self.on_turn_complete()

    async def _handle_tool_call(self, tool_call: Any) -> None:
        """Execute each function call and send results back to Gemini."""
        function_calls = getattr(tool_call, "function_calls", [])
        if not function_calls:
            return

        responses = []
        for call in function_calls:
            call_id = getattr(call, "id", "")
            fn_name = getattr(call, "name", "")
            fn_args = dict(getattr(call, "args", {}) or {})

            log.info("Tool call: {}({}) [id={}]", fn_name, fn_args, call_id)

            result: Any = {"error": "No tool handler registered"}
            if self.on_tool_call:
                try:
                    result = self.on_tool_call(call_id, fn_name, fn_args)
                    # Support coroutines returned by async handlers
                    if asyncio.iscoroutine(result):
                        result = await result
                except Exception as exc:  # noqa: BLE001
                    log.warning("Tool '{}' raised: {}", fn_name, exc)
                    result = {"error": str(exc)}

            log.info("Tool result [{}]: {}", fn_name, result)
            responses.append({
                "id": call_id,
                "name": fn_name,
                "response": {"result": result},
            })

        # Send all results back in one message
        try:
            await self._session.send_tool_response(function_responses=responses)
        except Exception as exc:  # noqa: BLE001
            log.warning("send_tool_response failed: {}", exc)

    # ------------------------------------------------------------------
    async def send_audio(self, pcm16_bytes: bytes) -> None:
        if not self._running:
            return
        await self._audio_queue.put(pcm16_bytes)

    async def send_text(self, text: str, context: str | None = None) -> None:
        if not self._session:
            return
        message = text
        if context:
            message = (
                "Private context for Sakhi. Use it silently; do not read it out as a report.\n"
                f"{context}\n\n"
                f"User said: {text}"
            )
        try:
            await self._session.send_client_content(
                turns={"role": "user", "parts": [{"text": message}]},
                turn_complete=True,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Text send failed: {}", exc)

    # ------------------------------------------------------------------
    async def _reconnect(self) -> None:
        if self._reconnecting:
            async with self._reconnect_lock:
                return
        async with self._reconnect_lock:
            self._reconnecting = True
            try:
                while self._reconnect_attempts < self._max_reconnect_attempts:
                    self._reconnect_attempts += 1
                    delay = min(2 ** self._reconnect_attempts, 8)
                    log.warning(
                        "Gemini reconnect attempt {}/{} in {}s.",
                        self._reconnect_attempts,
                        self._max_reconnect_attempts,
                        delay,
                    )
                    await asyncio.sleep(delay)

                    await self.close()
                    try:
                        await self.connect()
                        log.info("Gemini reconnect succeeded.")
                        self._reconnect_attempts = 0
                        return
                    except Exception as exc:  # noqa: BLE001
                        log.error("Gemini reconnect failed: {}", exc)

                log.error(
                    "Gemini reconnect gave up after {} attempts. "
                    "Restart Sakhi or set LLM_PROVIDER=ollama for local mode.",
                    self._reconnect_attempts,
                )
                self._reconnect_attempts = 0
            finally:
                self._reconnecting = False

    # ------------------------------------------------------------------
    async def close(self) -> None:
        self._running = False
        self._pending_user_transcript = ""
        try:
            self._audio_queue.put_nowait(None)
        except asyncio.QueueFull:
            pass

        if self._session_task:
            self._session_task.cancel()
            try:
                await self._session_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._session_task = None

        self._session = None
        if self._client:
            try:
                await self._client.aio.aclose()
            except Exception as exc:  # noqa: BLE001
                log.debug("Gemini async client close warn: {}", exc)
            self._client = None
        log.info("Gemini live session closed.")


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate", "quota", "exhausted", "exceeded"))


def _is_connection_drop(exc: Exception) -> bool:
    msg = str(exc).lower()
    tokens = (
        "1011", "1006", "1001", "keepalive",
        "ping timeout", "connection closed",
        "connectionclosed", "no close frame",
    )
    return any(tok in msg for tok in tokens)


__all__ = ["GeminiAudioSession"]
