"""
Diary-specific smoke tests.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from memory.diary import Diary, DiaryEntry


@pytest.fixture()
def diary(tmp_path) -> Diary:
    return Diary(db_path=str(tmp_path / "diary.db"))


def test_log_and_read_today(diary: Diary) -> None:
    diary.log_today(
        mood="stressed",
        highlights="Deadline meeting at 4pm",
        unresolved=["submit the design doc"],
        key_facts=["Started new project Phoenix"],
    )
    today = diary.get(date.today())
    assert today is not None
    assert today.mood == "stressed"
    assert "Deadline" in today.highlights
    assert "submit the design doc" in today.unresolved
    assert "Started new project Phoenix" in today.key_facts


def test_merge_unresolved_idempotent(diary: Diary) -> None:
    diary.log_today(unresolved=["call mom"])
    diary.log_today(unresolved=["call mom", "fix bug in main.py"])
    today = diary.get(date.today())
    assert today is not None
    assert sorted(today.unresolved) == sorted(["call mom", "fix bug in main.py"])


def test_mark_resolved(diary: Diary) -> None:
    diary.log_today(unresolved=["submit report", "pay rent"])
    diary.mark_resolved("submit report")
    today = diary.get(date.today())
    assert today is not None
    assert today.unresolved == ["pay rent"]


def test_morning_greeting_empty(diary: Diary) -> None:
    msg = diary.morning_greeting("Ravi")
    assert "Ravi" in msg
    assert "fresh start" in msg.lower()


def test_morning_greeting_with_unresolved(diary: Diary) -> None:
    from sqlalchemy.orm import Session

    with Session(diary._engine) as s:  # noqa: SLF001
        s.add(
            DiaryEntry(
                entry_date=date.today() - timedelta(days=1),
                mood="stressed",
                highlights="Big client call",
                unresolved='["the client demo"]',
                key_facts="[]",
            )
        )
        s.commit()

    msg = diary.morning_greeting("Ravi")
    assert "Ravi" in msg
    assert "client demo" in msg


def test_last_n_days(diary: Diary) -> None:
    from sqlalchemy.orm import Session

    with Session(diary._engine) as s:  # noqa: SLF001
        for days_back in range(3):
            s.add(
                DiaryEntry(
                    entry_date=date.today() - timedelta(days=days_back),
                    mood="neutral",
                    highlights=f"day -{days_back}",
                    unresolved="[]",
                    key_facts="[]",
                )
            )
        s.commit()

    recent = diary.last_n_days(7)
    assert len(recent) == 3
    assert recent[0].entry_date == date.today()  # newest first
