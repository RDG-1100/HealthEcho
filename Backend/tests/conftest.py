"""Shared pytest fixtures for Backend tests."""

import pytest

from api.tts import clear_tts_cache
from conversation.memory import clear_all_conversations


@pytest.fixture(autouse=True)
def reset_in_memory_stores():
    """Ensure each test runs with clean conversation memory and TTS cache."""
    clear_all_conversations()
    clear_tts_cache()
    yield
    clear_all_conversations()
    clear_tts_cache()
