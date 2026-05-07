"""
Tiny keyword spotter.

Listens to the raw mic stream and fires a callback when the configured wake word
is heard. Uses Google's `SpeechRecognition` under the hood for simplicity — swap
for Porcupine later for always-on offline detection.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

from config.settings import settings
from utils.logger import log


class WakeWordListener:
    def __init__(self, on_wake: Callable[[str], None] | Callable[[], None]) -> None:
        self.on_wake = on_wake
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._recognizer: Any = None
        self._mic: Any = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="wake-word", daemon=True)
        self._thread.start()
        log.info("Wake-word listener started (phrase: '{}').", settings.wake_word)

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    # ------------------------------------------------------------------
    def _loop(self) -> None:
        try:
            import speech_recognition as sr  # type: ignore[import-not-found]
        except Exception as exc:  # noqa: BLE001
            log.warning("SpeechRecognition missing ({}); wake-word disabled.", exc)
            return

        self._recognizer = sr.Recognizer()
        self._recognizer.dynamic_energy_threshold = True

        try:
            self._mic = sr.Microphone(sample_rate=settings.sample_rate)
        except Exception as exc:  # noqa: BLE001
            log.warning("Microphone init failed ({}); wake-word disabled.", exc)
            return

        with self._mic as source:
            self._recognizer.adjust_for_ambient_noise(source, duration=0.6)

        while not self._stop.is_set():
            try:
                with self._mic as source:
                    audio = self._recognizer.listen(source, phrase_time_limit=3)
                text = self._recognizer.recognize_google(audio).lower().strip()
                if settings.wake_word in text:
                    log.info("Wake word detected: '{}'", text)
                    try:
                        self.on_wake(text)  # type: ignore[misc]
                    except TypeError:
                        self.on_wake()  # type: ignore[operator]
            except Exception:  # noqa: BLE001
                # ambient silence / network blip — just keep listening
                continue


__all__ = ["WakeWordListener"]
