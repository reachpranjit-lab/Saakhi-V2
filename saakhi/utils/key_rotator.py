"""
Multi-key rotator — bypass free-tier rate limits by cycling through 4 keys.

Usage:
    rotator = KeyRotator([key1, key2, key3, key4])
    for attempt in range(rotator.size()):
        key = rotator.current()
        try:
            call_api(key)
            break
        except RateLimitError:
            rotator.mark_exhausted()
            continue

Design notes:
- Keys marked exhausted go into a cool-down pool and auto-revive after 60s.
- Thread-safe (used from both heartbeat and audio loop).
- Accepts any list; filters empty/None automatically.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field


@dataclass
class _KeyState:
    value: str
    blacklisted_until: float = 0.0
    consecutive_fails: int = 0
    last_used: float = field(default_factory=time.time)


class KeyRotator:
    """Round-robin with transient blacklist on rate-limit errors."""

    COOLDOWN_BASE_S = 60.0  # 1 min baseline, doubles with consecutive fails

    def __init__(self, keys: list[str], name: str = "keys") -> None:
        cleaned = [k.strip() for k in keys if k and k.strip()]
        self._states = [_KeyState(value=k) for k in cleaned]
        self._idx = 0
        self._name = name
        self._lock = threading.Lock()

    # ---------------- public API ----------------
    def size(self) -> int:
        return len(self._states)

    def has_keys(self) -> bool:
        return self.size() > 0

    def current(self) -> str | None:
        """Return the next live key, or None if all are cooling down."""
        with self._lock:
            if not self._states:
                return None
            now = time.time()
            for _ in range(len(self._states)):
                state = self._states[self._idx]
                if state.blacklisted_until <= now:
                    state.last_used = now
                    return state.value
                self._idx = (self._idx + 1) % len(self._states)
            return None  # everyone is cooling down

    def advance(self) -> None:
        with self._lock:
            if self._states:
                self._idx = (self._idx + 1) % len(self._states)

    def mark_exhausted(self) -> None:
        """Current key hit 429 / quota — put it in cooldown."""
        with self._lock:
            if not self._states:
                return
            state = self._states[self._idx]
            state.consecutive_fails = min(state.consecutive_fails + 1, 6)
            cooldown = self.COOLDOWN_BASE_S * (2 ** (state.consecutive_fails - 1))
            state.blacklisted_until = time.time() + cooldown
            self._idx = (self._idx + 1) % len(self._states)

    def mark_success(self) -> None:
        with self._lock:
            if not self._states:
                return
            self._states[self._idx].consecutive_fails = 0

    def snapshot(self) -> list[dict]:
        """Diagnostic view — useful for `/status` or logs."""
        now = time.time()
        with self._lock:
            return [
                {
                    "idx": i,
                    "tail": s.value[-6:] if s.value else "",
                    "live": s.blacklisted_until <= now,
                    "cooldown_s": max(0.0, s.blacklisted_until - now),
                    "fails": s.consecutive_fails,
                }
                for i, s in enumerate(self._states)
            ]


__all__ = ["KeyRotator"]
