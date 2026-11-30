"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

SUPPORTED_LANGUAGES = ("en-IN", "hi-IN", "bn-IN")
DEFAULT_LANGUAGE = "en-IN"
DEFAULT_CHAT_MODEL = "sarvam-105b-conversations"

TTS_SPEAKERS: dict[str, str] = {
    "en-IN": "simran_en_customer",
    "hi-IN": "simran_hi_conversation",
    "bn-IN": "roopa_bn_conversational",
}


def normalize_language_code(value: str | None) -> str:
    """Return a supported language code, defaulting to en-IN."""
    if isinstance(value, str) and value in TTS_SPEAKERS:
        return value
    return DEFAULT_LANGUAGE


def _parse_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = float(raw)
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _parse_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw)
        return parsed if parsed >= 0 else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the HealthEcho backend."""

    sarvam_api_key: str | None = None
    sarvam_chat_model: str = DEFAULT_CHAT_MODEL
    sarvam_timeout_seconds: float = 45.0
    sarvam_max_retries: int = 2
    sarvam_retry_backoff_seconds: float = 0.4
    stt_model: str = "saaras:v4"
    tts_model: str = "bulbul:v4-flash"
    max_history_messages: int = 20
    max_audio_bytes: int = 10 * 1024 * 1024
    tts_cache_limit: int = 40
    tts_cache_ttl_seconds: int = 24 * 60 * 60
    cors_origins: tuple[str, ...] = field(
        default=("http://localhost:5173", "http://localhost:5174")
    )

    @classmethod
    def from_env(cls) -> Settings:
        """Load settings from process environment variables."""
        api_key = os.getenv("SARVAM_API_KEY") or None
        model = (
            os.getenv("SARVAM_CHAT_MODEL")
            or os.getenv("SARVAM_MODEL")
            or DEFAULT_CHAT_MODEL
        ).strip() or DEFAULT_CHAT_MODEL
        raw_origins = os.getenv("CORS_ORIGINS", "")
        origins = (
            tuple(o.strip() for o in raw_origins.split(",") if o.strip())
            if raw_origins.strip()
            else ("http://localhost:5173", "http://localhost:5174")
        )
        return cls(
            sarvam_api_key=api_key,
            sarvam_chat_model=model,
            sarvam_timeout_seconds=_parse_float("SARVAM_TIMEOUT_SECONDS", 45.0),
            sarvam_max_retries=_parse_int("SARVAM_MAX_RETRIES", 2),
            sarvam_retry_backoff_seconds=_parse_float(
                "SARVAM_RETRY_BACKOFF_SECONDS", 0.4
            ),
            cors_origins=origins,
        )


def get_settings() -> Settings:
    """Return current settings from the environment."""
    return Settings.from_env()
