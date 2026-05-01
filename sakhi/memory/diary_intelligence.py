"""
Diary intelligence — turns raw conversation text into structured diary entries.

Uses Gemini 1.5 Flash (text mode, cheap + fast) to extract:
  - mood
  - unresolved threads
  - key facts

Also handles "auto-resolve" — if the user says "done"/"ho gaya"/"kar liya",
the matching open thread gets marked resolved.

Runs in the background so the live audio stream never waits on it.
"""
from __future__ import annotations

import json
import re
from typing import Any

from config.settings import settings
from memory.diary import Diary
from utils.logger import log

# Simple multilingual resolution markers. Order matters (longest first).
_RESOLVED_PATTERNS = [
    r"\bho\s*gay?a\b",
    r"\bho\s*gya\b",
    r"\bkar\s*liya\b",
    r"\bkar\s*diya\b",
    r"\bpurra\s*kiy?a\b",
    r"\bfinished\b",
    r"\bcompleted?\b",
    r"\bdone\b",
    r"\bsorted\b",
    r"\bhandled\b",
    r"\bsolved\b",
]
_RESOLVED_RE = re.compile("|".join(_RESOLVED_PATTERNS), re.IGNORECASE)


_EXTRACTOR_PROMPT = """You analyze one message from a user to their AI friend \
and return structured diary fields as JSON only (no prose, no markdown).

Return this exact JSON schema:
{
  "mood": "<one word: happy|excited|calm|neutral|tired|stressed|anxious|sad|angry|unknown>",
  "unresolved": ["<short open thread, max 6 words>", ...],
  "key_facts": ["<concrete personal update, max 10 words>", ...]
}

Rules:
- "unresolved" = things the user is worried about / waiting on / planning but not done.
- "key_facts" = real updates about their life/work (new project, moved city, started gym).
- Keep arrays short (0–3 items). Empty array if nothing fits.
- Never invent. If unsure, use "unknown" / [].

User message:
\"\"\"{text}\"\"\""""


class DiaryIntelligence:
    """Background extractor — never blocks the audio pipeline."""

    def __init__(self, diary: Diary) -> None:
        self.diary = diary
        self._client: Any = None
        self._init_client()

    def _init_client(self) -> None:
        if not settings.google_api_key:
            log.info("Diary extractor disabled (no GEMINI_API_KEY).")
            return
        try:
            import google.generativeai as genai  # type: ignore[import-not-found]

            genai.configure(api_key=settings.google_api_key)
            self._client = genai.GenerativeModel(settings.gemini_fallback_model)
            log.info("Diary extractor ready ({}).", settings.gemini_fallback_model)
        except Exception as exc:  # noqa: BLE001
            log.warning("Diary extractor init failed: {}", exc)
            self._client = None

    # ------------------------------------------------------------------
    def process_user_turn(self, text: str) -> None:
        """Main entry point — call once per user message."""
        clean = (text or "").strip()
        if not clean:
            return

        # 1. quick auto-resolve pass (no API call needed)
        self._auto_resolve(clean)

        # 2. structured extraction via Gemini (best effort, swallow errors)
        parsed = self._extract(clean)
        if parsed:
            self.diary.log_today(
                mood=parsed.get("mood") or None,
                unresolved=parsed.get("unresolved") or None,
                key_facts=parsed.get("key_facts") or None,
            )

    # ------------------------------------------------------------------
    def _auto_resolve(self, text: str) -> None:
        """If the user signals completion, mark the most recent unresolved item."""
        if not _RESOLVED_RE.search(text):
            return

        today = self.diary.get_today_or_none()
        if not today or not today.unresolved:
            return

        # Heuristic: if the sentence also mentions a keyword from an open thread,
        # resolve that specific one. Otherwise resolve the most recent.
        lower = text.lower()
        picked: str | None = None
        for item in today.unresolved:
            # overlap on any word >= 4 chars
            if any(tok for tok in item.lower().split() if len(tok) >= 4 and tok in lower):
                picked = item
                break

        target = picked or today.unresolved[-1]
        self.diary.mark_resolved(target)
        log.info("Auto-resolved diary thread: '{}'", target)

    def _extract(self, text: str) -> dict[str, Any] | None:
        if not self._client:
            return None
        try:
            resp = self._client.generate_content(
                _EXTRACTOR_PROMPT.format(text=text[:1500]),
                generation_config={"response_mime_type": "application/json"},
            )
            raw = getattr(resp, "text", "") or ""
            data = json.loads(raw)
            if not isinstance(data, dict):
                return None
            return {
                "mood": str(data.get("mood") or "").strip().lower() or None,
                "unresolved": _as_str_list(data.get("unresolved")),
                "key_facts": _as_str_list(data.get("key_facts")),
            }
        except Exception as exc:  # noqa: BLE001
            log.debug("Diary extraction skipped: {}", exc)
            return None


def _as_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
    return out[:5]  # cap to avoid runaway growth


__all__ = ["DiaryIntelligence"]
