"""Text-to-speech endpoint router with static fallback/emergency caching."""

from __future__ import annotations

import base64
import logging
import threading
import time
from collections import OrderedDict
from typing import Callable, Literal

import httpx
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from core.config import TTS_SPEAKERS, get_settings
from safety.messages import AMBER_EVALUATION_ADDENDUM, FALLBACK_MESSAGES

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["tts"])

_tts_cache: OrderedDict[tuple[str, str], tuple[float, bytes]] = OrderedDict()
_tts_cache_lock = threading.Lock()
_api_key_provider: Callable[[], str | None] = lambda: get_settings().sarvam_api_key


def configure_tts_dependencies(api_key_provider: Callable[[], str | None]) -> None:
    """Bind a callable returning the configured Sarvam API key."""
    global _api_key_provider
    _api_key_provider = api_key_provider


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language_code: Literal["en-IN", "hi-IN", "bn-IN"] = "en-IN"


def _static_tts_texts(language_code: str) -> set[str]:
    texts = set()
    if language_code in FALLBACK_MESSAGES:
        texts.add(FALLBACK_MESSAGES[language_code])
    if language_code in AMBER_EVALUATION_ADDENDUM:
        texts.add(AMBER_EVALUATION_ADDENDUM[language_code])
    return texts


def _cached_tts(text: str, language_code: str) -> bytes | None:
    if text not in _static_tts_texts(language_code):
        return None
    ttl = get_settings().tts_cache_ttl_seconds
    key = (language_code, text)
    with _tts_cache_lock:
        entry = _tts_cache.get(key)
        if entry is None:
            return None
        created_at, audio_bytes = entry
        if time.time() - created_at > ttl:
            del _tts_cache[key]
            return None
        _tts_cache.move_to_end(key)
        return audio_bytes


def _cache_tts(text: str, language_code: str, audio_bytes: bytes) -> None:
    if text not in _static_tts_texts(language_code):
        return
    limit = get_settings().tts_cache_limit
    key = (language_code, text)
    with _tts_cache_lock:
        _tts_cache[key] = (time.time(), audio_bytes)
        _tts_cache.move_to_end(key)
        while len(_tts_cache) > limit:
            _tts_cache.popitem(last=False)


def clear_tts_cache() -> None:
    """Clear cached TTS audio (intended for tests)."""
    with _tts_cache_lock:
        _tts_cache.clear()


@router.post("/tts")
def text_to_speech(data: TTSRequest) -> Response:
    """Synthesize assistant text into WAV audio via Sarvam Text-to-Speech."""
    api_key = _api_key_provider()
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="Sarvam API key is not configured.",
        )

    cached_audio = _cached_tts(data.text, data.language_code)
    if cached_audio is not None:
        return Response(content=cached_audio, media_type="audio/wav")

    settings = get_settings()
    try:
        response = httpx.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={
                "api-subscription-key": api_key,
                "Content-Type": "application/json",
            },
            json={
                "text": data.text,
                "model": settings.tts_model,
                "speaker": TTS_SPEAKERS[data.language_code],
                "language_code": data.language_code,
                "output_audio_codec": "wav",
            },
            timeout=60.0,
        )
    except httpx.RequestError as error:
        logger.exception("Sarvam TTS request failed.")
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        ) from error

    if response.status_code != 200:
        logger.error("Sarvam TTS returned HTTP status %s.", response.status_code)
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        )

    try:
        result = response.json()
        audios = result["audios"]
        if not isinstance(audios, list) or not audios:
            raise ValueError("No audio was returned.")
        audio_bytes = base64.b64decode(audios[0], validate=True)
        if not audio_bytes:
            raise ValueError("The returned audio is empty.")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        logger.exception("Sarvam TTS returned an invalid audio response.")
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        ) from error

    _cache_tts(data.text, data.language_code, audio_bytes)
    return Response(content=audio_bytes, media_type="audio/wav")
