"""One-call launcher for installed apps via AppOpener."""
from __future__ import annotations

from utils.logger import log


def open_app(name: str) -> bool:
    """Open an installed app (Spotify, VS Code, Chrome, etc.)."""
    try:
        from AppOpener import open as app_open  # type: ignore[import-not-found]

        app_open(name, match_closest=True, throw_error=False)
        log.info("Opened app: {}", name)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("open_app({}) failed: {}", name, exc)
        return False


def close_app(name: str) -> bool:
    try:
        from AppOpener import close as app_close  # type: ignore[import-not-found]

        app_close(name, match_closest=True, throw_error=False)
        log.info("Closed app: {}", name)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("close_app({}) failed: {}", name, exc)
        return False


__all__ = ["open_app", "close_app"]
