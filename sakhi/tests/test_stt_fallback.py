"""
Tests for STTFallback — utterance buffering + end-of-speech detection.

The actual recognize_google() network call is never made here; we just verify
the buffering/VAD state machine works as advertised.
"""
from __future__ import annotations

import time
from typing import Iterable

import pytest

from core.stt_fallback import STTFallback


class _FakeVAD:
    """VAD stub driven by a scripted bool sequence."""

    def __init__(self, sequence: Iterable[bool]) -> None:
        self._iter = iter(sequence)

    def is_speech(self, _chunk: bytes, _rate: int | None = None) -> bool:
        try:
            return next(self._iter)
        except StopIteration:
            return False


def _silence(n: int = 320) -> bytes:
    return b"\x00" * n


def _tone(n: int = 320) -> bytes:
    return b"\x01\x02" * (n // 2)


def test_returns_none_until_utterance_ends() -> None:
    vad = _FakeVAD([True, True, True])
    stt = STTFallback(vad=vad)  # type: ignore[arg-type]
    assert stt.feed(_tone()) is None
    assert stt.feed(_tone()) is None
    assert stt.feed(_tone()) is None  # still speaking — no flush yet


def test_flushes_after_trailing_silence(monkeypatch: pytest.MonkeyPatch) -> None:
    # Speech for 0.5s then silence for >1s should flush a non-empty buffer.
    fake_clock = {"t": 0.0}

    def fake_monotonic() -> float:
        return fake_clock["t"]

    monkeypatch.setattr(time, "monotonic", fake_monotonic)

    # Two speech chunks, then four silence chunks (timing controlled by fake clock)
    vad = _FakeVAD([True, True, False, False, False])
    stt = STTFallback(vad=vad)  # type: ignore[arg-type]

    fake_clock["t"] = 0.0
    assert stt.feed(_tone()) is None  # speech start
    fake_clock["t"] = 0.5
    assert stt.feed(_tone()) is None  # still speaking
    fake_clock["t"] = 1.0
    assert stt.feed(_silence()) is None  # silence starts
    fake_clock["t"] = 1.5
    assert stt.feed(_silence()) is None  # only 0.5s silence — not enough yet
    fake_clock["t"] = 2.5
    out = stt.feed(_silence())  # now 1.5s of silence — flush
    assert out is not None
    assert len(out) > 0  # captured speech + tail silence


def test_ignores_micro_blips() -> None:
    """A single speech chunk shorter than MIN_SPEECH_DURATION must not flush."""
    vad = _FakeVAD([True, False, False, False])
    stt = STTFallback(vad=vad)  # type: ignore[arg-type]
    stt.MIN_SPEECH_DURATION_S = 1.0  # raise threshold so 1 chunk can't qualify
    assert stt.feed(_tone()) is None
    # silence chunks — duration too short to count as a real utterance
    assert stt.feed(_silence()) is None
    assert stt.feed(_silence()) is None


def test_reset_clears_buffer() -> None:
    vad = _FakeVAD([True, True, True])
    stt = STTFallback(vad=vad)  # type: ignore[arg-type]
    stt.feed(_tone())
    stt.feed(_tone())
    stt.reset()
    # After reset, the next non-speech chunk should yield nothing
    vad2 = _FakeVAD([False])
    stt._vad = vad2  # type: ignore[assignment]
    assert stt.feed(_silence()) is None


def test_transcribe_empty_returns_empty_string() -> None:
    stt = STTFallback()
    assert stt.transcribe(b"") == ""
