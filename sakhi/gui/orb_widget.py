"""
The pulsing orb — a custom-painted widget.

Uses a radial gradient that shifts color with agent state.
Pulse animation is tied to a QPropertyAnimation on a phase property.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from gui.styles import STATE_COLORS


class OrbWidget(QWidget):
    SIZE = 140

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        self._state: str = "idle"
        self._phase: float = 0.0

        self._anim = QPropertyAnimation(self, b"phase", self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1600)
        self._anim.setLoopCount(-1)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._anim.start()

    # ----- state binding from agent -----
    def set_state(self, state: str) -> None:
        self._state = state if state in STATE_COLORS else "idle"
        self.update()

    # ----- phase property (animated) -----
    def get_phase(self) -> float:
        return self._phase

    def set_phase(self, v: float) -> None:
        self._phase = v
        self.update()

    phase = Property(float, get_phase, set_phase)

    # ----- painting -----
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        inner_color, outer_color = STATE_COLORS[self._state]

        # phase oscillates 0->1->0; we want the outer glow to breathe
        breath = 1.0 - abs(self._phase - 0.5) * 2.0  # 0..1..0
        radius = self.width() / 2.0

        # soft outer glow
        glow = QRadialGradient(QPointF(radius, radius), radius)
        glow_outer = QColor(outer_color)
        glow_outer.setAlphaF(0.15 + 0.35 * breath)
        glow_mid = QColor(inner_color)
        glow_mid.setAlphaF(0.55)
        glow.setColorAt(0.0, glow_mid)
        glow.setColorAt(0.7, glow_outer)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))

        p.setBrush(QBrush(glow))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(0, 0, self.width(), self.height()))

        # inner core
        core_r = radius * (0.55 + 0.05 * breath)
        core = QRadialGradient(QPointF(radius, radius), core_r)
        core.setColorAt(0.0, QColor(inner_color).lighter(160))
        core.setColorAt(0.6, QColor(inner_color))
        core.setColorAt(1.0, QColor(outer_color))

        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(radius, radius), core_r, core_r)


__all__ = ["OrbWidget"]
