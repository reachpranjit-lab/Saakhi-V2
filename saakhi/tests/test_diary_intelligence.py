"""
Tests for DiaryIntelligence — auto-resolve + weekly summary.

The Gemini extractor is deliberately left un-mocked so tests run offline:
without an API key, `_extract` returns None and we verify graceful behavior.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from memory.diary import Diary, DiaryEntry
from memory.diary_intelligence import DiaryIntelligence


@pytest.fixture()
def diary(tmp_path) -> Diary:
    return Diary(db_path=str(tmp_path / "diary.db"))


@pytest.fixture()
def ai(diary: Diary) -> DiaryIntelligence:
    return DiaryIntelligence(diary)


# ---------------- auto-resolve ----------------
@pytest.mark.parametrize(
    "phrase",
    [
        "finally ho gaya yaar",
        "kar diya maine",
        "ok done with it",
        "completed the report",
        "solved the bug finally",
    ],
)
def test_auto_resolve_triggers(ai: DiaryIntelligence, diary: Diary, phrase: str) -> None:
    diary.log_today(unresolved=["the report"])
    ai.process_user_turn(phrase)
    today = diary.get_today_or_none()
    assert today is not None
    assert today.unresolved == []


def test_auto_resolve_picks_matching_thread(ai: DiaryIntelligence, diary: Diary) -> None:
    diary.log_today(unresolved=["submit design doc", "call mom"])
    ai.process_user_turn("submit ho gaya finally")
    today = diary.get_today_or_none()
    assert today is not None
    assert today.unresolved == ["call mom"]


def test_auto_resolve_noop_when_no_keyword(ai: DiaryIntelligence, diary: Diary) -> None:
    diary.log_today(unresolved=["the report"])
    ai.process_user_turn("just venting about work today")
    today = diary.get_today_or_none()
    assert today is not None
    assert today.unresolved == ["the report"]


def test_auto_resolve_safe_when_empty(ai: DiaryIntelligence) -> None:
    # no open items — should not raise
    ai.process_user_turn("ho gaya")


# ---------------- weekly summary ----------------
def test_weekly_summary_empty_if_no_entries(diary: Diary) -> None:
    assert diary.weekly_summary("Ravi") == ""


def test_weekly_summary_aggregates_mood_and_wins(diary: Diary) -> None:
    with Session(diary._engine) as s:  # noqa: SLF001
        for days_back, mood in enumerate(["tired", "tired", "stressed", "happy"]):
            s.add(
                DiaryEntry(
                    entry_date=date.today() - timedelta(days=days_back),
                    mood=mood,
                    highlights=f"day -{days_back}",
                    unresolved="[]",
                    key_facts='["Shipped feature X"]' if days_back == 0 else "[]",
                )
            )
        s.commit()

    msg = diary.weekly_summary("Ravi")
    assert "Ravi" in msg
    assert "tired" in msg.lower()  # most-frequent mood
    assert "Shipped feature X" in msg
