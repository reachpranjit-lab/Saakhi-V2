"""
Tests for Quiet Mode — verifies heartbeat short-circuits when the agent is quiet.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from memory.diary import Diary, DiaryEntry
from proactive.heartbeat import Heartbeat


class _FakeAgent:
    """Minimal stand-in for SakhiAgent — exposes the attrs heartbeat touches."""

    def __init__(self, diary: Diary, *, quiet: bool = False) -> None:
        self.diary = diary
        self.quiet_mode = quiet
        self.spoken: list[str] = []
        self.profile = _FakeProfile({})
        self.history = _FakeHistory(None)

    # heartbeat uses this to 'speak first'
    def send_text(self, line: str) -> None:
        self.spoken.append(line)


class _FakeProfile:
    def __init__(self, facts: dict[str, str]) -> None:
        self._facts = facts

    def get(self, key: str) -> str | None:
        return self._facts.get(key)


class _FakeHistory:
    def __init__(self, mood: str | None) -> None:
        self._mood = mood

    def last_mood(self) -> str | None:
        return self._mood


@pytest.fixture()
def diary_with_yesterday(tmp_path) -> Diary:
    d = Diary(db_path=str(tmp_path / "diary.db"))
    with Session(d._engine) as s:  # noqa: SLF001
        s.add(
            DiaryEntry(
                entry_date=date.today() - timedelta(days=1),
                mood="stressed",
                highlights="big meeting",
                unresolved='["the client demo"]',
                key_facts="[]",
            )
        )
        s.commit()
    return d


def test_heartbeat_skips_when_quiet(diary_with_yesterday, monkeypatch) -> None:
    agent = _FakeAgent(diary_with_yesterday, quiet=True)
    hb = Heartbeat(agent)  # type: ignore[arg-type]

    # Force the "morning window" so greeting would normally fire
    import proactive.heartbeat as hb_mod

    class _FakeNow:
        @staticmethod
        def now():
            from datetime import datetime

            return datetime.now().replace(hour=9, minute=0, second=0)

    monkeypatch.setattr(hb_mod, "datetime", _FakeNow)

    hb._tick()  # noqa: SLF001
    assert agent.spoken == []  # absolutely nothing said


def test_heartbeat_runs_when_not_quiet(diary_with_yesterday, monkeypatch) -> None:
    agent = _FakeAgent(diary_with_yesterday, quiet=False)
    hb = Heartbeat(agent)  # type: ignore[arg-type]

    import proactive.heartbeat as hb_mod

    class _FakeNow:
        @staticmethod
        def now():
            from datetime import datetime

            return datetime.now().replace(hour=9, minute=0, second=0)

    monkeypatch.setattr(hb_mod, "datetime", _FakeNow)

    hb._tick()  # noqa: SLF001
    # At least the morning greeting should fire
    assert any("client demo" in line for line in agent.spoken)


def test_heartbeat_deadline_nudge_uses_profile(diary_with_yesterday, monkeypatch) -> None:
    agent = _FakeAgent(diary_with_yesterday, quiet=False)
    agent.profile = _FakeProfile({"exam": "exam kal hai"})
    hb = Heartbeat(agent)  # type: ignore[arg-type]

    import proactive.heartbeat as hb_mod

    class _FakeNow:
        @staticmethod
        def now():
            from datetime import datetime

            return datetime.now().replace(hour=15, minute=0, second=0)

    monkeypatch.setattr(hb_mod, "datetime", _FakeNow)
    monkeypatch.setattr(hb_mod, "battery_percent", lambda: None)
    monkeypatch.setattr(hb_mod, "idle_seconds", lambda: 0)

    hb._tick()  # noqa: SLF001

    assert any("exam kal hai" in line for line in agent.spoken)


def test_heartbeat_evening_care_check_for_heavy_mood(diary_with_yesterday, monkeypatch) -> None:
    agent = _FakeAgent(diary_with_yesterday, quiet=False)
    agent.history = _FakeHistory("sad")
    hb = Heartbeat(agent)  # type: ignore[arg-type]

    import proactive.heartbeat as hb_mod

    class _FakeNow:
        @staticmethod
        def now():
            from datetime import datetime

            return datetime.now().replace(hour=20, minute=0, second=0)

    monkeypatch.setattr(hb_mod, "datetime", _FakeNow)
    monkeypatch.setattr(hb_mod, "battery_percent", lambda: None)
    monkeypatch.setattr(hb_mod, "idle_seconds", lambda: 0)

    hb._tick()  # noqa: SLF001

    assert any("Hitesh" in line for line in agent.spoken)
