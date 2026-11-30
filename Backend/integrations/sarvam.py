"""Sarvam AI client wrapper with bounded retries and structured output helpers."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError
from sarvamai.errors import (
    BadGatewayError,
    GatewayTimeoutError,
    InternalServerError,
    RequestTimeoutError,
    ServiceUnavailableError,
    TooManyRequestsError,
)

from core.config import Settings, get_settings
from core.exceptions import (
    SarvamProviderError,
    SarvamResponseError,
    SarvamTimeoutError,
)
from core.logging import log_event

logger = logging.getLogger(__name__)

TRANSIENT_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})
TRANSIENT_API_ERRORS = (
    BadGatewayError,
    GatewayTimeoutError,
    InternalServerError,
    RequestTimeoutError,
    ServiceUnavailableError,
    TooManyRequestsError,
)


def create_sarvam_client(settings: Settings | None = None) -> SarvamAI | None:
    """Create a configured SarvamAI SDK client, or None if API key is missing."""
    cfg = settings or get_settings()
    if not cfg.sarvam_api_key:
        return None
    return SarvamAI(
        api_subscription_key=cfg.sarvam_api_key,
        timeout=cfg.sarvam_timeout_seconds,
    )


def _is_timeout_error(error: BaseException) -> bool:
    return isinstance(
        error,
        (
            TimeoutError,
            httpx.TimeoutException,
            RequestTimeoutError,
            GatewayTimeoutError,
        ),
    )


def _is_transient_error(error: BaseException) -> bool:
    if _is_timeout_error(error):
        return True
    if isinstance(error, (ConnectionError, httpx.TransportError)):
        return True
    if isinstance(error, TRANSIENT_API_ERRORS):
        return True
    if isinstance(error, ApiError):
        return error.status_code in TRANSIENT_STATUS_CODES
    return False


def chat_completion(
    client: Any,
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float = 0.0,
    top_p: float = 1.0,
    max_tokens: int = 1200,
    response_format: dict[str, Any] | None = None,
    max_retries: int | None = None,
    retry_backoff_seconds: float | None = None,
) -> str:
    """Invoke Sarvam chat completions with bounded transient retries."""
    if client is None:
        raise SarvamProviderError("Sarvam client is not configured.")

    settings = get_settings()
    resolved_model = model or settings.sarvam_chat_model
    retries = settings.sarvam_max_retries if max_retries is None else max(0, max_retries)
    backoff = (
        settings.sarvam_retry_backoff_seconds
        if retry_backoff_seconds is None
        else max(0.0, retry_backoff_seconds)
    )

    kwargs: dict[str, Any] = {
        "model": resolved_model,
        "messages": messages,
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
    }
    if response_format is not None:
        kwargs["response_format"] = response_format

    last_error: BaseException | None = None
    response: Any = None

    for attempt in range(retries + 1):
        try:
            response = client.chat.completions(**kwargs)
            break
        except Exception as error:
            last_error = error
            is_transient = _is_transient_error(error)
            log_event(
                logger,
                logging.WARNING if is_transient else logging.ERROR,
                "sarvam_chat_error",
                attempt=attempt + 1,
                max_attempts=retries + 1,
                transient=is_transient,
                error_type=type(error).__name__,
                status_code=getattr(error, "status_code", None),
            )
            if not is_transient or attempt >= retries:
                if _is_timeout_error(error):
                    raise SarvamTimeoutError("Sarvam chat request timed out.") from error
                raise SarvamProviderError(
                    "Sarvam chat request failed.",
                    is_transient=is_transient,
                ) from error
            if backoff > 0:
                time.sleep(backoff * (attempt + 1))

    if response is None and last_error is not None:
        raise SarvamProviderError("Sarvam chat request failed.") from last_error

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as error:
        raise SarvamResponseError(
            "Sarvam returned an invalid response structure."
        ) from error

    if not isinstance(content, str) or not content.strip():
        raise SarvamResponseError("Sarvam returned empty response content.")
    return content
