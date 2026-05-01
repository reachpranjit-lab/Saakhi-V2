"""Lightweight system health probe — used by the proactive heartbeat."""
from __future__ import annotations

from typing import Any

from utils.logger import log


def battery_percent() -> int | None:
    try:
        import psutil  # type: ignore[import-not-found]

        batt = psutil.sensors_battery()
        if batt is None:
            return None
        return int(batt.percent)
    except Exception as exc:  # noqa: BLE001
        log.debug("battery probe failed: {}", exc)
        return None


def is_charging() -> bool | None:
    try:
        import psutil  # type: ignore[import-not-found]

        batt = psutil.sensors_battery()
        return bool(batt.power_plugged) if batt else None
    except Exception:  # noqa: BLE001
        return None


def cpu_percent() -> float:
    try:
        import psutil  # type: ignore[import-not-found]

        return float(psutil.cpu_percent(interval=0.3))
    except Exception:  # noqa: BLE001
        return 0.0


def ram_percent() -> float:
    try:
        import psutil  # type: ignore[import-not-found]

        return float(psutil.virtual_memory().percent)
    except Exception:  # noqa: BLE001
        return 0.0


def idle_seconds() -> int | None:
    """Windows-only: seconds since last mouse/keyboard input."""
    try:
        import ctypes
        from ctypes import Structure, c_uint, wintypes

        class LASTINPUTINFO(Structure):
            _fields_ = [("cbSize", c_uint), ("dwTime", c_uint)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            return None
        millis: Any = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
        return int(millis / 1000)
    except Exception:  # noqa: BLE001
        return None


def snapshot() -> dict[str, Any]:
    return {
        "battery": battery_percent(),
        "charging": is_charging(),
        "cpu": cpu_percent(),
        "ram": ram_percent(),
        "idle_seconds": idle_seconds(),
    }


__all__ = [
    "battery_percent",
    "is_charging",
    "cpu_percent",
    "ram_percent",
    "idle_seconds",
    "snapshot",
]
