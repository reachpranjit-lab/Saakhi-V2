"""
Tiny Ollama chat client for local/offline Sakhi mode.

Ollama mode is a local text brain. Gemini Live remains the primary voice/tool
runtime, but this lets the app run without a Gemini key when Ollama is installed.
"""
from __future__ import annotations

from config.persona import build_system_prompt
from config.settings import settings
from utils.logger import log


class OllamaClient:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model

    def is_available(self) -> bool:
        try:
            import requests

            resp = requests.get(f"{self.base_url}/api/tags", timeout=3)
            return resp.ok
        except Exception as exc:  # noqa: BLE001
            log.debug("Ollama unavailable: {}", exc)
            return False

    def chat(self, user_text: str, context: str = "") -> str:
        try:
            import requests

            prompt = build_system_prompt()
            if context:
                prompt += (
                    "\n\nPrivate context for Sakhi. Use silently; do not read as a report.\n"
                    + context
                )
            resp = requests.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": user_text},
                    ],
                },
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            message = data.get("message") or {}
            return str(message.get("content") or "").strip()
        except Exception as exc:  # noqa: BLE001
            log.warning("Ollama chat failed: {}", exc)
            return ""


__all__ = ["OllamaClient"]
