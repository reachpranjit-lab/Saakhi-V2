"""
Web search via DuckDuckGo — no API key needed.
"""
from __future__ import annotations

from utils.logger import log


def search(query: str, limit: int = 5) -> list[dict[str, str]]:
    try:
        try:
            from ddgs import DDGS  # type: ignore[import-not-found]
        except ImportError:
            from duckduckgo_search import DDGS  # type: ignore[import-not-found]

        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=limit))
        return [
            {
                "title": r.get("title", ""),
                "link": r.get("href", ""),
                "snippet": r.get("body", ""),
            }
            for r in results
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("DuckDuckGo search failed: {}", exc)
        return []


def search_web(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Public tool wrapper used by the Sakhi agent."""
    return search(query, limit)


__all__ = ["search", "search_web"]
