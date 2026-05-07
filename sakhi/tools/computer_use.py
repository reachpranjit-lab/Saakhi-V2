"""
Unified computer-use facade for Sakhi.

This module reuses the smaller tool modules so Gemini sees one stable
capability surface while the implementation stays easy to test.
"""
from __future__ import annotations

from typing import Any

from tools.screen_vision import capture_screen, read_screen_text
from tools.windows_automation import focus_window, press_hotkey, type_text
from utils.logger import log


def take_screenshot(max_width: int = 1280) -> dict[str, Any]:
    path = capture_screen(max_width=max_width)
    if path:
        return {
            "status": "success",
            "message": "Screenshot captured.",
            "data": {"path": path},
        }
    return {
        "status": "error",
        "message": "Could not capture the screen. Pillow or screen access may be unavailable.",
    }


def read_screen() -> dict[str, Any]:
    text = read_screen_text()
    if text:
        return {
            "status": "success",
            "message": "Screen text read.",
            "data": {"text": text},
        }
    return {
        "status": "error",
        "message": "I could not read text from the screen. OCR may be unavailable or the screen may not contain readable text.",
    }


def type_into_active_window(text: str, interval: float = 0.02) -> dict[str, Any]:
    if not text:
        return {"status": "error", "message": "No text was provided to type."}
    if type_text(text, interval=interval):
        return {"status": "success", "message": "Text typed into the active window."}
    return {"status": "error", "message": "Could not type into the active window."}


def press_keys(keys: list[str]) -> dict[str, Any]:
    cleaned = [str(k).strip().lower() for k in keys if str(k).strip()]
    if not cleaned:
        return {"status": "error", "message": "No keys were provided."}
    if press_hotkey(*cleaned):
        return {
            "status": "success",
            "message": "Hotkey pressed.",
            "data": {"keys": cleaned},
        }
    return {"status": "error", "message": "Could not press the requested hotkey."}


def focus_app_window(title: str) -> dict[str, Any]:
    if not title.strip():
        return {"status": "error", "message": "No window title was provided."}
    if focus_window(title):
        return {"status": "success", "message": f"Focused window matching '{title}'."}
    return {"status": "error", "message": f"Could not find a window matching '{title}'."}


def click_at(x: int, y: int) -> dict[str, Any]:
    try:
        from pynput.mouse import Button, Controller  # type: ignore[import-not-found]

        mouse = Controller()
        mouse.position = (int(x), int(y))
        mouse.click(Button.left, 1)
        return {
            "status": "success",
            "message": "Clicked on the screen.",
            "data": {"x": int(x), "y": int(y)},
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("click_at failed: {}", exc)
        return {"status": "error", "message": "Could not click at that screen position."}


def active_window_info() -> dict[str, Any]:
    try:
        from pywinauto import Desktop  # type: ignore[import-not-found]

        window = Desktop(backend="uia").active()
        title = window.window_text() or ""
        return {
            "status": "success",
            "message": "Active window detected.",
            "data": {"title": title},
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("active_window_info failed: {}", exc)
        return {"status": "error", "message": "Could not detect the active window."}


__all__ = [
    "active_window_info",
    "click_at",
    "focus_app_window",
    "press_keys",
    "read_screen",
    "take_screenshot",
    "type_into_active_window",
]
