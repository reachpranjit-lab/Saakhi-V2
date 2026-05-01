"""
Centralized loguru logger.

Writes colored output to stdout and rolling file logs under ./logs/.
"""
from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

from config.settings import settings

_LOG_DIR = Path(settings.project_root) / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)

logger.remove()

logger.add(
    sys.stdout,
    level=settings.log_level,
    colorize=True,
    format=(
        "<green>{time:HH:mm:ss}</green> "
        "| <level>{level:<7}</level> "
        "| <cyan>{name}</cyan>:<cyan>{line}</cyan> "
        "- <level>{message}</level>"
    ),
)

logger.add(
    _LOG_DIR / "saakhi_{time:YYYY-MM-DD}.log",
    level="DEBUG",
    rotation="10 MB",
    retention="14 days",
    compression="zip",
    enqueue=True,
    backtrace=True,
    diagnose=False,
)

log = logger
__all__ = ["log"]
