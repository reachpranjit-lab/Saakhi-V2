"""
Durable local profile facts for Sakhi.

This is separate from diary/history because facts like age, address, name, and
learning level must survive restarts and be recalled deterministically.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from config.settings import settings
from utils.logger import log


class _Base(DeclarativeBase):
    pass


class ProfileFact(_Base):
    __tablename__ = "profile_facts"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class ProfileMemory:
    def __init__(self, db_path: str | None = None) -> None:
        path = Path(db_path or settings.memory_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._engine = create_engine(f"sqlite:///{path}", future=True)
        _Base.metadata.create_all(self._engine)
        log.info("Profile memory ready at {}", path)

    def set(self, key: str, value: str, source: str = "") -> None:
        key = key.strip().lower()
        value = value.strip()
        if not key or not value:
            return
        with Session(self._engine) as s:
            fact = s.get(ProfileFact, key)
            if fact is None:
                fact = ProfileFact(key=key, value=value, source=source[:500])
                s.add(fact)
            else:
                fact.value = value
                fact.source = source[:500]
                fact.updated_at = datetime.now(timezone.utc)
            s.commit()
        log.info("Profile fact remembered: {}", key)

    def get(self, key: str) -> str | None:
        with Session(self._engine) as s:
            fact = s.get(ProfileFact, key.strip().lower())
            return fact.value if fact else None

    def all(self) -> dict[str, str]:
        with Session(self._engine) as s:
            rows = s.scalars(select(ProfileFact).order_by(ProfileFact.key)).all()
            return {row.key: row.value for row in rows}

    def remember_from_text(self, text: str) -> dict[str, str]:
        if len((text or "").strip()) < 15:
            return {}
        facts = extract_profile_facts(text)
        for key, value in facts.items():
            self.set(key, value, source=text)
        return facts

    def context_lines(self) -> list[str]:
        facts = self.all()
        labels = {
            "age": "User age",
            "address": "User address",
            "city": "User city",
            "name": "User name",
            "address_style": "Preferred address style",
            "deadline": "Important deadline",
            "exam": "Upcoming exam",
            "friend": "Important friend",
            "family": "Family context",
            "ongoing_project": "Ongoing project",
            "recurring_distraction": "Recurring distraction",
            "win": "Recent win",
        }
        return [f"{labels.get(k, k)}: {v}" for k, v in facts.items()]


def extract_profile_facts(text: str) -> dict[str, str]:
    original = (text or "").strip()
    lower = original.lower()
    facts: dict[str, str] = {}

    age_patterns = [
        r"\b(?:my age is|i am|i'm)\s+(\d{1,3})\b",
        r"\b(?:mera|meri)\s+(?:age|umar|umra)\s+(\d{1,3})\b",
        r"\b(?:main|mai|mein)\s+(\d{1,3})\s+(?:saal|year|years)\b",
        r"(?:मेरी|मेरा)\s+(?:उम्र|एज)\s+(\d{1,3})",
        r"(?:मैं|मेँ|मै)\s+(\d{1,3})\s+(?:साल|वर्ष)",
    ]
    for pat in age_patterns:
        match = re.search(pat, lower)
        if match:
            age = int(match.group(1))
            if 1 <= age <= 120:
                facts["age"] = str(age)
            break

    address_patterns = [
        r"\b(?:my address is|address is)\s+(.+)$",
        r"\b(?:mera|meri)\s+address\s+(.+)$",
        r"\b(?:main|mai|mein)\s+(.+?)\s+(?:mein|me|par|pe)\s+reht[ai]?\s*(?:hun|hoon|hu)?\b",
        r"\bi live (?:in|at)\s+(.+)$",
        r"(?:मेरा|मेरी)\s+(?:पता|एड्रेस|address)\s+(.+)$",
        r"(?:मैं|मेँ|मै)\s+(.+?)\s+(?:में|मे)\s+रहत[ाी]\s*(?:हूं|हूँ|हु)?",
    ]
    for pat in address_patterns:
        match = re.search(pat, lower)
        if match:
            value = match.group(1).strip(" .।")
            if 2 <= len(value) <= 160:
                facts["address"] = _slice_original(original, value)
            break

    city_patterns = [
        r"\b(?:my city is|city is)\s+([a-zA-Z .-]{2,60})$",
        r"\b(?:main|mai|mein)\s+([a-zA-Z .-]{2,60})\s+(?:mein|me)\s+reht",
        r"(?:मैं|मेँ|मै)\s+(.{2,60}?)\s+(?:में|मे)\s+रहत",
    ]
    for pat in city_patterns:
        match = re.search(pat, lower)
        if match:
            facts["city"] = match.group(1).strip(" .")
            break

    if any(phrase in lower for phrase in ("call me boss", "mujhe boss bolo", "boss bulao")):
        facts["address_style"] = "boss"
    elif any(phrase in lower for phrase in ("call me hitesh", "mujhe hitesh bolo")):
        facts["address_style"] = "Hitesh"

    relationship_patterns = [
        ("friend", r"\b(?:my friend|meri friend|mera friend|dost)\s+(?:is\s+)?([a-zA-Z .-]{2,60})"),
        ("family", r"\b(?:my mom|meri mummy|meri maa|my mother)\s+(?:is\s+)?([a-zA-Z .-]{2,60})?"),
        ("family", r"\b(?:my dad|mere papa|my father)\s+(?:is\s+)?([a-zA-Z .-]{2,60})?"),
    ]
    for key, pat in relationship_patterns:
        match = re.search(pat, lower)
        if match:
            value = (match.group(1) or match.group(0)).strip(" .")
            if value:
                facts[key] = _slice_original(original, value)
            break

    deadline_patterns = [
        ("exam", r"\b(?:exam|test)\s+(?:is\s+)?(?:on|kal|tomorrow|parso|today|aaj)?\s*([a-zA-Z0-9 ,.-]{0,80})"),
        ("deadline", r"\b(?:deadline|submit|submission|due)\s+(?:is\s+)?(?:on|kal|tomorrow|today|aaj)?\s*([a-zA-Z0-9 ,.-]{0,100})"),
    ]
    for key, pat in deadline_patterns:
        match = re.search(pat, lower)
        if match:
            value = match.group(0).strip(" .")
            facts[key] = _slice_original(original, value)
            break

    project_patterns = [
        r"\b(?:working on|kaam kar raha hu|kaam kar rahi hu|project)\s+([a-zA-Z0-9 ._-]{2,80})",
        r"\b(?:website|app|assistant|reel)\s+(?:banana|bana raha|build karna|build)\b",
    ]
    for pat in project_patterns:
        match = re.search(pat, lower)
        if match:
            value = match.group(1).strip(" .") if match.groups() else match.group(0).strip(" .")
            facts["ongoing_project"] = _slice_original(original, value)
            break

    if any(word in lower for word in ("youtube", "reel", "reels", "game", "gaming", "scroll")) and any(
        word in lower for word in ("distract", "timepass", "bore", "padhai nahi", "kaam nahi", "instead")
    ):
        facts["recurring_distraction"] = _slice_original(original, original[:120].lower())

    if any(word in lower for word in ("won", "selected", "passed", "complete", "completed", "ho gaya", "1 million", "milestone")):
        facts["win"] = original[:120]

    return facts


def _slice_original(original: str, lower_value: str) -> str:
    idx = original.lower().find(lower_value)
    if idx == -1:
        return lower_value
    return original[idx : idx + len(lower_value)].strip()


__all__ = ["ProfileFact", "ProfileMemory", "extract_profile_facts"]
