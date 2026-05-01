"""
Image generation via Stability AI — on-demand only, never at startup.

Lazy imports keep cold-start fast on low-end systems.
"""
from __future__ import annotations

from pathlib import Path

from config.settings import settings
from utils.logger import log


def generate_image(
    prompt: str,
    *,
    out_path: str | Path = "data/generated.png",
    aspect_ratio: str = "1:1",
) -> str | None:
    """Generate an image with Stability AI's Stable Image Core. Returns saved path."""
    if not settings.stability_api_key:
        log.info("Stability disabled (STABILITY_API_KEY missing).")
        return None

    try:
        import requests

        resp = requests.post(
            "https://api.stability.ai/v2beta/stable-image/generate/core",
            headers={
                "Authorization": f"Bearer {settings.stability_api_key}",
                "Accept": "image/*",
            },
            files={"none": ""},
            data={"prompt": prompt, "output_format": "png", "aspect_ratio": aspect_ratio},
            timeout=60,
        )
        if resp.status_code != 200:
            log.warning("Stability error {}: {}", resp.status_code, resp.text[:200])
            return None

        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(resp.content)
        log.info("Image saved: {}", out)
        return str(out)
    except Exception as exc:  # noqa: BLE001
        log.warning("Stability request failed: {}", exc)
        return None


__all__ = ["generate_image"]
