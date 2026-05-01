"""Clipboard read/write using pyperclip."""
from __future__ import annotations

from utils.logger import log


def read_clipboard() -> str:
    try:
        import pyperclip  # type: ignore[import-not-found]

        return pyperclip.paste() or ""
    except Exception as exc:  # noqa: BLE001
        log.warning("clipboard read failed: {}", exc)
        return ""


def write_clipboard(text: str) -> bool:
    try:
        import pyperclip  # type: ignore[import-not-found]

        pyperclip.copy(text)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("clipboard write failed: {}", exc)
        return False


__all__ = ["read_clipboard", "write_clipboard"]
