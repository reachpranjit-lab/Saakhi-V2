"""
Voice Activity Detector — wraps webrtcvad for barge-in detection.

Gemini's audio preview handles native VAD server-side, but we use this locally
as a lightweight "is the user speaking right now?" check to pause playback.
"""
from __future__ import annotations

from typing import Any

from config.settings import settings
from utils.logger import log


class VoiceActivityDetector:
    FRAME_MS = 30  # webrtcvad supports 10 / 20 / 30 ms frames

    def __init__(self, aggressiveness: int | None = None) -> None:
        self._vad: Any = None
        try:
            import webrtcvad  # type: ignore[import-not-found]

            self._vad = webrtcvad.Vad(aggressiveness or settings.vad_aggressiveness)
        except Exception as exc:  # noqa: BLE001
            log.warning("VAD disabled ({}); barge-in will fall back to server-side.", exc)

    def is_speech(self, pcm_bytes: bytes, sample_rate: int | None = None) -> bool:
        if not self._vad:
            return False
        rate = sample_rate or settings.sample_rate
        frame_bytes = int(rate * self.FRAME_MS / 1000) * 2  # 16-bit PCM = 2 bytes/sample
        if len(pcm_bytes) < frame_bytes:
            return False
        try:
            return bool(self._vad.is_speech(pcm_bytes[:frame_bytes], rate))
        except Exception:  # noqa: BLE001
            return False


__all__ = ["VoiceActivityDetector"]
