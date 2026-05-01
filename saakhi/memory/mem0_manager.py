"""
Mem0 wrapper — stores emotional / personal facts about the user.

Gracefully degrades to a no-op if MEM0_API_KEY is not set, so the app still runs.
"""
from __future__ import annotations

from typing import Any

from config.settings import settings
from utils.logger import log


class Mem0Manager:
    """Thin facade over the mem0ai client."""

    def __init__(self, user_id: str | None = None) -> None:
        self.user_id = user_id or settings.user_name
        self._client: Any = None

        if not settings.mem0_api_key:
            log.warning("Mem0 disabled — MEM0_API_KEY not set.")
            return

        try:
            from mem0 import MemoryClient  # type: ignore[import-not-found]

            self._client = MemoryClient(api_key=settings.mem0_api_key)
            log.info("Mem0 ready for user '{}'.", self.user_id)
        except Exception as exc:  # noqa: BLE001
            log.error("Mem0 init failed: {}", exc)
            self._client = None

    # ---------------- public API ----------------

    def remember(self, message: str, role: str = "user") -> None:
        """Store a message as long-term memory."""
        if not self._client:
            return
        try:
            self._client.add(
                messages=[{"role": role, "content": message}],
                user_id=self.user_id,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Mem0 remember failed: {}", exc)

    def recall(self, query: str, limit: int = 5) -> list[str]:
        """Search user memories relevant to the current topic."""
        if not self._client:
            return []
        try:
            results = self._client.search(query=query, user_id=self.user_id, limit=limit)
            return [r.get("memory", "") for r in results if r.get("memory")]
        except Exception as exc:  # noqa: BLE001
            log.warning("Mem0 recall failed: {}", exc)
            return []

    def all_memories(self) -> list[str]:
        if not self._client:
            return []
        try:
            results = self._client.get_all(user_id=self.user_id)
            return [r.get("memory", "") for r in results if r.get("memory")]
        except Exception as exc:  # noqa: BLE001
            log.warning("Mem0 list failed: {}", exc)
            return []


__all__ = ["Mem0Manager"]
