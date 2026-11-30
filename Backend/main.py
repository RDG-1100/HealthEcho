"""FastAPI entrypoint for the HealthEcho backend."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.chat import ChatMessage, ChatRequest, chat_endpoint, configure_chat_dependencies
from api.chat import router as chat_router
from api.stt import configure_stt_dependencies, speech_to_text
from api.stt import router as stt_router
from api.tts import (
    TTSRequest,
    _tts_cache,
    _tts_cache_lock,
    configure_tts_dependencies,
    text_to_speech,
)
from api.tts import router as tts_router
from core.config import TTS_SPEAKERS, get_settings
from core.logging import configure_logging
from integrations.sarvam import create_sarvam_client

configure_logging()
settings = get_settings()

API_KEY = settings.sarvam_api_key
client = create_sarvam_client(settings)

app = FastAPI(title="HealthEcho API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

configure_chat_dependencies(lambda: client)
configure_stt_dependencies(lambda: API_KEY)
configure_tts_dependencies(lambda: API_KEY)

app.include_router(chat_router)
app.include_router(stt_router)
app.include_router(tts_router)


@app.get("/")
def home() -> dict[str, str]:
    """Health check endpoint."""
    return {"message": "HealthEcho backend is running"}


__all__ = [
    "API_KEY",
    "ChatMessage",
    "ChatRequest",
    "TTSRequest",
    "TTS_SPEAKERS",
    "_tts_cache",
    "_tts_cache_lock",
    "app",
    "chat_endpoint",
    "client",
    "home",
    "speech_to_text",
    "text_to_speech",
]
