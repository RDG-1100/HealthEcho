"""Integration tests for realistic multi-turn scenarios (A-G), failure fallback, and /api/chat."""

import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

import main
from conversation.memory import get_conversation


class ScriptedSarvamClient:
    """Deterministic fake Sarvam client returning scripted JSON turns."""

    def __init__(self, handler):
        self.handler = handler
        self.calls = []
        self.chat = SimpleNamespace(completions=self)

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        payload = json.loads(kwargs["messages"][1]["content"])
        result = self.handler(payload, len(self.calls) - 1)
        if isinstance(result, Exception):
            raise result
        content = json.dumps(result, ensure_ascii=False)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


def _turn(
    action,
    message,
    *,
    intent="health_concern",
    facts=None,
    understood=True,
    wants_advice=False,
    unresolved=None,
):
    return {
        "understood": understood,
        "intent": intent,
        "facts": facts or [],
        "action": action,
        "message": message,
        "unresolved_items": unresolved or [],
        "wants_advice": wants_advice,
        "reason": "test scripted decision",
    }


def _send(api_client, conversation_id, messages, language_code="en-IN"):
    resp = api_client.post(
        "/api/chat",
        json={
            "conversation_id": conversation_id,
            "language_code": language_code,
            "messages": messages,
        },
    )
    assert resp.status_code == 200
    return resp.json()


