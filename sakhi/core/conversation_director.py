"""
Deterministic turn director for Sakhi's MJ-inspired companion style.

The model still writes the natural reply. This module only chooses the private
mode guidance that should be injected into a turn.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TurnGuidance:
    mode: str
    instruction: str


_CARE_WORDS = {
    "sad",
    "udaas",
    "udas",
    "tired",
    "thak",
    "stress",
    "stressed",
    "anxious",
    "depressed",
    "lonely",
    "akela",
    "pareshan",
    "mann nahi",
    "man nahi",
    "mood off",
}

_ACCOUNTABILITY_WORDS = {
    "exam",
    "assignment",
    "deadline",
    "study",
    "padhai",
    "padhna",
    "project",
    "homework",
    "practical",
    "reel dekh",
    "youtube dekh",
    "game khel",
    "procrastinate",
    "bore",
}

_CELEBRATION_WORDS = {
    "done",
    "complete",
    "completed",
    "ho gaya",
    "milestone",
    "views",
    "subscribers",
    "won",
    "win",
    "passed",
    "selected",
    "party",
}

_CREATOR_WORDS = {
    "creator",
    "created you",
    "banaya",
    "kisne banaya",
    "hitesh",
    "owner",
    "developer",
}

_TASK_WORDS = {
    "open",
    "close",
    "khol",
    "band",
    "search",
    "type",
    "copy",
    "paste",
    "clipboard",
    "screen",
    "screenshot",
    "email",
    "weather",
    "battery",
    "window",
    "click",
    "hotkey",
}

_PLAYFUL_WORDS = {
    "joke",
    "mazaak",
    "funny",
    "pretty",
    "cute",
    "pyaari",
    "pyaara",
    "bored",
    "bore",
    "movie",
    "party",
}


def classify_turn(text: str, recent_text: str = "") -> TurnGuidance:
    haystack = f"{text} {recent_text}".lower()

    if _has_any(haystack, _TASK_WORDS):
        return TurnGuidance(
            "task_operator",
            (
                "Mode: task_operator. Be warm but action-first. Call the right tool when a "
                "safe tool can do the task. Confirm completion only from tool success. "
                "For risky actions, ask for confirmation instead of executing."
            ),
        )

    if _has_any(haystack, _CREATOR_WORDS):
        return TurnGuidance(
            "creator_bond",
            (
                "Mode: creator_bond. Speak proudly and warmly about Hitesh as your creator. "
                "Stay short, loyal, and natural. Do not invent fake biographical details."
            ),
        )

    if _has_any(haystack, _CARE_WORDS):
        return TurnGuidance(
            "care_check",
            (
                "Mode: care_check. Use Hitesh if the moment feels personal. Acknowledge the "
                "feeling first, do not lecture, then gently offer one small next step."
            ),
        )

    if _has_any(haystack, _ACCOUNTABILITY_WORDS):
        return TurnGuidance(
            "accountability",
            (
                "Mode: accountability. Use a playful boss tone. Lightly challenge distraction, "
                "remind the user of the goal, and suggest one concrete action before asking."
            ),
        )

    if _has_any(haystack, _CELEBRATION_WORDS):
        return TurnGuidance(
            "celebration",
            (
                "Mode: celebration. Celebrate like a close companion, with a tiny tease if it "
                "fits. Keep it short and do not derail the user's momentum."
            ),
        )

    if _has_any(haystack, _PLAYFUL_WORDS):
        return TurnGuidance(
            "playful_companion",
            (
                "Mode: playful_companion. Keep Sakhi original: warm, cheeky, Hinglish-friendly, "
                "and not a clone. Tease gently, never meanly."
            ),
        )

    return TurnGuidance(
        "playful_companion",
        (
            "Mode: playful_companion. Default to short, natural companion energy. Mostly call "
            "the user boss; use Hitesh for emotional or serious moments."
        ),
    )


def build_director_context(text: str, recent_text: str = "") -> str:
    guidance = classify_turn(text, recent_text)
    return (
        f"Interaction mode: {guidance.mode}\n"
        f"{guidance.instruction}\n"
        "MJ-inspired behavior loop: notice, care or lightly tease, offer help, act only when safe, react naturally."
    )


def _has_any(text: str, words: set[str]) -> bool:
    return any(word in text for word in words)


__all__ = ["TurnGuidance", "build_director_context", "classify_turn"]
