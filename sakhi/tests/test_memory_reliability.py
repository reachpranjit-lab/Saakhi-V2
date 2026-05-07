from __future__ import annotations

import asyncio
from types import SimpleNamespace

from core.agent import _strip_wake_word
from core.gemini_audio import GeminiAudioSession
from memory.mem0_manager import Mem0Manager


def test_mem0_manager_local_fallback_remembers_and_recalls(tmp_path) -> None:
    memory = Mem0Manager(user_id="test-user", db_path=str(tmp_path / "memory.db"))
    memory.remember("kal humne Sakhi memory bug ke baare mein baat ki thi", role="user")

    recalled = memory.recall("kal kya baat kiya tha?", limit=3)
    assert recalled
    assert "memory bug" in recalled[0]


def test_mem0_manager_local_memory_survives_new_instance(tmp_path) -> None:
    db_path = str(tmp_path / "memory.db")
    first = Mem0Manager(user_id="hitesh", db_path=db_path)
    first.remember("mera exam Friday ko hai", role="user")

    second = Mem0Manager(user_id="hitesh", db_path=db_path)
    assert any("exam Friday" in item for item in second.recall("yaad hai exam?", limit=5))


def test_strip_wake_word_preserves_inline_question() -> None:
    assert _strip_wake_word("sakhi kal kya baat kiya tha") == "kal kya baat kiya tha"
    assert _strip_wake_word("sakhiya screen mein kya hai") == "screen mein kya hai"
    assert _strip_wake_word("hey sakhi") == ""


def test_gemini_input_transcript_fires_only_on_turn_complete() -> None:
    """Partial transcripts must buffer silently; on_user_text fires once when turn_complete."""
    heard: list[str] = []
    session = GeminiAudioSession(on_audio=lambda _b: None, on_user_text=heard.append)

    partial = SimpleNamespace(
        server_content=SimpleNamespace(
            input_transcription=SimpleNamespace(text="boss mujhe yaad rakhna"),
            model_turn=None,
            output_transcription=None,
            turn_complete=False,
        )
    )
    complete = SimpleNamespace(
        server_content=SimpleNamespace(
            input_transcription=None,
            model_turn=None,
            output_transcription=None,
            turn_complete=True,
        )
    )

    # Two identical partials must not fire on_user_text
    asyncio.run(session._dispatch(partial))
    asyncio.run(session._dispatch(partial))
    assert heard == []

    # turn_complete flushes the buffer exactly once
    asyncio.run(session._dispatch(complete))
    assert heard == ["boss mujhe yaad rakhna"]
