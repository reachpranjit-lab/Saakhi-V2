"""
Gemini gemini-2.5-flash-native-audio-preview-12-2025 Audio bidirectional streaming — with multi-key rotation.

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
            if _is_rate_limit(exc):
                log.warning("Gemini rate-limited mid-stream; rotating + reconnecting.")
                self.rotator.mark_exhausted()
                await self._reconnect()
            else:
                log.warning("Audio send failed: {}", exc)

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

    async def _reconnect(self) -> None:
        """Close current session and open a new one with the next live key."""
        await self.close()
        try:
            await self.connect()
        except Exception as exc:  # noqa: BLE001
            log.error("Gemini reconnect failed: {}", exc)

    # ------------------------------------------------------------------
    async def _receive_loop(self) -> None:
        assert self._session is not None
        try:
            async for message in self._iter_messages():
                await self._dispatch(message)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            # Server closed the socket (e.g. 1007 invalid frame). The session
            # is now unusable — flag it so callers can stop pumping audio.
            log.error("Gemini receive loop error: {}", exc)
            self._running = False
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
        self._session = None
        log.info("Gemini live session closed.")


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate", "quota", "exhausted", "exceeded"))


__all__ = ["GeminiAudioSession"]
