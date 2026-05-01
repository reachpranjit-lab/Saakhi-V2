"""
Microphone stream using PyAudio.

Non-blocking: data chunks are pushed into an asyncio.Queue consumed by the agent.
"""
from __future__ import annotations

import asyncio
from typing import Any

from config.settings import settings
from utils.logger import log


class AudioRecorder:
    def __init__(self) -> None:
        self._pa: Any = None
        self._stream: Any = None
        self.queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
        self._loop: asyncio.AbstractEventLoop | None = None

    def _callback(self, in_data: bytes, *_: Any) -> tuple[None, int]:
        # Called in PyAudio's internal thread — marshal back to the asyncio loop.
        if self._loop and not self._loop.is_closed():
            try:
                self._loop.call_soon_threadsafe(self.queue.put_nowait, in_data)
            except asyncio.QueueFull:
                pass  # drop the frame rather than block audio
        import pyaudio  # lazy

        return (None, pyaudio.paContinue)

    async def start(self) -> None:
        import pyaudio  # lazy import — PyAudio init is slow

        self._loop = asyncio.get_running_loop()
        self._pa = pyaudio.PyAudio()
        self._stream = self._pa.open(
            format=pyaudio.paInt16,
            channels=settings.channels,
            rate=settings.sample_rate,
            input=True,
            frames_per_buffer=settings.chunk_size,
            stream_callback=self._callback,
        )
        self._stream.start_stream()
        log.info("Mic open @ {} Hz", settings.sample_rate)

    async def stop(self) -> None:
        if self._stream:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception as exc:  # noqa: BLE001
                log.warning("Mic close warning: {}", exc)
            self._stream = None
        if self._pa:
            self._pa.terminate()
            self._pa = None
        log.info("Mic closed.")


__all__ = ["AudioRecorder"]
