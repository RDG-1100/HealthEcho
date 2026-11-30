"""Unit tests for the Sarvam conversational agent and context builder."""

import json
from types import SimpleNamespace

import pytest

from conversation.agent import run_conversation_agent
from conversation.schemas import AgentDecision, ConversationState, HealthFact
from core.exceptions import ConversationAgentError


class FakeClient:
    def __init__(self, contents):
        self.contents = contents if isinstance(contents, list) else [contents]
        self.calls = []
        self.chat = SimpleNamespace(completions=self)

    def __call__(self, **kwargs):
        idx = min(len(self.calls), len(self.contents) - 1)
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.contents[idx]))]
        )


def agent_json(**updates) -> str:
    payload = {
        "understood": True,
        "intent": "health_concern",
        "facts": [],
        "action": "ask_question",
        "message": "How severe is the headache right now?",
        "unresolved_items": [],
        "wants_advice": False,
        "reason": "Assess severity to guide next question.",
    }
    payload.update(updates)
    return json.dumps(payload, ensure_ascii=False)


def test_agent_sends_full_context_and_validates_decision():
    client = FakeClient(
        agent_json(
            intent="clarification",
            facts=[
                {
                    "category": "duration",
                    "symptom": "headache",
                    "slot": "duration",
                    "value": "since this morning",
                    "answer_status": "reported",
                    "temporal_status": "current",
                    "evidence": "Since this morning",
                    "source_message_index": 2,
                    "is_correction": False,
                }
            ],
        )
    )
    state = ConversationState(
        conversation_id="c-1",
        facts=[
            HealthFact(
                category="symptom",
                symptom="headache",
                value="headache",
                presence_status="present",
                evidence="headache",
                source_message_index=0,
            )
        ],
    )
    messages = [
        {"role": "user", "content": "I have a headache."},
        {"role": "assistant", "content": "How long have you had it?"},
        {"role": "user", "content": "Since this morning."},
    ]

    decision = run_conversation_agent(
        client,
        messages,
        state=state,
        safety_context={"level": "UNSCREENED"},
        language_code="en-IN",
    )

    assert isinstance(decision, AgentDecision)
    assert decision.action == "ask_question"
    assert decision.facts[0].slot == "duration"
    assert len(client.calls) == 1
    assert client.calls[0]["response_format"] == {"type": "json_object"}
    sent_payload = json.loads(client.calls[0]["messages"][1]["content"])
    assert sent_payload["preferred_language"] == "en-IN"
    assert sent_payload["latest_user_message_index"] == 2
    assert len(sent_payload["known_facts"]) == 1
    assert sent_payload["safety_context"]["level"] == "UNSCREENED"


def test_agent_strips_markdown_json_fences():
    client = FakeClient(f"```json\n{agent_json()}\n```")
    decision = run_conversation_agent(
        client,
        [{"role": "user", "content": "I have a headache."}],
    )
    assert decision.action == "ask_question"


def test_agent_retries_once_on_invalid_json_then_succeeds():
    client = FakeClient(["not valid json", agent_json()])
    decision = run_conversation_agent(
        client,
        [{"role": "user", "content": "I have a headache."}],
        max_parse_attempts=2,
    )
    assert decision.action == "ask_question"
    assert len(client.calls) == 2


def test_agent_rejects_application_owned_fact_fields():
    client = FakeClient(
        agent_json(
            facts=[
                {
                    "category": "symptom",
                    "value": "headache",
                    "evidence": "headache",
                    "source_message_index": 0,
                    "fact_id": "injected",
                    "state": "superseded",
                }
            ]
        )
    )
    with pytest.raises(ConversationAgentError, match="did not match its schema"):
        run_conversation_agent(
            client,
            [{"role": "user", "content": "I have a headache."}],
            max_parse_attempts=1,
        )


@pytest.mark.parametrize(
    "bad_fact",
    [
        {
            "category": "symptom",
            "value": "headache",
            "evidence": "headache",
            "source_message_index": 1,
        },
        {
            "category": "symptom",
            "value": "headache",
            "evidence": "invented words",
            "source_message_index": 2,
        },
    ],
)
def test_agent_rejects_invalid_evidence_or_message_index(bad_fact):
    client = FakeClient(agent_json(facts=[bad_fact]))
    messages = [
        {"role": "user", "content": "I feel dizzy."},
        {"role": "assistant", "content": "Tell me more."},
        {"role": "user", "content": "I have a headache."},
    ]
    with pytest.raises(ConversationAgentError, match="Proposed fact"):
        run_conversation_agent(client, messages, max_parse_attempts=1)


def test_agent_rejects_malformed_json_and_unknown_action():
    with pytest.raises(ConversationAgentError, match="invalid JSON"):
        run_conversation_agent(
            FakeClient("invalid"),
            [{"role": "user", "content": "Hello"}],
            max_parse_attempts=1,
        )

    with pytest.raises(ConversationAgentError, match="did not match its schema"):
        run_conversation_agent(
            FakeClient(agent_json(action="prescribe")),
            [{"role": "user", "content": "Hello"}],
            max_parse_attempts=1,
        )


def test_agent_requires_user_message():
    with pytest.raises(ValueError, match="At least one user message"):
        run_conversation_agent(
            FakeClient(agent_json()),
            [{"role": "assistant", "content": "Hello"}],
        )
