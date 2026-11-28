import json
from types import SimpleNamespace

import pytest

from health_safety.conversation_extractor import (
    HealthContextExtractionError,
    extract_health_context,
)


class FakeClient:
    def __init__(self, content):
        self.content = content
        self.chat = SimpleNamespace(completions=self)
        self.call_kwargs = None

    def __call__(self, **kwargs):
        self.call_kwargs = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.content)
                )
            ]
        )


def make_response(facts, clarification_needed=False):
    return json.dumps({
        "understood": True,
        "facts": facts,
        "clarification_needed": clarification_needed,
    })


def test_extracts_symptom_and_duration():
    client = FakeClient(make_response([
        {
            "category": "symptom",
            "value": "chest pain",
            "evidence": "My chest hurts",
            "source_message_index": 0,
        },
        {
            "category": "duration",
            "value": "about 20 minutes",
            "evidence": "About 20 minutes ago",
            "source_message_index": 0,
        },
    ]))

    extraction = extract_health_context(
        client,
        "My chest hurts. About 20 minutes ago.",
    )

    assert [fact.category for fact in extraction.facts] == [
        "symptom",
        "duration",
    ]
    assert extraction.facts[1].evidence == "About 20 minutes ago"


def test_preserves_roles_and_original_message_indices():
    client = FakeClient(make_response([
        {
            "category": "severity",
            "value": "severe",
            "evidence": "It is severe",
            "source_message_index": 2,
        },
    ]))
    messages = [
        {"role": "user", "content": "My chest hurts."},
        {"role": "assistant", "content": "How severe is the pain?"},
        {"role": "user", "content": "It is severe."},
    ]

    extraction = extract_health_context(client, messages)

    sent_messages = json.loads(
        client.call_kwargs["messages"][1]["content"]
    )
    assert [message["role"] for message in sent_messages] == [
        "user",
        "assistant",
        "user",
    ]
    assert [
        message["source_message_index"] for message in sent_messages
    ] == [0, 1, 2]
    assert extraction.facts[0].source_message_index == 2


def test_rejects_evidence_from_assistant_message():
    client = FakeClient(make_response([
        {
            "category": "symptom",
            "value": "chest pain",
            "evidence": "chest pain",
            "source_message_index": 1,
        },
    ]))

    with pytest.raises(ValueError, match="must reference a user message"):
        extract_health_context(client, [
            {"role": "user", "content": "I feel unwell."},
            {"role": "assistant", "content": "Do you have chest pain?"},
        ])


def test_rejects_evidence_not_exactly_in_user_message():
    client = FakeClient(make_response([
        {
            "category": "symptom",
            "value": "chest pain",
            "evidence": "I have severe chest pain",
            "source_message_index": 0,
        },
    ]))

    with pytest.raises(ValueError, match="evidence must exactly match"):
        extract_health_context(client, "I have chest pain.")


def test_rejects_invalid_json():
    client = FakeClient("not JSON")

    with pytest.raises(ValueError, match="invalid JSON"):
        extract_health_context(client, "My chest hurts.")


def test_rejects_invalid_schema_and_provider_errors():
    invalid_schema_client = FakeClient(make_response([
        {
            "category": "unsupported",
            "value": "chest pain",
            "evidence": "My chest hurts",
            "source_message_index": 0,
        },
    ]))

    with pytest.raises(ValueError, match="invalid facts"):
        extract_health_context(invalid_schema_client, "My chest hurts.")

    class FailedClient:
        chat = SimpleNamespace(completions=None)

    def fail_request(**kwargs):
        raise RuntimeError("provider unavailable")

    FailedClient.chat.completions = fail_request

    with pytest.raises(HealthContextExtractionError):
        extract_health_context(FailedClient(), "My chest hurts.")
