"""Tiny, dependency-free helpers used across the codebase."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any, Callable, Coroutine


def now_iso() -> str:
    """Current local time as ISO 8601 string."""
    return datetime.now().isoformat(timespec="seconds")


def time_of_day_greeting() -> str:
    hour = datetime.now().hour
    if hour < 5:
        return "up late"
    if hour < 12:
        return "good morning"
    if hour < 17:
        return "good afternoon"
    if hour < 21:
        return "good evening"
    return "good night"


def debounce(seconds: float) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Simple debouncer — drops calls that happen within `seconds` of the previous one."""
    last_call: dict[str, float] = {"t": 0.0}

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            now = time.monotonic()
            if now - last_call["t"] < seconds:
                return None
            last_call["t"] = now
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run an async coroutine from sync code, working whether or not a loop exists."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    else:
        return loop.create_task(coro)


__all__ = ["now_iso", "time_of_day_greeting", "debounce", "run_async"]
