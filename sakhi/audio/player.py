"""
Speaker playback via PyAudio.

Accepts raw PCM16 chunks as they arrive from Gemini's audio stream.
Supports interruption (barge-in) through `stop()`.
"""
from __future__ import annotations

import threading
from typing import Any

from config.settings import settings
from utils.logger import log


class AudioPlayer:
    def __init__(self, sample_rate: int = 24000, channels: int = 1) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self._pa: Any = None
        self._stream: Any = None
        self._lock = threading.Lock()
        self._playing = False

    def _ensure_open(self) -> None:
        if self._stream is not None:
            return
        import pyaudio  # lazy

        self._pa = pyaudio.PyAudio()
        self._stream = self._pa.open(
            format=pyaudio.paInt16,
            channels=self.channels,
            rate=self.sample_rate,
            output=True,
            frames_per_buffer=settings.chunk_size,
        )
        log.debug("Speaker open @ {} Hz", self.sample_rate)

    def play_chunk(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes:
            return
        with self._lock:
            self._ensure_open()
            self._playing = True
            try:
                self._stream.write(pcm_bytes)
            except Exception as exc:  # noqa: BLE001
                log.warning("Playback error: {}", exc)

    def stop(self) -> None:
        """Cut off current playback immediately (barge-in)."""
        with self._lock:
            if self._stream:
                try:
                    self._stream.stop_stream()
                    self._stream.close()
                except Exception:  # noqa: BLE001
                    pass
                self._stream = None
            if self._pa:
                try:
                    self._pa.terminate()
                except Exception:  # noqa: BLE001
                    pass
                self._pa = None
            self._playing = False

    @property
    def is_playing(self) -> bool:
        return self._playing


__all__ = ["AudioPlayer"]
