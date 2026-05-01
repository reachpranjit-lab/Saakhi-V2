"""
Saakhi — Entry Point.

Boots the PySide6 GUI, wires the agent, and starts the proactive heartbeat.
"""
from __future__ import annotations

import signal
import sys
from pathlib import Path

from config.settings import settings
from utils.logger import log


def _banner() -> None:
    log.info("=" * 56)
    log.info(f"   {settings.app_name}  —  hello, {settings.user_name}")
    log.info(f"   model: {settings.gemini_model}")
    log.info(f"   wake word: '{settings.wake_word}'")
    log.info("=" * 56)


def main() -> int:
    _banner()

    Path(settings.memory_db_path).parent.mkdir(parents=True, exist_ok=True)
    Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)

    # Lazy imports keep cold-start under 3 seconds on low-end systems.
    from PySide6.QtWidgets import QApplication

    from core.agent import SaakhiAgent
    from gui.main_window import OrbWindow

    app = QApplication(sys.argv)
    app.setApplicationName(settings.app_name)
    app.setQuitOnLastWindowClosed(True)

    agent = SaakhiAgent()
    window = OrbWindow(agent=agent)
    window.show()

    agent.start()

    # Let Ctrl+C actually kill the Qt loop.
    signal.signal(signal.SIGINT, lambda *_: app.quit())

    try:
        exit_code = app.exec()
    finally:
        agent.stop()
        log.info("Saakhi signed off. Take care.")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
