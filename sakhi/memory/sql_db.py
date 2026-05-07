"""
SQLite chat history (SQLAlchemy 2.0 style).

One table: every user/assistant message with timestamp and mood tag.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from config.settings import settings
from utils.logger import log

IST = ZoneInfo("Asia/Kolkata")


class _Base(DeclarativeBase):
    pass


def _now_ist() -> datetime:
    return datetime.now(tz=IST)


class Message(_Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    mood: Mapped[str] = mapped_column(String(32), default="neutral")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_ist)  # ✅ IST


class ChatHistory:
    def __init__(self, db_path: str | None = None) -> None:
        path = Path(db_path or settings.memory_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        self._engine = create_engine(f"sqlite:///{path}", future=True)
        _Base.metadata.create_all(self._engine)
        log.info("Chat history DB ready at {}", path)

    def add(self, role: str, content: str, mood: str = "neutral") -> None:
        with Session(self._engine) as s:
            s.add(Message(role=role, content=content, mood=mood))
            s.commit()

    def recent(self, limit: int = 20) -> list[Message]:
        with Session(self._engine) as s:
            stmt = select(Message).order_by(Message.id.desc()).limit(limit)
            return list(reversed(s.scalars(stmt).all()))

    def last_mood(self) -> str | None:
        with Session(self._engine) as s:
            stmt = (
                select(Message.mood)
                .where(Message.role == "user")
                .order_by(Message.id.desc())
                .limit(1)
            )
            return s.scalars(stmt).first()


__all__ = ["ChatHistory", "Message"]