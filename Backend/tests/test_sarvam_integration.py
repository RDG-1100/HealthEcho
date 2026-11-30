"""Tests for Sarvam AI SDK integration, retries, timeouts, and config."""

from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from sarvamai.errors import BadRequestError, ServiceUnavailableError, TooManyRequestsError

from core.config import Settings, get_settings
from core.exceptions import (
    SarvamProviderError,
    SarvamResponseError,
    SarvamTimeoutError,
)
from integrations.sarvam import chat_completion, create_sarvam_client


def _make_response(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def test_settings_reads_model_from_environment(monkeypatch):
    monkeypatch.setenv("SARVAM_CHAT_MODEL", "sarvam-105b")
    monkeypatch.setenv("SARVAM_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("SARVAM_MAX_RETRIES", "1")

    settings = get_settings()

    assert settings.sarvam_chat_model == "sarvam-105b"
    assert settings.sarvam_timeout_seconds == 30.0
    assert settings.sarvam_max_retries == 1


def test_create_sarvam_client_returns_none_without_key():
    assert create_sarvam_client(Settings(sarvam_api_key=None)) is None


def test_chat_completion_retries_transient_errors_and_succeeds():
    completions = Mock(
        side_effect=[
            ServiceUnavailableError(body={"error": "busy"}),
            TooManyRequestsError(body={"error": "rate limit"}),
            _make_response('{"ok": true}'),
        ]
    )
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))

    result = chat_completion(
        client,
        [{"role": "user", "content": "hi"}],
        max_retries=2,
        retry_backoff_seconds=0.0,
    )

    assert result == '{"ok": true}'
    assert completions.call_count == 3


def test_chat_completion_does_not_retry_non_transient_client_errors():
    completions = Mock(
        side_effect=BadRequestError(body={"error": "bad request"})
    )
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))

    with pytest.raises(SarvamProviderError) as exc_info:
        chat_completion(
            client,
            [{"role": "user", "content": "hi"}],
            max_retries=2,
            retry_backoff_seconds=0.0,
        )

    assert exc_info.value.is_transient is False
    assert completions.call_count == 1


def test_chat_completion_raises_timeout_error_after_bounded_retries():
    completions = Mock(side_effect=httpx.ReadTimeout("timed out"))
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))

    with pytest.raises(SarvamTimeoutError):
        chat_completion(
            client,
            [{"role": "user", "content": "hi"}],
            max_retries=2,
            retry_backoff_seconds=0.0,
        )

    assert completions.call_count == 3


def test_chat_completion_rejects_empty_or_malformed_sdk_response():
    bad_client = SimpleNamespace(
        chat=SimpleNamespace(completions=Mock(return_value=SimpleNamespace(choices=[])))
    )
    with pytest.raises(SarvamResponseError):
        chat_completion(bad_client, [{"role": "user", "content": "hi"}])

    empty_client = SimpleNamespace(
        chat=SimpleNamespace(completions=Mock(return_value=_make_response("   ")))
    )
    with pytest.raises(SarvamResponseError):
        chat_completion(empty_client, [{"role": "user", "content": "hi"}])
