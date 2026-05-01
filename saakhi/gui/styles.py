"""Saakhi's color palette + QSS snippets."""
from __future__ import annotations

# A warm, low-sat palette — *not* the usual purple/violet AI slop.
# Deep teal base, copper accent, soft cream highlights.
COLORS = {
    "bg": "#0f1b1e",        # deep teal-black
    "bg_soft": "#17292d",
    "accent": "#d98e5a",    # warm copper
    "accent_soft": "#f2c29b",
    "text": "#e9f0ef",
    "muted": "#7f8e8d",
    "danger": "#d9534f",
    "ok": "#6fbf73",
}

# Orb state -> color pair used in the radial gradient.
STATE_COLORS = {
    "idle":      ("#2a4a4f", "#0f1b1e"),
    "listening": ("#d98e5a", "#7a3e1f"),  # copper pulse
    "thinking":  ("#f2c29b", "#a05a30"),  # pale copper
    "speaking":  ("#8ed7c6", "#1c5b52"),  # calm mint
    "error":     ("#d9534f", "#5c1f1d"),
    "quiet":     ("#3a4348", "#1a1f22"),  # dim graphite — do-not-disturb
}

HOVER_QSS = f"""
QToolTip {{
    background: {COLORS["bg_soft"]};
    color: {COLORS["text"]};
    border: 1px solid {COLORS["accent"]};
    padding: 6px 10px;
    border-radius: 6px;
    font-family: 'Fraunces', 'Georgia', serif;
}}
"""

__all__ = ["COLORS", "STATE_COLORS", "HOVER_QSS"]
