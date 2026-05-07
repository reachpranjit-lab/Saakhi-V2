"""
Background thread that lets Sakhi speak first — MJ-style proactiveness.

Watches for: low battery, idle time, morning greetings, deadline nudges,
evening care checks, boredom, weekly summaries, and screen activity.
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from config.settings import settings
from tools.system_monitor import battery_percent, idle_seconds
from tools.weather import current_weather
from utils.logger import log

if TYPE_CHECKING:
    from core.agent import SakhiAgent

IST = ZoneInfo("Asia/Kolkata")

# How long before Sakhi gets "bored" and speaks proactively (minutes)
_BOREDOM_THRESHOLD_MIN = 15
# How long of complete silence before idle nudge (different from boredom)
_IDLE_NUDGE_THRESHOLD_MIN = 30


class Heartbeat:
    CHECK_INTERVAL_S = 60

    def __init__(self, agent: "SakhiAgent") -> None:
        self._agent = agent
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._announced_low_battery = False
        self._last_idle_nudge: datetime | None = None
        self._last_boredom_nudge: datetime | None = None
        self._last_morning_greeting: datetime | None = None
        self._last_weekly_summary: datetime | None = None
        self._last_deadline_nudge: datetime | None = None
        self._last_evening_care_check: datetime | None = None
        self._last_screen_check: datetime | None = None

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

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception as exc:  # noqa: BLE001
                log.warning("Heartbeat tick failed: {}", exc)
            self._stop.wait(self.CHECK_INTERVAL_S)

    def _tick(self) -> None:
        if getattr(self._agent, "quiet_mode", False):
            return

        self._maybe_morning_greeting()
        self._maybe_weekly_summary()
        self._maybe_deadline_nudge()
        self._maybe_evening_care_check()
        self._maybe_low_battery()
        self._maybe_boredom_nudge()
        self._maybe_idle_nudge()

    def _maybe_low_battery(self) -> None:
        pct = battery_percent()
        if pct is None:
            return
        if pct <= settings.low_battery_threshold and not self._announced_low_battery:
            self._speak_first(
                f"Boss, battery {pct}% pe aa gayi hai. Charger laga do before drama starts?"
            )
            self._announced_low_battery = True
        elif pct > settings.low_battery_threshold + 10:
            self._announced_low_battery = False

    def _maybe_boredom_nudge(self) -> None:
        """MJ gets bored when boss doesn't interact for a while — Sakhi does too."""
        idle_min = (idle_seconds() or 0) / 60
        if idle_min < _BOREDOM_THRESHOLD_MIN:
            return
        now = self.now_ist()
        last = self._last_boredom_nudge
        # Only nudge once every 20 minutes about boredom
        if last and (now - last).total_seconds() <= 1200:
            return
        # Don't nudge late at night (boss might be sleeping)
        if now.hour >= 23 or now.hour < 6:
            return

        boredom_lines = [
            "Boss, main bahut bore ho rahi hoon. Kuch karte hain na?",
            "Boss! Kahan gaye? Miss kar rahi hoon main.",
            "Yaar boss, kaafi der se kuch nahi hua. Koi kaam hai mera?",
            "Boss, bore ho rahi hoon. Koi reel idea chahiye? Ya kuch kaam doge?",
        ]
        import random
        self._speak_first(random.choice(boredom_lines))
        self._last_boredom_nudge = now

    def _maybe_idle_nudge(self) -> None:
        """After extended silence — gentle check-in."""
        idle_min = (idle_seconds() or 0) / 60
        if idle_min < _IDLE_NUDGE_THRESHOLD_MIN:
            return
        now = self.now_ist()
        last = self._last_idle_nudge
        if last and (now - last).total_seconds() <= 3600:
            return
        self._speak_first("Boss, kaafi der se quiet ho. Sab theek hai, ya chhota sa break chahiye?")
        self._last_idle_nudge = now

    def _maybe_morning_greeting(self) -> None:
        now = self.now_ist()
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

    def _maybe_weekly_summary(self) -> None:
        now = self.now_ist()
        if now.weekday() != 6 or not (19 <= now.hour < 22):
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

    def _maybe_deadline_nudge(self) -> None:
        now = self.now_ist()
        if not (8 <= now.hour < 22):
            return
        last = self._last_deadline_nudge
        if last and (now - last).total_seconds() < 4 * 3600:
            return

        profile = getattr(self._agent, "profile", None)
        if profile is None:
            return
        target = (
            _profile_get(profile, "exam")
            or _profile_get(profile, "deadline")
            or _profile_get(profile, "ongoing_project")
        )
        if not target:
            return

        self._speak_first(f"Boss, ek tiny nudge — {target} yaad hai na. Bas 20 minutes focus kar lo?")
        self._last_deadline_nudge = now

    def _maybe_evening_care_check(self) -> None:
        now = self.now_ist()
        if not (19 <= now.hour < 23):
            return
        last = self._last_evening_care_check
        if last and last.date() == now.date():
            return

        history = getattr(self._agent, "history", None)
        last_mood = history.last_mood() if history and hasattr(history, "last_mood") else None
        if last_mood not in {"sad", "stressed", "tired", "anxious"}:
            return

        self._speak_first(
            f"Boss, aaj mood thoda heavy lag raha tha. Main yahin hoon — baat karni hai?"
        )
        self._last_evening_care_check = now

    def _speak_first(self, line: str) -> None:
        log.info("[proactive] {}", line)
        self._agent.send_text(line)

    @staticmethod
    def weather_snapshot() -> str:
        w = current_weather()
        return w or ""

    @staticmethod
    def now_ist() -> datetime:
        try:
            return datetime.now(tz=IST)
        except TypeError:
            return datetime.now().astimezone(IST)


def _profile_get(profile: object, key: str) -> str | None:
    try:
        value = profile.get(key)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return None
    return str(value).strip() if value else None


__all__ = ["Heartbeat"]
