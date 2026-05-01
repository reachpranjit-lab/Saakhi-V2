"""
Groq text-LLM fallback — lightning fast, free tier.

Used when:
  - Gemini audio stream is unreachable / rate-limited
  - Diary extractor needs a cheap structured-JSON call
  - Tool-calling side path (later)

Model default: llama-3.3-70b-versatile (good quality, generous free tier).
"""
from __future__ import annotations

from typing import Any

from config.persona import build_system_prompt
from config.settings import settings
from utils.key_rotator import KeyRotator
from utils.logger import log


class GroqClient:
    """Thin wrapper around the OpenAI-compatible Groq endpoint."""

    DEFAULT_MODEL = "llama-3.3-70b-versatile"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or settings.groq_model
        self.rotator = KeyRotator(settings.groq_api_keys, name="groq")
        self._openai_client_factory: Any = None

        if not self.rotator.has_keys():
            log.info("Groq fallback disabled (no GROQ_API_KEY keys).")
            return

        try:
            from openai import OpenAI  # type: ignore[import-not-found]

            self._openai_client_factory = OpenAI
            log.info("Groq ready ({} keys, model={}).", self.rotator.size(), self.model)
        except Exception as exc:  # noqa: BLE001
            log.warning("openai package missing ({}); Groq disabled.", exc)

    # ------------------------------------------------------------------
    @property
    def available(self) -> bool:
        return bool(self.rotator.has_keys() and self._openai_client_factory)

    def chat(
        self,
        user_text: str,
        history: list[dict] | None = None,
        *,
        json_mode: bool = False,
        temperature: float = 0.6,
    ) -> str:
        """Synchronous chat call with automatic key rotation on 429."""
        if not self.available:
            return ""

        messages = [{"role": "system", "content": build_system_prompt()}]
        if history:
            messages.extend(history)
        messages.append({"role": "user", "content": user_text})

        params: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            params["response_format"] = {"type": "json_object"}

        # Try every key at most once per call.
        for _ in range(self.rotator.size()):
            key = self.rotator.current()
            if not key:
                log.warning("All Groq keys cooling down.")
                return ""
            try:
                client = self._openai_client_factory(
                    api_key=key, base_url="https://api.groq.com/openai/v1"
                )
                resp = client.chat.completions.create(**params)
                self.rotator.mark_success()
                return (resp.choices[0].message.content or "").strip()
            except Exception as exc:  # noqa: BLE001
                msg = str(exc).lower()
                if "rate" in msg or "429" in msg or "quota" in msg:
                    log.warning("Groq key exhausted, rotating. ({})", exc)
                    self.rotator.mark_exhausted()
                    continue
                log.warning("Groq chat failed: {}", exc)
                return ""

        return ""


__all__ = ["GroqClient"]
