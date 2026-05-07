"""
Local memory manager — stores all memories in SQLite.
No external API key needed. Fast, private, works offline.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config.settings import settings
from utils.logger import log


class Mem0Manager:
    """SQLite-backed memory — remembers what matters about the user."""

    def __init__(self, user_id: str | None = None, db_path: str | None = None) -> None:
        self.user_id = user_id or settings.user_name
        self._db_path = Path(db_path or settings.memory_db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_local_store()
        log.info("Memory ready for user '{}' at {}", self.user_id, self._db_path)

    def _ensure_local_store(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS local_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_local_memories_user_id ON local_memories(user_id)"
            )
            conn.commit()

    def remember(self, message: str, role: str = "user") -> None:
        """Store a message as long-term memory. Skips exact duplicates."""
        content = (message or "").strip()
        if not content:
            return
        with sqlite3.connect(self._db_path) as conn:
            existing = conn.execute(
                "SELECT id FROM local_memories WHERE user_id=? AND content=? LIMIT 1",
                (self.user_id, content[:4000]),
            ).fetchone()
            if existing:
                return
            conn.execute(
                "INSERT INTO local_memories(user_id, role, content, created_at) VALUES (?,?,?,?)",
                (self.user_id, role, content[:4000], datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()

    def recall(self, query: str, limit: int = 5) -> list[str]:
        """Search memories relevant to the current topic."""
        return self._recall_local(query, limit=limit)

    def all_memories(self) -> list[str]:
        return self._all_local(limit=100)

    def recent_local(self, limit: int = 10) -> list[str]:
        return self._all_local(limit=limit)

    def _all_local(self, limit: int = 20) -> list[str]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT role, content
                FROM local_memories
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (self.user_id, limit),
            ).fetchall()
        return [f"{role}: {content}" for role, content in rows]

    def _recall_local(self, query: str, limit: int = 5) -> list[str]:
        query_tokens = _tokens(query)
        rows = self._all_local(limit=80)
        if not query_tokens or _is_recall_query(query):
            return rows[:limit]

        scored: list[tuple[int, str]] = []
        for row in rows:
            score = len(query_tokens & _tokens(row))
            if score:
                scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [row for _, row in scored[:limit]]


def _tokens(text: str) -> set[str]:
    return {tok for tok in re.findall(r"[\wऀ-ॿ]+", (text or "").lower()) if len(tok) > 2}


def _is_recall_query(query: str) -> bool:
    lowered = (query or "").lower()
    return any(
        phrase in lowered
        for phrase in ("yaad", "remember", "kya baat", "kal kya", "last time", "pichli", "previous")
    )


__all__ = ["Mem0Manager"]
