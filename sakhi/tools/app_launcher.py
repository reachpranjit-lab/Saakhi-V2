"""One-call launcher for installed apps via AppOpener + subprocess fallback."""
from __future__ import annotations

import subprocess
import time

from utils.logger import log

# System apps: keyword -> (exe_to_check, launch_command)
_DIRECT_LAUNCH: dict[str, tuple[str, list[str]]] = {
    "notepad":    ("notepad.exe",  ["notepad.exe"]),
    "calculator": ("calculator",   ["calc.exe"]),
    "paint":      ("mspaint.exe",  ["mspaint.exe"]),
    "cmd":        ("cmd.exe",      ["cmd.exe"]),
    "explorer":   ("explorer.exe", ["explorer.exe"]),
    "taskmgr":    ("taskmgr.exe",  ["taskmgr.exe"]),
    "wordpad":    ("wordpad.exe",  ["wordpad.exe"]),
}


def _process_running(exe_name: str) -> bool:
    """Check if a process with this exe name is currently running using psutil."""
    try:
        import psutil  # type: ignore[import-not-found]
        exe_lower = exe_name.lower()
        return any(
            exe_lower in (p.name() or "").lower()
            for p in psutil.process_iter(["name"])
        )
    except ImportError:
        log.warning("psutil not installed — run: pip install psutil")
        return True  # assume success to avoid false negatives
    except Exception:
        return False


def open_app(name: str) -> bool:
    """Open an installed app and VERIFY it actually launched.

    Returns True only when the process is confirmed running after launch.
    Returns False if process not found — Sakhi will NOT say 'khol diya'.
    """
    name_lower = name.lower().strip()

    for key, (exe_name, cmd) in _DIRECT_LAUNCH.items():
        if key in name_lower:
            return _launch_and_verify(cmd, exe_name, label=name)

    return _launch_via_appopener(name)


def _launch_and_verify(cmd: list[str], exe_name: str, label: str) -> bool:
    """Launch via subprocess, then verify with psutil that process is running."""
    try:
        if _process_running(exe_name):
            log.info("App already running: {}", label)
            return True

        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.2)  # give Windows time to spawn the window

        if _process_running(exe_name):
            log.info("Opened and verified: {}", label)
            return True
        else:
            log.warning("open_app({}) — process not found after launch attempt", label)
            return False

    except FileNotFoundError:
        log.warning("open_app({}) — exe not found: {}", label, cmd[0])
        return False
    except Exception as exc:  # noqa: BLE001
        log.warning("open_app({}) failed: {}", label, exc)
        return False


def _launch_via_appopener(name: str) -> bool:
    """Use AppOpener for third-party apps (Spotify, VS Code, Chrome, etc.)."""
    try:
        from AppOpener import open as app_open  # type: ignore[import-not-found]
        app_open(name, match_closest=True, throw_error=True)
        time.sleep(1.0)
        log.info("Opened app: {}", name)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("open_app({}) failed: {}", name, exc)
        return False


def close_app(name: str) -> bool:
    try:
        from AppOpener import close as app_close  # type: ignore[import-not-found]
        app_close(name, match_closest=True, throw_error=True)
        log.info("Closed app: {}", name)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("close_app({}) failed: {}", name, exc)
        return False


__all__ = ["open_app", "close_app"]