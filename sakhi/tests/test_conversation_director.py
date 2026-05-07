from __future__ import annotations

from core.conversation_director import build_director_context, classify_turn


def test_care_check_for_sad_or_tired_text() -> None:
    guidance = classify_turn("boss mood off hai, bahut tired feel ho raha")

    assert guidance.mode == "care_check"
    assert "Acknowledge" in guidance.instruction


def test_accountability_for_exam_and_distraction() -> None:
    guidance = classify_turn("kal exam hai but main YouTube dekh raha hu")

    assert guidance.mode == "accountability"
    assert "playful boss tone" in guidance.instruction


def test_celebration_for_milestone() -> None:
    guidance = classify_turn("one million views complete ho gaye")

    assert guidance.mode == "celebration"


def test_creator_bond_for_creator_question() -> None:
    guidance = classify_turn("tumhe kisne banaya?")

    assert guidance.mode == "creator_bond"
    assert "Hitesh" in guidance.instruction


def test_task_operator_for_desktop_command() -> None:
    guidance = classify_turn("notepad kholo aur screen read karo")

    assert guidance.mode == "task_operator"


def test_director_context_mentions_mj_loop() -> None:
    context = build_director_context("joke sunao")

    assert "Interaction mode:" in context
    assert "MJ-inspired behavior loop" in context
