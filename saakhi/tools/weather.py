"""OpenWeatherMap client — tiny, sync, caches nothing (called rarely)."""
from __future__ import annotations

from config.settings import settings
from utils.logger import log


def current_weather(city: str | None = None) -> str | None:
    if not settings.openweather_api_key:
        return None
    target = city or settings.default_city
    try:
        import requests

        resp = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": target,
                "appid": settings.openweather_api_key,
                "units": "metric",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        desc = data["weather"][0]["description"]
        temp = data["main"]["temp"]
        feels = data["main"]["feels_like"]
        return f"{target}: {desc}, {temp}°C (feels like {feels}°C)"
    except Exception as exc:  # noqa: BLE001
        log.warning("weather fetch failed: {}", exc)
        return None


__all__ = ["current_weather"]
