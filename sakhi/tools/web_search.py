"""
Web search — preference order:
  1. Tavily   (AI-optimized, best quality)
  2. Google CSE
  3. DuckDuckGo (no key, last resort)
"""
from __future__ import annotations

from typing import Any

from config.settings import settings
from utils.logger import log


def _tavily_search(query: str, limit: int) -> list[dict[str, str]]:
    if not settings.tavily_api_key:
        return []
    try:
        import requests

        resp = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key,
                "query": query,
                "max_results": limit,
                "search_depth": "basic",
                "include_answer": False,
            },
            timeout=12,
        )
        resp.raise_for_status()
        items: list[dict[str, Any]] = resp.json().get("results") or []
        return [
            {
                "title": it.get("title", ""),
                "link": it.get("url", ""),
                "snippet": it.get("content", ""),
            }
            for it in items
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("Tavily search failed: {}", exc)
        return []


def _google_search(query: str, limit: int) -> list[dict[str, str]]:
    if not (settings.google_search_api_key and settings.search_engine_id):
        return []
    try:
        import requests

        resp = requests.get(
            "https://www.googleapis.com/customsearch/v1",
            params={
                "key": settings.google_search_api_key,
                "cx": settings.search_engine_id,
                "q": query,
                "num": min(limit, 10),
            },
            timeout=10,
        )
        resp.raise_for_status()
        items: list[dict[str, Any]] = resp.json().get("items") or []
        return [
            {
                "title": it.get("title", ""),
                "link": it.get("link", ""),
                "snippet": it.get("snippet", ""),
            }
            for it in items
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("Google CSE failed: {}", exc)
        return []


def _ddg_search(query: str, limit: int) -> list[dict[str, str]]:
    try:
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


def search(query: str, limit: int = 5) -> list[dict[str, str]]:
    for engine in (_tavily_search, _google_search, _ddg_search):
        results = engine(query, limit)
        if results:
            return results
    return []


__all__ = ["search"]
