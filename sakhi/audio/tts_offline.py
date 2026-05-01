"""
Offline TTS — perfect for low-end systems and air-gapped use.

Uses pyttsx3, which binds to SAPI5 on Windows. No network, no API keys.
Slightly robotic voice, but instant and free.

Used automatically when:
  - Gemini audio stream fails AND
  - User set LOW_END_MODE=true, OR USER is offline.
"""
from __future__ import annotations

import threading
from typing import Any

from utils.logger import log


class OfflineTTS:
    """Minimal pyttsx3 wrapper — thread-safe `say()` only."""

    def __init__(self, rate: int = 185, volume: float = 0.9) -> None:
        self._engine: Any = None
        self._lock = threading.Lock()
        self._rate = rate
        self._volume = volume

    def _ensure(self) -> bool:
        if self._engine is not None:
            return True
        try:
            import pyttsx3  # type: ignore[import-not-found]

            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", self._rate)
            self._engine.setProperty("volume", self._volume)
            # Prefer a female voice if the OS has one (Zira/Heera/Hazel on Win).
            for voice in self._engine.getProperty("voices") or []:
                name = (getattr(voice, "name", "") or "").lower()
                if any(tag in name for tag in ("zira", "heera", "hazel", "female")):
                    self._engine.setProperty("voice", voice.id)
                    break
            log.info("Offline TTS ready (pyttsx3).")
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("pyttsx3 not available: {}", exc)
            return False

    def say(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        with self._lock:
            if not self._ensure():
                return
            try:
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as exc:  # noqa: BLE001
                log.warning("Offline TTS failed: {}", exc)


__all__ = ["OfflineTTS"]
