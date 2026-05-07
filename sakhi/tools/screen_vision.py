"""
Let Sakhi see the screen — OCR via pytesseract with image compression first,
so we stay light on low-end systems.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from config.settings import settings
from utils.logger import log


def _configure_tesseract() -> None:
    if settings.tesseract_path:
        try:
            from pathlib import Path
            import pytesseract  # type: ignore[import-not-found]

            path = Path(settings.tesseract_path.strip('"'))
            if path.is_dir():
                path = path / "tesseract.exe"
            pytesseract.pytesseract.tesseract_cmd = str(path)
        except Exception as exc:  # noqa: BLE001
            log.warning("Tesseract path config failed: {}", exc)


def capture_screen(max_width: int = 1280) -> str | None:
    """Grab the active screen, downscale, and write to a temp PNG. Returns path."""
    try:
        from PIL import ImageGrab  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        log.warning("Pillow missing, cannot capture screen: {}", exc)
        return None

    img = ImageGrab.grab()
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)))

    tmp = Path(tempfile.gettempdir()) / "sakhi_screen.png"
    img.save(tmp, optimize=True)
    return str(tmp)


def read_screen_text() -> str:
    """OCR the current screen. Returns extracted text or an empty string."""
    path = capture_screen()
    if not path:
        return ""
    try:
        import pytesseract  # type: ignore[import-not-found]

        _configure_tesseract()
        text: str = pytesseract.image_to_string(path)
        return text.strip()
    except Exception as exc:  # noqa: BLE001
        log.warning("OCR failed: {}", exc)
        return ""


__all__ = ["capture_screen", "read_screen_text"]
