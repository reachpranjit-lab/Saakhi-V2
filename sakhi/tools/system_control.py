"""
System control tools — MJ-like PC management capabilities.
Lock screen, wallpaper change, volume control, etc.
"""
from __future__ import annotations

import os
import subprocess
from typing import Any

from utils.logger import log


def lock_pc() -> dict[str, Any]:
    """Lock the Windows screen."""
    try:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
        return {"status": "success", "message": "PC lock kar diya boss."}
    except Exception as exc:  # noqa: BLE001
        log.warning("lock_pc failed: {}", exc)
        return {"status": "error", "message": "PC lock nahi ho paaya."}


def shutdown_pc(delay_seconds: int = 10) -> dict[str, Any]:
    """Shutdown the PC after a short delay."""
    try:
        subprocess.run(["shutdown", "/s", "/t", str(delay_seconds)], check=True)
        return {"status": "success", "message": f"PC {delay_seconds} seconds mein shutdown hoga boss."}
    except Exception as exc:  # noqa: BLE001
        log.warning("shutdown_pc failed: {}", exc)
        return {"status": "error", "message": "Shutdown command nahi chala."}


def restart_pc(delay_seconds: int = 10) -> dict[str, Any]:
    """Restart the PC after a short delay."""
    try:
        subprocess.run(["shutdown", "/r", "/t", str(delay_seconds)], check=True)
        return {"status": "success", "message": f"PC {delay_seconds} seconds mein restart hoga boss."}
    except Exception as exc:  # noqa: BLE001
        log.warning("restart_pc failed: {}", exc)
        return {"status": "error", "message": "Restart command nahi chala."}


def set_volume(level: int) -> dict[str, Any]:
    """Set system volume (0–100)."""
    level = max(0, min(100, int(level)))
    try:
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume  # type: ignore[import-not-found]
        from comtypes import CLSCTX_ALL  # type: ignore[import-not-found]

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = interface.QueryInterface(IAudioEndpointVolume)
        scalar = level / 100.0
        volume.SetMasterVolumeLevelScalar(scalar, None)
        return {"status": "success", "message": f"Volume {level}% kar diya boss."}
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        log.warning("pycaw volume set failed: {}", exc)

    # Fallback via PowerShell
    try:
        script = f"[audio]::Volume = {level / 100.0}"
        ps_script = (
            f"$wshShell = New-Object -ComObject WScript.Shell; "
            f"for($i=0; $i -lt 50; $i++){{$wshShell.SendKeys([char]174)}}; "
            f"$steps = [math]::Round({level}/2); "
            f"for($i=0; $i -lt $steps; $i++){{$wshShell.SendKeys([char]175)}}"
        )
        subprocess.run(
            ["powershell", "-NonInteractive", "-Command", ps_script],
            timeout=5,
            capture_output=True,
        )
        return {"status": "success", "message": f"Volume approximately {level}% set kiya boss."}
    except Exception as exc:  # noqa: BLE001
        log.warning("volume fallback failed: {}", exc)
        return {"status": "error", "message": "Volume change nahi ho paaya."}


def change_wallpaper(image_path: str | None = None) -> dict[str, Any]:
    """Change desktop wallpaper. If no path given, picks a random one from Windows defaults."""
    try:
        import ctypes
        import glob
        import random

        if not image_path:
            # Pick from Windows spotlight or default wallpapers
            candidates = glob.glob(
                r"C:\Windows\Web\Wallpaper\**\*.jpg", recursive=True
            ) + glob.glob(r"C:\Windows\Web\Wallpaper\**\*.png", recursive=True)
            if not candidates:
                return {"status": "error", "message": "Koi wallpaper nahi mila. Path dein."}
            image_path = random.choice(candidates)

        if not os.path.exists(image_path):
            return {"status": "error", "message": f"Wallpaper file nahi mili: {image_path}"}

        SPI_SETDESKWALLPAPER = 20
        ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, image_path, 3)
        return {
            "status": "success",
            "message": "Naya wallpaper laga diya boss!",
            "data": {"path": image_path},
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("change_wallpaper failed: {}", exc)
        return {"status": "error", "message": "Wallpaper change nahi ho paaya."}


def open_show_desktop() -> dict[str, Any]:
    """Show desktop / minimize all windows."""
    try:
        import ctypes
        ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0)   # Win key down
        ctypes.windll.user32.keybd_event(0x44, 0, 0, 0)   # D key down
        ctypes.windll.user32.keybd_event(0x44, 0, 2, 0)   # D key up
        ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0)   # Win key up
        return {"status": "success", "message": "Desktop pe aa gaye boss."}
    except Exception as exc:  # noqa: BLE001
        log.warning("show_desktop failed: {}", exc)
        return {"status": "error", "message": "Desktop nahi khul paaya."}


__all__ = [
    "change_wallpaper",
    "lock_pc",
    "open_show_desktop",
    "restart_pc",
    "set_volume",
    "shutdown_pc",
]
