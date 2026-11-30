"""Speech-to-text endpoint router."""

from __future__ import annotations

import logging
from typing import Callable

import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile

from core.config import get_settings, normalize_language_code

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["stt"])

ALLOWED_AUDIO_TYPES = frozenset({
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/mp4",
    "audio/mpeg",
    "audio/ogg",
    "audio/aac",
})

_api_key_provider: Callable[[], str | None] = lambda: get_settings().sarvam_api_key


def configure_stt_dependencies(api_key_provider: Callable[[], str | None]) -> None:
    """Bind a callable returning the configured Sarvam API key."""
    global _api_key_provider
    _api_key_provider = api_key_provider


@router.post("/stt")
async def speech_to_text(audio: UploadFile = File(...)) -> dict[str, str]:
    """Transcribe uploaded audio using Sarvam Speech-to-Text."""
    api_key = _api_key_provider()
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="Sarvam API key is not configured.",
        )

    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported audio format.")

    settings = get_settings()
    max_audio_size = settings.max_audio_bytes
    audio_bytes = await audio.read(max_audio_size + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="No audio was recorded.")
    if len(audio_bytes) > max_audio_size:
        raise HTTPException(
            status_code=413,
            detail="Audio file exceeds the 10 MB limit.",
        )

    try:
        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": api_key},
                data={
                    "model": settings.stt_model,
                    "mode": "transcribe",
                    "language_code": "unknown",
                },
                files={
                    "file": (
                        audio.filename or "recording",
                        audio_bytes,
                        content_type,
                    )
                },
            )
    except httpx.RequestError as error:
        logger.exception("Sarvam STT request failed.")
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        ) from error

    if response.status_code != 200:
        logger.error("Sarvam STT returned HTTP status %s.", response.status_code)
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        )

    try:
        result = response.json()
        transcript = result["transcript"]
        if not isinstance(transcript, str):
            raise ValueError("The transcription response is invalid.")
    except (ValueError, KeyError, TypeError) as error:
        logger.exception("Sarvam STT returned an invalid response.")
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        ) from error

    return {
        "transcript": transcript,
        "language_code": normalize_language_code(result.get("language_code")),
    }
