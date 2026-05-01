"""
Frameless, transparent, always-on-top orb window.

Click to toggle listen. Right-click for mini-menu. Drag to move.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QMouseEvent
from PySide6.QtWidgets import QApplication, QMenu, QVBoxLayout, QWidget

from config.settings import settings
from gui.orb_widget import OrbWidget
from gui.styles import HOVER_QSS
from utils.logger import log

if TYPE_CHECKING:
    from core.agent import AgentState, SaakhiAgent


class OrbWindow(QWidget):
    state_changed = Signal(str)

    def __init__(self, agent: "SaakhiAgent") -> None:
        super().__init__()
        self.agent = agent

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if settings.orb_always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(settings.orb_opacity)
        self.setStyleSheet(HOVER_QSS)
        self.setToolTip("Saakhi — click to talk, right-click for menu")

        self.orb = OrbWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.orb)

        self._drag_offset: QPoint | None = None
        self._position_orb()

        # Bridge agent state -> widget via Qt signal (thread-safe).
        self.state_changed.connect(self._apply_state)
        agent.on_state_change = lambda s: self.state_changed.emit(s.value)

        # keep-alive timer, purely cosmetic — ensures repaints even when idle
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.orb.update)
        self._timer.start()

    # ------------------------------------------------------------------
    def _position_orb(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        margin = 24
        w, h = self.orb.SIZE, self.orb.SIZE
        pos = settings.orb_position

        if pos == "top-left":
            x, y = margin, margin
        elif pos == "bottom-left":
            x, y = margin, screen.height() - h - margin
        elif pos == "bottom-right":
            x, y = screen.width() - w - margin, screen.height() - h - margin
        else:  # top-right default
            x, y = screen.width() - w - margin, margin

        self.setGeometry(x, y, w, h)

    def _apply_state(self, state_value: str) -> None:
        self.orb.set_state(state_value)
        self.setToolTip(f"Saakhi — {state_value}")

    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.pos()
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_menu()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        moved = self._drag_offset is not None
        self._drag_offset = None
        # A "tap" (no real drag) toggles listen.
        if moved and event.button() == Qt.MouseButton.LeftButton:
            delta = (event.globalPosition().toPoint() - self.pos()).manhattanLength()
            if delta < 8:
                self.agent.toggle_listen()

    # ------------------------------------------------------------------
    def _show_menu(self) -> None:
        menu = QMenu(self)

        act_talk = QAction("Talk to Saakhi", menu)
        act_talk.triggered.connect(self.agent.toggle_listen)
        menu.addAction(act_talk)

        quiet_label = "Disable quiet mode" if self.agent.quiet_mode else "Enable quiet mode"
        act_quiet = QAction(quiet_label, menu)
        act_quiet.triggered.connect(self.agent.toggle_quiet_mode)
        menu.addAction(act_quiet)

        act_hide = QAction("Hide orb", menu)
        act_hide.triggered.connect(self.hide)
        menu.addAction(act_hide)

        menu.addSeparator()
        act_quit = QAction("Quit Saakhi", menu)
        act_quit.triggered.connect(QApplication.instance().quit)
        menu.addAction(act_quit)

        menu.exec(QCursor.pos())

    def closeEvent(self, event) -> None:  # noqa: N802
        log.info("Orb window closing.")
        super().closeEvent(event)


__all__ = ["OrbWindow"]
