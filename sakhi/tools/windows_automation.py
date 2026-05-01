"""
Thin wrappers around pywinauto + pynput for common Windows actions.

Kept deliberately small — every function has one job.
"""
from __future__ import annotations

import time
from typing import Any

from utils.logger import log


def type_text(text: str, interval: float = 0.02) -> bool:
    try:
        from pynput.keyboard import Controller  # type: ignore[import-not-found]

        kb = Controller()
        for ch in text:
            kb.type(ch)
            time.sleep(interval)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("type_text failed: {}", exc)
        return False


def press_hotkey(*keys: str) -> bool:
    """e.g. press_hotkey('ctrl', 'c')."""
    try:
        from pynput.keyboard import Controller, Key  # type: ignore[import-not-found]

        kb = Controller()
        resolved: list[Any] = []
        for k in keys:
            resolved.append(getattr(Key, k, k))
        for k in resolved:
            kb.press(k)
        for k in reversed(resolved):
            kb.release(k)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("press_hotkey failed: {}", exc)
        return False


def focus_window(title_substr: str) -> bool:
    try:
        from pywinauto import Desktop  # type: ignore[import-not-found]

        for w in Desktop(backend="uia").windows():
            if title_substr.lower() in (w.window_text() or "").lower():
                w.set_focus()
                return True
    except Exception as exc:  # noqa: BLE001
        log.warning("focus_window failed: {}", exc)
    return False


__all__ = ["type_text", "press_hotkey", "focus_window"]
