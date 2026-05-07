"""
Weather via wttr.in — completely free, no API key needed.
Returns a natural language string like "Delhi: Haze, 32°C (feels like 38°C)".
"""
from __future__ import annotations

from config.settings import settings
from utils.logger import log


def current_weather(city: str | None = None) -> str | None:
    target = (city or settings.default_city).strip()
    if not target:
        return None
    try:
        import requests

        resp = requests.get(
            f"https://wttr.in/{target}",
            params={"format": "j1"},
            timeout=10,
            headers={"User-Agent": "Sakhi-AI/2.0"},
        )
        resp.raise_for_status()
        data = resp.json()

        current = data["current_condition"][0]
        desc = current["weatherDesc"][0]["value"]
        temp_c = current["temp_C"]
        feels_c = current["FeelsLikeC"]

        return f"{target}: {desc}, {temp_c}°C (feels like {feels_c}°C)"
    except Exception as exc:  # noqa: BLE001
        log.warning("weather fetch failed for '{}': {}", target, exc)
        return None


__all__ = ["current_weather"]
