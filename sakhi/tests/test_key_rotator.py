"""
Tests for KeyRotator — the brains behind free-tier multi-key bypass.
"""
from __future__ import annotations

import time

from utils.key_rotator import KeyRotator


def test_empty_rotator() -> None:
    r = KeyRotator([])
    assert r.size() == 0
    assert not r.has_keys()
    assert r.current() is None


def test_filters_blanks() -> None:
    r = KeyRotator(["   ", "", "abc", None])  # type: ignore[list-item]
    assert r.size() == 1
    assert r.current() == "abc"


def test_round_robin() -> None:
    r = KeyRotator(["k1", "k2", "k3"])
    first = r.current()
    r.advance()
    second = r.current()
    r.advance()
    third = r.current()
    r.advance()
    fourth = r.current()
    assert first == "k1"
    assert second == "k2"
    assert third == "k3"
    assert fourth == "k1"  # wrapped


def test_blacklist_rotates_and_excludes() -> None:
    r = KeyRotator(["k1", "k2", "k3"])
    assert r.current() == "k1"
    r.mark_exhausted()  # blacklists k1, advances to k2
    assert r.current() == "k2"
    r.mark_exhausted()  # blacklists k2, advances to k3
    assert r.current() == "k3"


def test_all_cooling_returns_none() -> None:
    r = KeyRotator(["k1", "k2"])
    r.mark_exhausted()
    r.mark_exhausted()
    assert r.current() is None  # both in cooldown


def test_cooldown_expires(monkeypatch) -> None:
    r = KeyRotator(["k1"])
    r.COOLDOWN_BASE_S = 0.01  # 10ms for test
    r.mark_exhausted()
    assert r.current() is None
    time.sleep(0.05)
    assert r.current() == "k1"  # revived after cooldown


def test_success_resets_fail_count() -> None:
    r = KeyRotator(["k1", "k2"])
    r.mark_exhausted()
    # k2 now current; succeed on it
    r.mark_success()
    snap = r.snapshot()
    assert snap[1]["fails"] == 0


def test_snapshot_shape() -> None:
    r = KeyRotator(["abcdef123456", "xyz789987"])
    snap = r.snapshot()
    assert len(snap) == 2
    assert {"idx", "tail", "live", "cooldown_s", "fails"} <= snap[0].keys()
