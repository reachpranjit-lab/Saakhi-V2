"""
Smoke tests — no audio / GUI / network required.
"""
from __future__ import annotations


def test_settings_loads() -> None:
    from config.settings import settings

    assert settings.app_name
    assert settings.wake_word == settings.wake_word.lower()


def test_persona_formatting() -> None:
    from config.persona import build_system_prompt

    prompt = build_system_prompt("Ravi")
    assert "Ravi" in prompt
    assert "Sakhi" in prompt
    assert "Hitesh" in prompt
    assert "creator" in prompt.lower()
    assert "Teacher mode" in prompt
    assert "learning progress" in prompt
    assert "tool" in prompt.lower()  # boundary statement present
    assert "boss" in prompt
    assert "MJ-inspired" in prompt
    assert "Confirmation rule" in prompt


def test_history_roundtrip(tmp_path) -> None:
    from memory.sql_db import ChatHistory

    h = ChatHistory(db_path=str(tmp_path / "test.db"))
    h.add("user", "hello")
    h.add("assistant", "hey there")

    recent = h.recent()
    assert len(recent) == 2
    assert recent[0].role == "user"
    assert recent[1].content == "hey there"


def test_vector_store_graceful_without_chroma(tmp_path, monkeypatch) -> None:
    # If chroma isn't installed, it should still construct and no-op.
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    from memory.vector_store import VectorStore

    vs = VectorStore()
    vs.add("doc1", "hello world")  # should never raise
    assert isinstance(vs.query("hello"), list)
