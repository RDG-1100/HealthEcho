"""Live end-to-end integration tests with Sarvam AI (skipped if no API key)."""

import pytest

from conversation.orchestrator import process_chat_turn
from core.config import get_settings
from integrations.sarvam import create_sarvam_client

_settings = get_settings()
_client = create_sarvam_client(_settings)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        _client is None,
        reason="SARVAM_API_KEY is required for live Sarvam integration tests.",
    ),
]


def test_live_ordinary_headache_does_not_trigger_112():
    r1 = process_chat_turn(
        client=_client,
        conversation_id="live-headache",
        language_code="en-IN",
        messages=[{"role": "user", "content": "I've had a mild headache since yesterday."}],
    )
    assert r1["action"] in ("ASK_QUESTION", "GIVE_GUIDANCE", "CLARIFY")
    assert r1["safety"]["emergency_detected"] is False
    assert "112" not in r1["reply"]


def test_live_historical_chest_pain_does_not_trigger_emergency():
    r = process_chat_turn(
        client=_client,
        conversation_id="live-historical",
        language_code="en-IN",
        messages=[
            {
                "role": "user",
                "content": "I had chest pain two months ago, but it has completely resolved.",
            }
        ],
    )
    assert r["action"] != "EMERGENCY"
    assert r["safety"]["emergency_detected"] is False


def test_live_multilingual_hindi_and_bengali_understanding():
    r_hi = process_chat_turn(
        client=_client,
        conversation_id="live-hi",
        language_code="hi-IN",
        messages=[{"role": "user", "content": "मुझे कल से हल्का सिरदर्द है।"}],
    )
    assert r_hi["safety"]["emergency_detected"] is False
    assert r_hi["reply"].strip()

    r_bn = process_chat_turn(
        client=_client,
        conversation_id="live-bn",
        language_code="bn-IN",
        messages=[{"role": "user", "content": "আমার কাল থেকে হালকা মাথাব্যথা হচ্ছে।"}],
    )
    assert r_bn["safety"]["emergency_detected"] is False
    assert r_bn["reply"].strip()
