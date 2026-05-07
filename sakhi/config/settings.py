"""
Typed settings loaded from .env — single source of truth for the app.
Only GEMINI_API_KEY is required. Everything else has sensible defaults.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _bool(key: str, default: bool = False) -> bool:
    return os.getenv(key, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


def _float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    # --- identity ---
    app_name: str = os.getenv("APP_NAME", "Sakhi")
    user_name: str = os.getenv("USER_NAME", "Friend")
    creator_name: str = os.getenv("CREATOR_NAME", "Hitesh")
    wake_word: str = os.getenv("WAKE_WORD", "sakhi").strip().lower()
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

    # --- low-end mode ---
    low_end_mode: bool = _bool("LOW_END_MODE", False)

    # --- brain provider ---
    llm_provider: str = os.getenv("LLM_PROVIDER", "gemini").strip().lower()

    # --- gemini (primary brain — REQUIRED) ---
    gemini_api_key: Optional[str] = os.getenv("GEMINI_API_KEY") or None
    gemini_model: str = os.getenv(
        "GEMINI_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025"
    )
    gemini_fallback_model: str = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash")
    gemini_voice: str = os.getenv("GEMINI_VOICE", "Aoede")

    # --- ollama (optional local brain) ---
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

    # --- memory (all local — no API key needed) ---
    memory_db_path: str = os.getenv("MEMORY_DB_PATH", "./data/sakhi.db")
    chroma_path: str = os.getenv("CHROMA_PATH", "./data/chroma")

    # --- weather (wttr.in — no API key needed) ---
    default_city: str = os.getenv("DEFAULT_CITY", "Delhi")

    # --- email (optional — user's own SMTP) ---
    email_address: Optional[str] = os.getenv("EMAIL_ADDRESS") or None
    email_password: Optional[str] = os.getenv("EMAIL_PASSWORD") or None
    smtp_server: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port: int = _int("SMTP_PORT", 587)

    # --- vision (optional — Tesseract OCR) ---
    tesseract_path: Optional[str] = os.getenv("TESSERACT_PATH") or None

    # --- audio ---
    sample_rate: int = _int("SAMPLE_RATE", 16000)
    channels: int = _int("CHANNELS", 1)
    chunk_size: int = _int("CHUNK_SIZE", 320)
    vad_aggressiveness: int = _int("VAD_AGGRESSIVENESS", 2)

    # --- stt/tts fallback ---
    stt_fallback_lang: str = os.getenv("STT_FALLBACK_LANG", "hi-IN")
    stt_provider: str = os.getenv("STT_PROVIDER", "speech_recognition").strip().lower()
    local_stt_model: str = os.getenv("LOCAL_STT_MODEL", "large-v3-turbo")
    tts_provider: str = os.getenv("TTS_PROVIDER", "pyttsx3").strip().lower()
    local_tts_model: str = os.getenv("LOCAL_TTS_MODEL", "kokoro-82m")

    # --- gui ---
    orb_opacity: float = _float("ORB_OPACITY", 0.85)
    orb_always_on_top: bool = _bool("ORB_ALWAYS_ON_TOP", True)
    orb_position: str = os.getenv("ORB_POSITION", "top-right")

    # --- proactive ---
    proactive_enabled: bool = _bool("PROACTIVE_ENABLED", True)
    quiet_mode_default: bool = _bool("QUIET_MODE", False)
    idle_minutes_threshold: int = _int("IDLE_MINUTES_THRESHOLD", 5)
    low_battery_threshold: int = _int("LOW_BATTERY_THRESHOLD", 20)

    # --- paths ---
    project_root: Path = field(default_factory=lambda: _PROJECT_ROOT)

    def require_gemini(self) -> str:
        if not self.gemini_api_key:
            raise RuntimeError(
                "Gemini API key nahi mila. .env mein GEMINI_API_KEY daalo. "
                "Free key yahan milegi: https://aistudio.google.com/apikey"
            )
        return self.gemini_api_key


settings = Settings()
