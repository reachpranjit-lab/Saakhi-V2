"""
Saakhi's personal diary — the soul of 'साखी' (witness/confidante).

One row per day per user. Stores:
  - highlights: short summary of what user talked about
  - mood: inferred emotional state (happy/stressed/tired/neutral/...)
  - unresolved: open threads Saakhi should ask about tomorrow
  - key_facts: personal updates (e.g. "started new project X")

Designed to be tiny, local, and queried by the morning greeting.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from sqlalchemy import Date, DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from config.settings import settings
from utils.logger import log


class _Base(DeclarativeBase):
    pass


class DiaryEntry(_Base):
    __tablename__ = "diary"

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    mood: Mapped[str] = mapped_column(String(32), default="neutral")
    highlights: Mapped[str] = mapped_column(Text, default="")
    unresolved: Mapped[str] = mapped_column(Text, default="[]")   # JSON array
    key_facts: Mapped[str] = mapped_column(Text, default="[]")    # JSON array
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


@dataclass
class DaySnapshot:
    entry_date: date
    mood: str
    highlights: str
    unresolved: list[str]
    key_facts: list[str]

    def is_empty(self) -> bool:
        return not (self.highlights or self.unresolved or self.key_facts)


class Diary:
    """Local daily journal. One entry per calendar day."""

    def __init__(self, db_path: str | None = None) -> None:
        path = Path(db_path or settings.memory_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        self._engine = create_engine(f"sqlite:///{path}", future=True)
        _Base.metadata.create_all(self._engine)
        log.info("Diary ready at {}", path)

    # ---------------- writes ----------------
    def log_today(
        self,
        *,
        mood: str | None = None,
        highlights: str | None = None,
        unresolved: list[str] | None = None,
        key_facts: list[str] | None = None,
    ) -> None:
        """Upsert today's entry — merging with what's already stored."""
        today = date.today()
        with Session(self._engine) as s:
            entry = s.scalar(select(DiaryEntry).where(DiaryEntry.entry_date == today))
            if entry is None:
                entry = DiaryEntry(entry_date=today)
                s.add(entry)

            if mood:
                entry.mood = mood
            if highlights:
                prev = (entry.highlights or "").strip()
                entry.highlights = f"{prev}\n{highlights.strip()}".strip() if prev else highlights.strip()
            if unresolved is not None:
                merged = _merge_unique(_loads(entry.unresolved or "[]"), unresolved)
                entry.unresolved = json.dumps(merged, ensure_ascii=False)
            if key_facts is not None:
                merged = _merge_unique(_loads(entry.key_facts or "[]"), key_facts)
                entry.key_facts = json.dumps(merged, ensure_ascii=False)

            entry.updated_at = datetime.utcnow()
            s.commit()
            log.debug("Diary entry updated for {}", today)

    def mark_resolved(self, thread: str) -> None:
        """Remove an item from today's unresolved list once answered."""
        today = date.today()
        with Session(self._engine) as s:
            entry = s.scalar(select(DiaryEntry).where(DiaryEntry.entry_date == today))
            if not entry:
                return
            items = [x for x in _loads(entry.unresolved) if x.lower() != thread.lower()]
            entry.unresolved = json.dumps(items, ensure_ascii=False)
            s.commit()

    # ---------------- reads ----------------
    def get(self, entry_date: date) -> Optional[DaySnapshot]:
        with Session(self._engine) as s:
            entry = s.scalar(select(DiaryEntry).where(DiaryEntry.entry_date == entry_date))
            if not entry:
                return None
            return DaySnapshot(
                entry_date=entry.entry_date,
                mood=entry.mood,
                highlights=entry.highlights,
                unresolved=_loads(entry.unresolved),
                key_facts=_loads(entry.key_facts),
            )

    def yesterday(self) -> Optional[DaySnapshot]:
        return self.get(date.today() - timedelta(days=1))

    def get_today_or_none(self) -> Optional[DaySnapshot]:
        return self.get(date.today())

    def last_n_days(self, n: int = 7) -> list[DaySnapshot]:
        cutoff = date.today() - timedelta(days=n)
        with Session(self._engine) as s:
            stmt = (
                select(DiaryEntry)
                .where(DiaryEntry.entry_date >= cutoff)
                .order_by(DiaryEntry.entry_date.desc())
            )
            return [
                DaySnapshot(
                    entry_date=e.entry_date,
                    mood=e.mood,
                    highlights=e.highlights,
                    unresolved=_loads(e.unresolved),
                    key_facts=_loads(e.key_facts),
                )
                for e in s.scalars(stmt).all()
            ]

    def weekly_summary(self, user_name: str | None = None) -> str:
        """A warm, friend-like recap of the last 7 days. Empty string if no data."""
        name = user_name or settings.user_name
        days = self.last_n_days(7)
        if not days:
            return ""

        # Aggregate moods (most common, excluding unknown/neutral)
        mood_counts: dict[str, int] = {}
        for d in days:
            if d.mood and d.mood not in {"neutral", "unknown"}:
                mood_counts[d.mood] = mood_counts.get(d.mood, 0) + 1
        top_mood = max(mood_counts, key=mood_counts.get) if mood_counts else "balanced"

        # Pending items still unresolved today
        today = self.get_today_or_none()
        still_open = today.unresolved if today else []

        # Wins = key_facts across the week (de-duplicated)
        wins: list[str] = []
        for d in days:
            for fact in d.key_facts:
                if fact not in wins:
                    wins.append(fact)

        parts: list[str] = [f"Hey {name}, Sunday vibe — week ka chhota recap."]
        if top_mood != "balanced":
            parts.append(f"Mostly {top_mood} feel ho raha tha is hafte.")
        if wins:
            parts.append(f"Wins: {', '.join(wins[:3])}.")
        if still_open:
            parts.append(f"Next week ke liye open: {', '.join(still_open[:2])}.")
        if len(parts) == 1:
            parts.append("Nothing heavy — bas flow me raha hafta.")

        return " ".join(parts)

    def morning_greeting(self, user_name: str | None = None) -> str:
        """Build a warm 1–3 sentence greeting based on yesterday's entry."""
        name = user_name or settings.user_name
        y = self.yesterday()
        if not y or y.is_empty():
            return (
                f"Morning {name} — fresh start today. "
                "Tell me what's on your mind."
            )

        bits: list[str] = [f"Morning {name}."]

        if y.unresolved:
            first = y.unresolved[0]
            bits.append(f"Kal aapne {first} ki baat ki thi — aaj kaisa lag raha hai?")
        elif y.mood in {"stressed", "tired", "sad", "anxious"}:
            bits.append(f"Kal thoda {y.mood} feel ho raha tha — aaj kaise ho?")
        elif y.mood in {"happy", "excited"}:
            bits.append("Kal ka vibe acha tha — aaj bhi waisi hi energy?")
        elif y.highlights:
            snippet = y.highlights.splitlines()[0][:80]
            bits.append(f"Kal hum '{snippet}' pe baat kar rahe the — kuch aage badha?")
        else:
            bits.append("Aaj kya chal raha hai?")

        return " ".join(bits)


# ---------------- tiny helpers ----------------
def _loads(raw: str) -> list[str]:
    try:
        out = json.loads(raw or "[]")
        return [str(x) for x in out] if isinstance(out, list) else []
    except Exception:  # noqa: BLE001
        return []


def _merge_unique(existing: list[str], incoming: list[str]) -> list[str]:
    seen = {x.lower(): x for x in existing}
    for item in incoming:
        if item and item.lower() not in seen:
            seen[item.lower()] = item
    return list(seen.values())


__all__ = ["Diary", "DiaryEntry", "DaySnapshot"]
