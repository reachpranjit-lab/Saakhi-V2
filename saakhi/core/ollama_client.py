"""
Ollama local LLM fallback — for when Gemini is unreachable or rate-limited.

Pure text mode; used by the agent's `think(text)` path, not the live audio stream.
"""
from __future__ import annotations

from typing import Any

from config.persona import build_system_prompt
from config.settings import settings
from utils.logger import log


class OllamaClient:
    def __init__(self) -> None:
        self._client: Any = None
        if not settings.ollama_enabled:
            return
        try:
            import ollama  # type: ignore[import-not-found]

            self._client = ollama.Client(host=settings.ollama_host)
            log.info("Ollama fallback ready ({} @ {}).", settings.ollama_model, settings.ollama_host)
        except Exception as exc:  # noqa: BLE001
            log.warning("Ollama unavailable: {}", exc)
            self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    def chat(self, user_text: str, history: list[dict] | None = None) -> str:
        if not self._client:
            return ""
        messages = [{"role": "system", "content": build_system_prompt()}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_text})

        try:
            resp = self._client.chat(model=settings.ollama_model, messages=messages)
            return (resp.get("message") or {}).get("content", "").strip()
        except Exception as exc:  # noqa: BLE001
            log.warning("Ollama chat failed: {}", exc)
            return ""


__all__ = ["OllamaClient"]
