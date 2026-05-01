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
    """Minimal stand-in for SaakhiAgent — exposes the attrs heartbeat touches."""

    def __init__(self, diary: Diary, *, quiet: bool = False) -> None:
        self.diary = diary
        self.quiet_mode = quiet
        self.spoken: list[str] = []

    # heartbeat uses this to 'speak first'
    def send_text(self, line: str) -> None:
        self.spoken.append(line)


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
