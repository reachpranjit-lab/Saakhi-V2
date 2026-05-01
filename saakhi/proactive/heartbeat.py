"""
Background thread that lets Saakhi speak first.

Watches for:
  - low battery
  - long user idle time
  - weather alerts (if OpenWeather is configured)
  - periodic emotional check-ins
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import TYPE_CHECKING

from config.settings import settings
from tools.system_monitor import battery_percent, idle_seconds
from tools.weather import current_weather
from utils.logger import log

if TYPE_CHECKING:
    from core.agent import SaakhiAgent


class Heartbeat:
    CHECK_INTERVAL_S = 60

    def __init__(self, agent: "SaakhiAgent") -> None:
        self._agent = agent
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._announced_low_battery = False
        self._last_idle_nudge: datetime | None = None
        self._last_morning_greeting: datetime | None = None
        self._last_weekly_summary: datetime | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="heartbeat", daemon=True)
        self._thread.start()
        log.info("Proactive heartbeat online.")

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    # ------------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001
                log.warning("Heartbeat tick failed: {}", exc)
            self._stop.wait(self.CHECK_INTERVAL_S)

    def _tick(self) -> None:
        # Quiet mode short-circuits all proactive behavior.
        if getattr(self._agent, "quiet_mode", False):
            return

        # --- morning check-in (diary-based) ---
        self._maybe_morning_greeting()

        # --- weekly recap (Sunday evening) ---
        self._maybe_weekly_summary()

        # --- low battery ---
        pct = battery_percent()
        if pct is not None:
            if pct <= settings.low_battery_threshold and not self._announced_low_battery:
                self._speak_first(
                    f"Hey {settings.user_name}, battery's at {pct}% — "
                    "thought I'd give you a heads up before it dies on us."
                )
                self._announced_low_battery = True
            elif pct > settings.low_battery_threshold + 10:
                self._announced_low_battery = False

        # --- idle nudge ---
        idle_min = (idle_seconds() or 0) / 60
        if idle_min >= settings.idle_minutes_threshold:
            now = datetime.now()
            last = self._last_idle_nudge
            if not last or (now - last).total_seconds() > 3600:
                self._speak_first(
                    "Hey, just checking in — you've been quiet for a while. Still around?"
                )
                self._last_idle_nudge = now

    # ------------------------------------------------------------------
    def _maybe_morning_greeting(self) -> None:
        """Fire once per day, between 6am and 11am local time, referencing yesterday."""
        now = datetime.now()
        if not (6 <= now.hour < 11):
            return
        if self._last_morning_greeting and self._last_morning_greeting.date() == now.date():
            return

        diary = getattr(self._agent, "diary", None)
        if diary is None:
            return

        greeting = diary.morning_greeting(settings.user_name)
        self._speak_first(greeting)
        self._last_morning_greeting = now

    # ------------------------------------------------------------------
    def _maybe_weekly_summary(self) -> None:
        """Fire every Sunday between 7pm and 10pm, once per week."""
        now = datetime.now()
        if now.weekday() != 6:  # 6 = Sunday
            return
        if not (19 <= now.hour < 22):
            return
        last = self._last_weekly_summary
        if last and (now - last).days < 5:
            return

        diary = getattr(self._agent, "diary", None)
        if diary is None:
            return

        summary = diary.weekly_summary(settings.user_name)
        if not summary:
            return
        self._speak_first(summary)
        self._last_weekly_summary = now

    def _speak_first(self, line: str) -> None:
        log.info("[proactive] {}", line)
        self._agent.send_text(line)

    # ------------------------------------------------------------------
    # utility — used elsewhere for quick status checks
    @staticmethod
    def weather_snapshot() -> str:
        w = current_weather()
        return w or ""


__all__ = ["Heartbeat"]
