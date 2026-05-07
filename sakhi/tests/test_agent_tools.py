from __future__ import annotations

from types import SimpleNamespace

import core.agent as agent_mod
from core.agent import SakhiAgent, _execute_tool, _maybe_execute_local_tool


def test_execute_open_app_success(monkeypatch) -> None:
    monkeypatch.setattr(agent_mod, "open_app", lambda name: name == "notepad")

    result = _execute_tool("1", "open_app", {"name": "notepad"})

    assert result["status"] == "success"
    assert "opened" in result["message"]


def test_execute_open_app_missing_name() -> None:
    result = _execute_tool("1", "open_app", {})

    assert result["status"] == "error"
    assert "No app name" in result["message"]


def test_execute_clipboard_write_failure(monkeypatch) -> None:
    monkeypatch.setattr(agent_mod, "write_clipboard", lambda text: False)

    result = _execute_tool("1", "write_clipboard", {"text": "hello"})

    assert result["status"] == "error"
    assert "clipboard" in result["message"].lower()


def test_execute_press_hotkey_accepts_string(monkeypatch) -> None:
    captured = {}

    def fake_press_keys(keys):
        captured["keys"] = keys
        return {"status": "success", "message": "ok"}

    monkeypatch.setattr(agent_mod, "press_keys", fake_press_keys)

    result = _execute_tool("1", "press_hotkey", {"keys": "ctrl+c"})

    assert result["status"] == "success"
    assert captured["keys"] == ["ctrl", "c"]


def test_execute_search_requires_query() -> None:
    result = _execute_tool("1", "search_web", {"query": "   "})

    assert result["status"] == "error"
    assert "query" in result["message"].lower()


def test_send_email_requires_confirmation() -> None:
    result = _execute_tool(
        "1",
        "send_email",
        {"to": "a@example.com", "subject": "hi", "body": "hello"},
    )

    assert result["status"] == "needs_confirmation"
    assert result["data"]["tool"] == "send_email"


def test_confirmed_send_email_can_execute(monkeypatch) -> None:
    monkeypatch.setattr(agent_mod, "send_email", lambda to, subject, body: True)

    result = _execute_tool(
        "1",
        "send_email",
        {
            "to": "a@example.com",
            "subject": "hi",
            "body": "hello",
            "confirmed": True,
        },
    )

    assert result["status"] == "success"


def test_risky_hotkey_requires_confirmation() -> None:
    result = _execute_tool("1", "press_hotkey", {"keys": "alt+f4"})

    assert result["status"] == "needs_confirmation"


def test_execute_system_status_uses_standard_shape(monkeypatch) -> None:
    monkeypatch.setattr(
        agent_mod,
        "system_snapshot",
        lambda: {"battery": 80, "charging": True, "cpu": 12.0, "ram": 50.0},
    )

    result = _execute_tool("1", "get_system_status", {})

    assert result["status"] == "success"
    assert result["data"]["battery"] == 80


def test_ollama_local_tool_router_opens_obvious_app(monkeypatch) -> None:
    monkeypatch.setattr(agent_mod, "open_app", lambda name: name == "notepad")

    result = _maybe_execute_local_tool("notepad kholo")

    assert result is not None
    assert result["status"] == "success"


def test_build_turn_context_includes_language_tool_and_recall() -> None:
    agent = object.__new__(SakhiAgent)
    agent.history = SimpleNamespace(
        recent=lambda limit=6: [
            SimpleNamespace(role="user", content="kal meeting thi"),
            SimpleNamespace(role="assistant", content="haan, yaad hai"),
        ]
    )
    agent.memory = SimpleNamespace(recall=lambda text, limit=3: ["User prefers Hinglish"])
    agent.vector = SimpleNamespace(query=lambda text, k=3: ["Project Sakhi"])
    agent.profile = SimpleNamespace(context_lines=lambda: ["User age: 24"])

    context = agent._build_turn_context("notepad kholo")

    assert "Hindi, Hinglish, or Indian English" in context
    assert "confirm success only when tool status is success" in context
    assert "Interaction mode: task_operator" in context
    assert "User prefers Hinglish" in context
    assert "Project Sakhi" in context
    assert "User age: 24" in context
