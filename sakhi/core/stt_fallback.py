"""
STT fallback — bridge for when Gemini live audio is down.

Listens passively to mic chunks already produced by `AudioRecorder`, detects
end-of-utterance using the VAD, and transcribes the buffered PCM via
`SpeechRecognition` (free Google web recognizer). Emits the recognised text
back to the agent, which routes it to Gemini when the live session is available.

No new mic is opened — we reuse the chunks already streaming through the
PyAudio queue, so this is cheap and doesn't conflict with the wake-word
listener.
"""
from __future__ import annotations

import time
from typing import Any

from audio.vad import VoiceActivityDetector
from config.settings import settings
from utils.logger import log


class STTFallback:
    """Buffers mic chunks → detects utterance end → transcribes."""

    # Tuned for natural conversational pauses.
    SILENCE_AFTER_SPEECH_S = 1.0      # trailing silence that ends an utterance
    MIN_SPEECH_DURATION_S = 0.35      # below this we ignore (likely a click/breath)
    MAX_UTTERANCE_DURATION_S = 15.0   # hard cap to avoid runaway buffers

    def __init__(self, vad: VoiceActivityDetector | None = None) -> None:
        self._vad = vad or VoiceActivityDetector()
        self._buffer = bytearray()
        self._speech_started_at: float | None = None
        self._silence_started_at: float | None = None
        self._recognizer: Any = None
        self._sr_module: Any = None

    # ------------------------------------------------------------------
    def feed(self, chunk: bytes) -> bytes | None:
        """
        Feed a single mic chunk (16 kHz mono PCM16).
        Returns the buffered PCM bytes once an utterance ends, else None.
        """
        if not chunk:
            return None
        is_speech = self._vad.is_speech(chunk)
        now = time.monotonic()

        if is_speech:
            if self._speech_started_at is None:
                # New utterance starting.
                self._speech_started_at = now
                self._buffer = bytearray()
            self._buffer.extend(chunk)
            self._silence_started_at = None
            # Hard cap on utterance length.
            if (now - self._speech_started_at) > self.MAX_UTTERANCE_DURATION_S:
                return self._flush()
            return None

        # Silence.
        if self._speech_started_at is None:
            return None  # nothing to capture yet

        # Capture trailing silence too — recognizers like a small tail.
        self._buffer.extend(chunk)
        if self._silence_started_at is None:
            self._silence_started_at = now

        silence_duration = now - self._silence_started_at
        speech_duration = now - self._speech_started_at
        if (
            silence_duration >= self.SILENCE_AFTER_SPEECH_S
            and speech_duration >= self.MIN_SPEECH_DURATION_S
        ):
            return self._flush()
        return None

    def reset(self) -> None:
        """Drop any partial utterance — call when Gemini comes back alive."""
        self._buffer = bytearray()
        self._speech_started_at = None
        self._silence_started_at = None

    def transcribe(self, pcm_bytes: bytes) -> str:
        """Synchronous network call — invoke from a thread/executor."""
        if not pcm_bytes:
            return ""
        if not self._ensure_recognizer():
            return ""
        try:
            audio = self._sr_module.AudioData(
                pcm_bytes, settings.sample_rate, 2  # 16-bit PCM = 2 bytes/sample
            )
            text = self._recognizer.recognize_google(
                audio, language=settings.stt_fallback_lang
            )
            return (text or "").strip()
        except self._sr_module.UnknownValueError:
            return ""  # silence / not recognised
        except self._sr_module.RequestError as exc:
            log.warning("STT fallback offline ({}). Skipping utterance.", exc)
            return ""
        except Exception as exc:  # noqa: BLE001
            log.debug("STT fallback failed: {}", exc)
            return ""

    # ------------------------------------------------------------------
    def _flush(self) -> bytes:
        buf = bytes(self._buffer)
        self.reset()
        return buf

    def _ensure_recognizer(self) -> bool:
        if self._recognizer is not None:
            return True
        try:
            import speech_recognition as sr  # type: ignore[import-not-found]

            self._sr_module = sr
            self._recognizer = sr.Recognizer()
            self._recognizer.dynamic_energy_threshold = True
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("speech_recognition unavailable ({}); STT fallback off.", exc)
            return False


__all__ = ["STTFallback"]
