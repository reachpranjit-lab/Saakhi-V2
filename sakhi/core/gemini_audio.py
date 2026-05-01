"""
Gemini 2.0 Flash Audio bidirectional streaming — with multi-key rotation.

Wraps `google.genai`'s Live API. Audio goes in, audio comes out.
Auto-rotates through up to 4 API keys when one hits the free-tier rate limit.
"""
from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from typing import Any, AsyncIterator, Callable

from config.persona import build_system_prompt
from config.settings import settings
from utils.key_rotator import KeyRotator
from utils.logger import log


class GeminiAudioSession:
    """One live audio session with Gemini, resilient across keys."""

    def __init__(
        self,
        on_audio: Callable[[bytes], None],
        on_text: Callable[[str], None] | None = None,
        on_turn_complete: Callable[[], None] | None = None,
    ) -> None:
        self.on_audio = on_audio
        self.on_text = on_text or (lambda _t: None)
        self.on_turn_complete = on_turn_complete or (lambda: None)

        self.rotator = KeyRotator(settings.gemini_api_keys, name="gemini")
        self._client: Any = None
        self._session: Any = None
        self._stack: AsyncExitStack | None = None
        self._recv_task: asyncio.Task | None = None
        self._running = False
        # Single-flight reconnect — many parallel send_audio calls can fail at
        # once when the socket dies; we only want one reconnect to actually run.
        self._reconnect_lock = asyncio.Lock()
        self._reconnecting = False
        self._reconnect_attempts = 0
        self._max_reconnect_attempts = 3

    @property
    def is_alive(self) -> bool:
        """True only while the live session is actually open and usable."""
        return bool(self._running and self._session is not None)

    # ------------------------------------------------------------------
    async def connect(self) -> None:
        if not self.rotator.has_keys():
            raise RuntimeError(
                "No Gemini keys configured. Set GEMINI_API_KEY in .env — "
                "free keys at https://aistudio.google.com/apikey"
            )

        try:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "google-genai not installed. Run: pip install google-genai"
            ) from exc

        # Try each key until one connects.
        last_err: Exception | None = None
        for _ in range(self.rotator.size()):
            key = self.rotator.current()
            if not key:
                break
            try:
                await self._open_session(genai, types, key)
                self.rotator.mark_success()
                return
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                if _is_rate_limit(exc):
                    log.warning("Gemini key exhausted, rotating. ({})", exc)
                    self.rotator.mark_exhausted()
                    continue
                raise

        raise RuntimeError(f"All Gemini keys unusable: {last_err}")

    async def _open_session(self, genai: Any, types: Any, api_key: str) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

        config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=types.Content(
                parts=[types.Part.from_text(text=build_system_prompt())]
            ),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=settings.gemini_voice
                    )
                )
            ),
        )

        self._stack = AsyncExitStack()
        session_ctx = self._client.aio.live.connect(
            model=settings.gemini_model, config=config
        )
        self._session = await self._stack.enter_async_context(session_ctx)
        self._running = True
        self._recv_task = asyncio.create_task(self._receive_loop(), name="gemini-recv")
        log.info("Gemini live session connected ({}).", settings.gemini_model)

    # ------------------------------------------------------------------
    async def send_audio(self, pcm16_bytes: bytes) -> None:
        """Stream a chunk of microphone PCM (16-bit, mono, 16 kHz) to Gemini."""
        if not self._session or not self._running:
            return
        try:
            from google.genai import types  # type: ignore[import-not-found]

            blob = types.Blob(data=pcm16_bytes, mime_type="audio/pcm;rate=16000")
            # Modern Live API: use `audio=` (the legacy `media=` / `media_chunks`
            # field was deprecated and now causes a 1007 close).
            await self._session.send_realtime_input(audio=blob)
        except Exception as exc:  # noqa: BLE001
            # Mark the session dead IMMEDIATELY so the dozens of in-flight
            # send_audio coroutines short-circuit at the early check above
            # instead of spamming hundreds of identical warnings.
            self._running = False

            if _is_rate_limit(exc):
                log.warning("Gemini rate-limited mid-stream; rotating + reconnecting. ({})", exc)
                self.rotator.mark_exhausted()
                asyncio.create_task(self._reconnect(rotate=True))
            elif _is_connection_drop(exc):
                # 1011 keepalive timeout, 1006 abnormal close, "no close frame", etc.
                # Network blip / server hiccup — same key still valid.
                log.warning("Gemini socket dropped ({}); reconnecting...", exc)
                asyncio.create_task(self._reconnect(rotate=False))
            else:
                log.warning("Audio send failed ({}); reconnecting...", exc)
                asyncio.create_task(self._reconnect(rotate=False))

    async def send_text(self, text: str) -> None:
        if not self._session:
            return
        try:
            await self._session.send_client_content(
                turns={"role": "user", "parts": [{"text": text}]},
                turn_complete=True,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Text send failed: {}", exc)

    async def _reconnect(self, *, rotate: bool = False) -> None:
        """
        Close the current session and open a fresh one.

        Single-flight: if another coroutine is already reconnecting, just wait
        for it to finish so we don't open N parallel sockets when N audio sends
        fail back-to-back. After too many rapid failures we give up and let
        the STT fallback take over.
        """
        if self._reconnecting:
            async with self._reconnect_lock:
                return
        async with self._reconnect_lock:
            self._reconnecting = True
            try:
                if self._reconnect_attempts >= self._max_reconnect_attempts:
                    log.error(
                        "Gemini reconnect gave up after {} attempts. "
                        "Falling back to STT + Groq voice mode.",
                        self._reconnect_attempts,
                    )
                    return

                self._reconnect_attempts += 1
                # Small back-off so we don't hammer the API on a flaky network.
                await asyncio.sleep(min(2 ** self._reconnect_attempts, 8))

                await self.close()
                if rotate:
                    self.rotator.advance()
                try:
                    await self.connect()
                    self._reconnect_attempts = 0  # success — reset counter
                except Exception as exc:  # noqa: BLE001
                    log.error("Gemini reconnect failed: {}", exc)
            finally:
                self._reconnecting = False

    # ------------------------------------------------------------------
    async def _receive_loop(self) -> None:
        assert self._session is not None
        try:
            async for message in self._iter_messages():
                await self._dispatch(message)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            log.error("Gemini receive loop error: {}", exc)
            self._running = False
            # Try once to recover transparent socket drops (1011/1006 etc.)
            # so the user doesn't have to restart the app for a network blip.
            if _is_connection_drop(exc):
                asyncio.create_task(self._reconnect(rotate=False))
        finally:
            log.debug("Gemini receive loop ended.")

    async def _iter_messages(self) -> AsyncIterator[Any]:
        # session.receive() yields a stream of LiveServerMessage objects.
        async for msg in self._session.receive():
            yield msg

    async def _dispatch(self, msg: Any) -> None:
        data = getattr(msg, "data", None)
        if data:
            self.on_audio(data)

        text = getattr(msg, "text", None)
        if text:
            self.on_text(text)

        server_content = getattr(msg, "server_content", None)
        if server_content is not None and getattr(server_content, "turn_complete", False):
            self.on_turn_complete()

    # ------------------------------------------------------------------
    async def close(self) -> None:
        self._running = False
        if self._recv_task:
            self._recv_task.cancel()
            try:
                await self._recv_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._recv_task = None
        if self._stack:
            try:
                await self._stack.aclose()
            except Exception as exc:  # noqa: BLE001
                log.debug("Stack close warn: {}", exc)
            self._stack = None
        # Explicitly close the underlying genai client so its async transport
        # tasks don't leak as "Task was destroyed but it is pending".
        if self._client is not None:
            try:
                aclose = getattr(self._client, "aclose", None)
                if aclose is not None:
                    res = aclose()
                    if asyncio.iscoroutine(res):
                        await res
            except Exception as exc:  # noqa: BLE001
                log.debug("Client close warn: {}", exc)
            self._client = None
        self._session = None
        log.info("Gemini live session closed.")


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate", "quota", "exhausted", "exceeded"))


def _is_connection_drop(exc: Exception) -> bool:
    """Server-side socket close that's NOT a quota issue (network blip / idle)."""
    msg = str(exc).lower()
    tokens = (
        "1011",            # internal error / keepalive ping timeout
        "1006",            # abnormal closure
        "1001",            # going away
        "keepalive",
        "ping timeout",
        "connection closed",
        "connectionclosed",
        "no close frame",
    )
    return any(tok in msg for tok in tokens)


__all__ = ["GeminiAudioSession"]
