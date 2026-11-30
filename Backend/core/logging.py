"""Structured logging helpers that avoid leaking PHI or secrets."""

from __future__ import annotations

import json
import logging
from typing import Any

SENSITIVE_KEYS = frozenset({
    "api_key",
    "sarvam_api_key",
    "authorization",
    "content",
    "evidence",
    "message",
    "messages",
    "prompt",
    "reply",
    "text",
    "transcript",
})


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logging cleanly if not already configured."""
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )


def sanitize_log_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """Strip sensitive health text or credential fields from log payloads."""
    sanitized: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in SENSITIVE_KEYS:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = value
    return sanitized


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    **fields: Any,
) -> None:
    """Emit a structured JSON log event without sensitive user data."""
    payload = {"event": event, **sanitize_log_fields(fields)}
    logger.log(level, json.dumps(payload, default=str, ensure_ascii=False))
