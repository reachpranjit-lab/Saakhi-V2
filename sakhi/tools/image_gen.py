"""
Image generation — currently not active.
Gemini-native image capabilities will be wired here in a future update.
"""
from __future__ import annotations

from utils.logger import log


def generate_image(
    prompt: str,
    *,
    out_path: str = "data/generated.png",
    aspect_ratio: str = "1:1",
) -> str | None:
    log.info("Image generation not yet configured. Prompt: {}", prompt[:80])
    return None


__all__ = ["generate_image"]
