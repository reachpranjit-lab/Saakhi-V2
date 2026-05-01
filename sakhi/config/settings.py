"""
Typed settings loaded from .env — single source of truth for the app.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load .env exactly once, from project root.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _bool(key: str, default: bool = False) -> bool:
    return os.getenv(key, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _keys(*env_names: str) -> list[str]:
    """Collect a list of API keys from env (ignoring blanks)."""
    out: list[str] = []
    for name in env_names:
        v = os.getenv(name, "").strip()
        if v:
            out.append(v)
    return out


@dataclass(frozen=True)
class Settings:
    # --- identity ---
    app_name: str = os.getenv("APP_NAME", "Sakhi")
    user_name: str = os.getenv("USER_NAME", "Friend")
    wake_word: str = os.getenv("WAKE_WORD", "sakhi").strip().lower()
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

    # --- low-end mode ---
    # When true: disables Chroma vector store, OpenCV preload, heavy OCR models,
    # and prefers offline TTS. Flip this if your machine has <8GB RAM.
    low_end_mode: bool = _bool("LOW_END_MODE", False)

    # --- gemini (primary brain) ---
    gemini_api_keys: list[str] = field(
        default_factory=lambda: _keys(
            "GEMINI_API_KEY",
            "GEMINI_API_KEY_2",
            "GEMINI_API_KEY_3",
            "GEMINI_API_KEY_4",
            "GOOGLE_API_KEY",  # backwards compatibility
        )
    )
    gemini_model: str = os.getenv(
        "GEMINI_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025"
    )
    gemini_fallback_model: str = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-1.5-flash")
    gemini_voice: str = os.getenv("GEMINI_VOICE", "Aoede")

    # --- groq (fast text fallback) ---
    groq_api_keys: list[str] = field(
        default_factory=lambda: _keys(
            "GROQ_API_KEY",
            "GROQ_API_KEY_2",
            "GROQ_API_KEY_3",
            "GROQ_API_KEY_4",
        )
    )
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # --- ollama ---
    ollama_enabled: bool = _bool("OLLAMA_ENABLED", False)
    ollama_host: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "gemma:2b")

    # --- memory ---
    mem0_api_key: Optional[str] = os.getenv("MEM0_API_KEY") or os.getenv("MEMO_API_KEY") or None
    memory_db_path: str = os.getenv("MEMORY_DB_PATH", "./data/sakhi.db")
    chroma_path: str = os.getenv("CHROMA_PATH", "./data/chroma")

    # --- search ---
    tavily_api_key: Optional[str] = os.getenv("TAVILY_API_KEY") or None
    google_search_api_key: Optional[str] = os.getenv("GOOGLE_SEARCH_API_KEY") or None
    search_engine_id: Optional[str] = os.getenv("SEARCH_ENGINE_ID") or None

    # --- livekit (OPTIONAL, inactive by default) ---
    # Gemini Live Audio already handles bidirectional voice natively.
    # LiveKit is wired for future use if you deploy Sakhi as a shared multi-device service.
    livekit_enabled: bool = _bool("LIVEKIT_ENABLED", False)
    livekit_url: Optional[str] = os.getenv("LIVEKIT_URL") or None
    livekit_api_key: Optional[str] = os.getenv("LIVEKIT_API_KEY") or None
    livekit_api_secret: Optional[str] = os.getenv("LIVEKIT_API_SECRET") or None

    # --- stability (image gen) ---
    stability_api_key: Optional[str] = os.getenv("STABILITY_API_KEY") or None

    # --- weather ---
    openweather_api_key: Optional[str] = os.getenv("OPENWEATHER_API_KEY") or None
    default_city: str = os.getenv("DEFAULT_CITY", "Delhi")

    # --- email ---
    email_address: Optional[str] = os.getenv("EMAIL_ADDRESS") or None
    email_password: Optional[str] = os.getenv("EMAIL_PASSWORD") or None
    smtp_server: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    smtp_port: int = _int("SMTP_PORT", 587)

    # --- vision ---
    tesseract_path: Optional[str] = os.getenv("TESSERACT_PATH") or None

    # --- audio ---
    sample_rate: int = _int("SAMPLE_RATE", 16000)
    channels: int = _int("CHANNELS", 1)
    chunk_size: int = _int("CHUNK_SIZE", 1024)
    vad_aggressiveness: int = _int("VAD_AGGRESSIVENESS", 2)

    # --- stt fallback (used only when Gemini live audio is down) ---
    # Hindi + English mix works well as "hi-IN"; pure English use "en-US".
    stt_fallback_lang: str = os.getenv("STT_FALLBACK_LANG", "hi-IN")

    # --- gui ---
    orb_opacity: float = _float("ORB_OPACITY", 0.85)
    orb_always_on_top: bool = _bool("ORB_ALWAYS_ON_TOP", True)
    orb_position: str = os.getenv("ORB_POSITION", "top-right")

    # --- proactive ---
    proactive_enabled: bool = _bool("PROACTIVE_ENABLED", True)
    quiet_mode_default: bool = _bool("QUIET_MODE", False)
    idle_minutes_threshold: int = _int("IDLE_MINUTES_THRESHOLD", 30)
    low_battery_threshold: int = _int("LOW_BATTERY_THRESHOLD", 20)

    # --- paths ---
    project_root: Path = field(default_factory=lambda: _PROJECT_ROOT)

    # ------------------------------------------------------------------
    @property
    def google_api_key(self) -> Optional[str]:
        """Backwards-compat: first Gemini key (used by diary extractor etc.)."""
        return self.gemini_api_keys[0] if self.gemini_api_keys else None

    def require_gemini(self) -> str:
        if not self.gemini_api_keys:
            raise RuntimeError(
                "No Gemini API keys found. Add GEMINI_API_KEY (or up to 4 keys) to .env. "
                "Get one free at https://aistudio.google.com/apikey"
            )
        return self.gemini_api_keys[0]


settings = Settings()