def test_scenario_a_ordinary_headache_dynamic_flow(monkeypatch):
    def script(payload, turn_idx):
        idx = payload["latest_user_message_index"]
        if turn_idx == 0:
            return _turn(
                "ask_question",
                "How severe is your headache right now, and did it start suddenly or gradually?",
                facts=[
                    {
                        "category": "symptom",
                        "concept": "headache",
                        "symptom": "headache",
                        "value": "headache",
                        "presence_status": "present",
                        "evidence": "headache",
                        "source_message_index": idx,
                    },
                    {
                        "category": "onset",
                        "symptom": "headache",
                        "slot": "onset_time",
                        "value": "since yesterday",
                        "evidence": "since yesterday",
                        "source_message_index": idx,
                    },
                ],
            )
        return _turn(
            "give_guidance",
            "Since it is a mild headache since yesterday without warning signs, rest, stay hydrated, and consult a doctor if it persists or worsens.",
            wants_advice=True,
            facts=[
                {
                    "category": "severity",
                    "symptom": "headache",
                    "value": "mild",
                    "evidence": "mild",
                    "source_message_index": idx,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    conv_id = "scenario-a"

    msgs = [{"role": "user", "content": "I've had a headache since yesterday."}]
    r1 = _send(api_client, conv_id, msgs)
    assert r1["action"] == "ASK_QUESTION"
    assert r1["safety"]["emergency_detected"] is False
    assert "112" not in r1["reply"]

    msgs.append({"role": "assistant", "content": r1["reply"]})
    msgs.append({"role": "user", "content": "It's mild."})
    r2 = _send(api_client, conv_id, msgs)
    assert r2["action"] == "GIVE_GUIDANCE"
    assert r2["safety"]["level"] == "GREEN"
    assert r2["safety"]["emergency_detected"] is False
    assert "112" not in r2["reply"]
    assert "reason" not in r2


def test_scenario_b_emergency_headache_triggers_deterministic_override(monkeypatch):
    def script(payload, turn_idx):
        idx = payload["latest_user_message_index"]
        if turn_idx == 0:
            return _turn(
                "ask_question",
                "Did the headache start suddenly or gradually?",
                facts=[
                    {
                        "category": "symptom",
                        "concept": "headache",
                        "symptom": "headache",
                        "value": "headache",
                        "presence_status": "present",
                        "severity": "severe",
                        "evidence": "very severe headache",
                        "source_message_index": idx,
                    }
                ],
            )
        if turn_idx == 1:
            return _turn(
                "ask_question",
                "How quickly did the pain reach its worst intensity?",
                facts=[
                    {
                        "category": "onset_pattern",
                        "symptom": "headache",
                        "value": "sudden",
                        "sudden_onset": True,
                        "evidence": "suddenly",
                        "source_message_index": idx,
                    }
                ],
            )
        # Even if Sarvam tries to give non-emergency guidance, Python MUST override!
        return _turn(
            "give_guidance",
            "Take rest and drink water.",
            facts=[
                {
                    "category": "peak_speed",
                    "symptom": "headache",
                    "value": "within_seconds_or_minutes",
                    "peak_intensity_within_minutes": True,
                    "evidence": "maximum intensity within seconds",
                    "source_message_index": idx,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    conv_id = "scenario-b"

    msgs = [{"role": "user", "content": "I have a very severe headache."}]
    r1 = _send(api_client, conv_id, msgs)
    assert r1["action"] == "ASK_QUESTION"
    assert r1["safety"]["level"] == "AMBER"

    msgs.extend([
        {"role": "assistant", "content": r1["reply"]},
        {"role": "user", "content": "It started suddenly."},
    ])
    r2 = _send(api_client, conv_id, msgs)
    assert r2["action"] == "ASK_QUESTION"
    assert r2["safety"]["level"] == "AMBER"

    msgs.extend([
        {"role": "assistant", "content": r2["reply"]},
        {"role": "user", "content": "It reached maximum intensity within seconds."},
    ])
    r3 = _send(api_client, conv_id, msgs)
    assert r3["action"] == "EMERGENCY"
    assert r3["safety"]["level"] == "RED"
    assert r3["safety"]["emergency_detected"] is True
    assert "sudden_severe_headache" in r3["safety"]["detected_signs"]
    assert "112" in r3["reply"]
    assert "Do not drive yourself" in r3["reply"]
    assert r3["safety"]["explanation"]


def test_scenario_c_correction_updates_canonical_state(monkeypatch):
    def script(payload, turn_idx):
        idx = payload["latest_user_message_index"]
        if turn_idx == 0:
            return _turn(
                "ask_question",
                "How intense is the pain?",
                facts=[
                    {
                        "category": "symptom",
                        "symptom": "headache",
                        "value": "headache",
                        "presence_status": "present",
                        "evidence": "pain",
                        "source_message_index": idx,
                    },
                    {
                        "category": "onset",
                        "symptom": "headache",
                        "slot": "onset_time",
                        "value": "yesterday",
                        "evidence": "yesterday",
                        "source_message_index": idx,
                    },
                ],
            )
        return _turn(
            "ask_question",
            "Got it, it started this morning. Are you having any other symptoms?",
            intent="correction",
            facts=[
                {
                    "category": "onset",
                    "symptom": "headache",
                    "slot": "onset_time",
                    "value": "this morning",
                    "evidence": "this morning",
                    "source_message_index": idx,
                    "is_correction": True,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    conv_id = "scenario-c"

    msgs = [{"role": "user", "content": "The pain started yesterday."}]
    r1 = _send(api_client, conv_id, msgs)
    msgs.extend([
        {"role": "assistant", "content": r1["reply"]},
        {"role": "user", "content": "Sorry, I meant this morning."},
    ])
    r2 = _send(api_client, conv_id, msgs)

    active_onsets = [
        f for f in r2["conversation_state"]["facts"] if f["slot"] == "onset_time"
    ]
    assert len(active_onsets) == 1
    assert active_onsets[0]["value"] == "this morning"
    stored_onsets = [
        f for f in get_conversation(conv_id).facts if f.slot == "onset_time"
    ]
    assert [(f.value, f.state) for f in stored_onsets] == [
        ("yesterday", "superseded"),
        ("this morning", "active"),
    ]


def test_scenario_d_historical_symptom_does_not_trigger_emergency_across_turns(monkeypatch):
    def script(payload, turn_idx):
        idx = payload["latest_user_message_index"]
        if turn_idx == 0:
            return _turn(
                "ask_question",
                "I understand that chest pain happened two months ago and resolved. What brings you in today?",
                facts=[
                    {
                        "category": "symptom",
                        "concept": "chest_pain",
                        "symptom": "chest_pain",
                        "value": "chest_pain",
                        "presence_status": "present",
                        "temporal_status": "resolved",
                        "evidence": "chest pain two months ago",
                        "source_message_index": idx,
                    }
                ],
            )
        return _turn(
            "ask_question",
            "How severe is the mild cough?",
            facts=[
                {
                    "category": "symptom",
                    "symptom": "cough",
                    "value": "cough",
                    "presence_status": "present",
                    "temporal_status": "current",
                    "evidence": "cough",
                    "source_message_index": idx,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    conv_id = "scenario-d"

    msgs = [{
        "role": "user",
        "content": "I had chest pain two months ago, but it has completely resolved.",
    }]
    r1 = _send(api_client, conv_id, msgs)
    assert r1["action"] == "ASK_QUESTION"
    assert r1["safety"]["emergency_detected"] is False

    msgs.extend([
        {"role": "assistant", "content": r1["reply"]},
        {"role": "user", "content": "Now I just have a mild cough."},
    ])
    r2 = _send(api_client, conv_id, msgs)
    assert r2["action"] == "ASK_QUESTION"
    assert r2["safety"]["emergency_detected"] is False


@pytest.mark.parametrize(
    "text, lang, expected_reply",
    [
        ("मुझे कल से सिरदर्द है।", "hi-IN", "यह सिरदर्द कितना तेज़ है?"),
        ("আমার কাল থেকে মাথাব্যথা হচ্ছে।", "bn-IN", "মাথাব্যথাটা কতটা তীব্র?"),
        ("mujhe kal se sar dard hai", "hi-IN", "यह सिरदर्द कितना तेज़ है?"),
        ("amar kal theke matha betha hochhe", "bn-IN", "মাথাব্যথাটা কতটা তীব্র?"),
        ("Mujhe kal se headache hai aur thoda fever bhi.", "hi-IN", "बुखार कितना है?"),
    ],
)
def test_scenario_e_multilingual_messages_handled_by_agent(monkeypatch, text, lang, expected_reply):
    def script(payload, _):
        assert payload["preferred_language"] == lang
        idx = payload["latest_user_message_index"]
        return _turn(
            "ask_question",
            expected_reply,
            facts=[
                {
                    "category": "symptom",
                    "symptom": "headache",
                    "value": "headache",
                    "presence_status": "present",
                    "evidence": text[:10],
                    "source_message_index": idx,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    r = _send(api_client, f"lang-{lang}", [{"role": "user", "content": text}], language_code=lang)
    assert r["action"] == "ASK_QUESTION"
    assert r["reply"] == expected_reply
    assert r["safety"]["emergency_detected"] is False


def test_scenario_f_and_g_negative_and_ambiguous_answers(monkeypatch):
    def script(payload, turn_idx):
        idx = payload["latest_user_message_index"]
        if turn_idx == 0:
            return _turn(
                "ask_question",
                "Are you having any trouble breathing or fever?",
                facts=[
                    {
                        "category": "symptom",
                        "symptom": "headache",
                        "value": "headache",
                        "presence_status": "present",
                        "evidence": "headache",
                        "source_message_index": idx,
                    }
                ],
            )
        if turn_idx == 1:
            return _turn(
                "ask_question",
                "Thanks. Are you feeling dizzy?",
                intent="clarification",
                facts=[
                    {
                        "category": "symptom",
                        "concept": "breathing_difficulty",
                        "symptom": "breathing_difficulty",
                        "value": "breathing_difficulty",
                        "presence_status": "absent",
                        "evidence": "No, I don't have that",
                        "source_message_index": idx,
                    }
                ],
            )
        return _turn(
            "clarify",
            "When you say maybe, do you feel lightheaded when standing up?",
            intent="clarification",
            unresolved=["dizziness:presence"],
            facts=[
                {
                    "category": "symptom",
                    "symptom": "dizziness",
                    "value": "dizziness",
                    "presence_status": "uncertain",
                    "answer_status": "unknown",
                    "evidence": "Maybe, I'm not sure",
                    "source_message_index": idx,
                }
            ],
        )

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(script))
    api_client = TestClient(main.app)
    conv_id = "scenario-fg"

    msgs = [{"role": "user", "content": "I have a headache."}]
    r1 = _send(api_client, conv_id, msgs)

    msgs.extend([
        {"role": "assistant", "content": r1["reply"]},
        {"role": "user", "content": "No, I don't have that."},
    ])
    r2 = _send(api_client, conv_id, msgs)
    assert r2["action"] == "ASK_QUESTION"
    assert any(
        f["symptom"] == "breathing_difficulty" and f["presence_status"] == "absent"
        for f in r2["conversation_state"]["facts"]
    )

    msgs.extend([
        {"role": "assistant", "content": r2["reply"]},
        {"role": "user", "content": "Maybe, I'm not sure."},
    ])
    r3 = _send(api_client, conv_id, msgs)
    assert r3["action"] == "CLARIFY"
    assert "dizziness:presence" in r3["conversation_state"]["unresolved_items"]


def test_sarvam_timeout_and_failure_return_unscreened_safe_fallback(monkeypatch):
    def fail_timeout(_payload, _turn):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(main, "client", ScriptedSarvamClient(fail_timeout))
    api_client = TestClient(main.app)

    r1 = _send(api_client, "fail-1", [{"role": "user", "content": "I feel unwell."}])
    assert r1["action"] == "FALLBACK"
    assert r1["safety"]["level"] == "UNSCREENED"
    assert "could not complete" in r1["reply"].lower()
    assert "healthcare professional" in r1["reply"].lower()

    # If latest message explicitly states life-threatening emergency during outage,
    # latest-message safety net still escalates to RED:
    r2 = _send(api_client, "fail-2", [{"role": "user", "content": "I can't breathe."}])
    assert r2["action"] == "EMERGENCY"
    assert r2["safety"]["level"] == "RED"
    assert "breathing_difficulty" in r2["safety"]["detected_signs"]
