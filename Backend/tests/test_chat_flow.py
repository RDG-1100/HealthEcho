from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import main
from health_safety.conversation_schemas import HealthContextExtraction


@pytest.fixture
def api_client(monkeypatch):
    monkeypatch.setattr(main, "client", object())
    return TestClient(main.app)


def no_emergency(*args, **kwargs):
    return SimpleNamespace(
        understood=True,
        clarification_needed=False,
        findings=[],
    )


def safe_result(*args, **kwargs):
    return {
        "emergency_detected": False,
        "level": "UNSCREENED",
        "detected_signs": [],
    }


def health_extraction(categories=(), clarification=False):
    facts = [
        {
            "category": category,
            "value": f"reported {category}",
            "evidence": f"reported {category}",
            "source_message_index": 0,
        }
        for category in categories
    ]
    return HealthContextExtraction(
        understood=True,
        facts=facts,
        clarification_needed=clarification,
    )


def test_chat_asks_first_question_and_returns_intake_state(
    api_client,
    monkeypatch,
):
    monkeypatch.setattr(main, "extract_symptoms", no_emergency)
    monkeypatch.setattr(main, "evaluate_safety", safe_result)
    monkeypatch.setattr(
        main,
        "extract_health_context",
        lambda *args, **kwargs: health_extraction(),
    )

    response = api_client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "Hello"}]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "ASK"
    assert body["reply"] == (
        "What symptom or health concern are you experiencing?"
    )
    assert body["conversation_state"]["stage"] == "intake"
    assert body["conversation_state"]["answered_categories"] == []
    assert body["conversation_state"]["missing_categories"] == [
        "symptom",
        "duration",
        "severity",
        "onset",
    ]


def test_chat_asks_next_question_based_on_extracted_facts(
    api_client,
    monkeypatch,
):
    monkeypatch.setattr(main, "extract_symptoms", no_emergency)
    monkeypatch.setattr(main, "evaluate_safety", safe_result)
    monkeypatch.setattr(
        main,
        "extract_health_context",
        lambda *args, **kwargs: health_extraction(["symptom"]),
    )

    response = api_client.post(
        "/api/chat",
        json={
            "messages": [
                {"role": "assistant", "content": (
                    "What symptom or health concern are you experiencing?"
                )},
                {"role": "user", "content": "I have a headache."},
            ]
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "ASK"
    assert body["reply"] == "How long have you been experiencing this?"
    assert body["conversation_state"]["answered_categories"] == ["symptom"]


def test_emergency_response_takes_priority_over_health_intake(
    api_client,
    monkeypatch,
):
    emergency = SimpleNamespace(
        understood=True,
        clarification_needed=False,
        findings=[],
    )
    monkeypatch.setattr(main, "extract_symptoms", lambda *args: emergency)
    monkeypatch.setattr(main, "evaluate_safety", lambda *args: {
        "emergency_detected": True,
        "level": "RED",
        "detected_signs": ["chest_pain"],
    })

    def should_not_extract_context(*args, **kwargs):
        raise AssertionError("Emergency must take priority over intake.")

    monkeypatch.setattr(
        main,
        "extract_health_context",
        should_not_extract_context,
    )

    response = api_client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "My chest hurts"}]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "EMERGENCY"
    assert body["safety"]["level"] == "RED"
    assert "112" in body["reply"]


def test_chat_returns_gateway_error_when_emergency_extraction_fails(
    api_client,
    monkeypatch,
):
    def fail_extraction(*args, **kwargs):
        raise ValueError("invalid extraction")

    monkeypatch.setattr(main, "extract_symptoms", fail_extraction)

    response = api_client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "I feel unwell"}]},
    )

    assert response.status_code == 502


def test_chat_returns_gateway_error_when_context_extraction_fails(
    api_client,
    monkeypatch,
):
    monkeypatch.setattr(main, "extract_symptoms", no_emergency)
    monkeypatch.setattr(main, "evaluate_safety", safe_result)

    def fail_extraction(*args, **kwargs):
        raise ValueError("invalid context")

    monkeypatch.setattr(main, "extract_health_context", fail_extraction)

    response = api_client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "I feel unwell"}]},
    )

    assert response.status_code == 502
