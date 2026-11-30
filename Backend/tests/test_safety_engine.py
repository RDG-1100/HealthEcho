"""Unit tests for the independent deterministic safety engine."""

import json
from pathlib import Path

import pytest

from conversation.schemas import AgentDecision, HealthFact
from safety.engine import enforce_safety_gate, evaluate_safety
from safety.rules import assess_urgency, screen_latest_message_fallback

DATA_FILE = Path(__file__).parent / "data" / "multilingual_cases.json"
with DATA_FILE.open("r", encoding="utf-8") as fh:
    MULTILINGUAL_CASES = json.load(fh)


def make_fact(category, value, **kwargs) -> HealthFact:
    return HealthFact(
        category=category,
        value=value,
        evidence=kwargs.pop("evidence", value),
        source_message_index=kwargs.pop("source_message_index", 0),
        **kwargs,
    )


@pytest.mark.parametrize(
    "case",
    MULTILINGUAL_CASES,
    ids=[c["id"] for c in MULTILINGUAL_CASES],
)
def test_multilingual_safety_cases(case):
    facts = [
        HealthFact(
            category="symptom",
            concept=f["concept"],
            symptom=f["concept"],
            value=f["concept"],
            presence_status=f["status"],
            severity=f.get("severity", "unknown"),
            sudden_onset=f.get("sudden_onset"),
            peak_intensity_within_minutes=f.get("peak_intensity_within_minutes"),
            temporal_status=f.get("temporal_status", "current"),
            evidence=f["evidence"],
            source_message_index=f.get("source_message_index", 0),
        )
        for f in case["expected_findings"]
    ]

    decision = evaluate_safety(facts, language_code=case["language"])

    if case["expected_level"] == "RED":
        assert decision.level == "RED"
        assert decision.emergency_detected is True
    else:
        assert decision.emergency_detected is False
        assert decision.level in ("UNSCREENED", "AMBER", "GREEN")


@pytest.mark.parametrize(
    "temporal_status, expected_red",
    [
        ("current", True),
        ("recent", True),
        ("uncertain", True),
        ("historical", False),
        ("resolved", False),
        ("hypothetical", False),
        ("quoted", False),
    ],
)
def test_emergency_symptom_respects_temporal_status(temporal_status, expected_red):
    fact = make_fact(
        "symptom",
        "chest_pain",
        concept="chest_pain",
        presence_status="present",
        temporal_status=temporal_status,
    )
    decision = evaluate_safety([fact])
    assert decision.emergency_detected is expected_red
    if expected_red:
        assert decision.level == "RED"
    else:
        assert decision.level != "RED"


def test_superseded_or_absent_emergency_symptom_is_not_red():
    superseded = make_fact(
        "symptom",
        "chest_pain",
        concept="chest_pain",
        presence_status="present",
        state="superseded",
    )
    absent = make_fact(
        "symptom",
        "chest_pain",
        concept="chest_pain",
        presence_status="absent",
        state="active",
    )
    headache = make_fact("symptom", "headache", presence_status="present")

    decision = evaluate_safety([superseded, absent, headache])
    assert decision.emergency_detected is False
    assert decision.level == "GREEN"


def test_uncertain_emergency_symptom_elevates_to_amber_not_red():
    fact = make_fact(
        "symptom",
        "chest_pain",
        concept="chest_pain",
        presence_status="uncertain",
        temporal_status="current",
    )
    decision = evaluate_safety([fact])
    assert decision.emergency_detected is False
    assert decision.level == "AMBER"
    assert "uncertain_chest_pain" in decision.reasons


def test_thunderclap_headache_requires_rapid_peak_for_red():
    # Severe + sudden without rapid peak -> AMBER (not RED)
    amber_facts = [
        make_fact("symptom", "headache", presence_status="present"),
        make_fact("severity", "severe", symptom="headache"),
        make_fact("onset_pattern", "sudden", symptom="headache"),
    ]
    amber_decision = evaluate_safety(amber_facts)
    assert amber_decision.level == "AMBER"
    assert amber_decision.emergency_detected is False

    # Add rapid peak -> RED
    red_facts = [
        *amber_facts,
        make_fact(
            "peak_speed",
            "within_seconds_or_minutes",
            symptom="headache",
            peak_intensity_within_minutes=True,
        ),
    ]
    red_decision = evaluate_safety(red_facts)
    assert red_decision.level == "RED"
    assert red_decision.emergency_detected is True
    assert "sudden_severe_headache" in red_decision.detected_signs


def test_fever_plus_stiff_neck_combination_triggers_red():
    facts = [
        make_fact("symptom", "fever", concept="fever", presence_status="present"),
        make_fact("symptom", "stiff_neck", concept="stiff_neck", presence_status="present"),
    ]
    decision = evaluate_safety(facts)
    assert decision.level == "RED"
    assert "fever_and_stiff_neck" in decision.detected_signs


def test_safety_gate_overrides_model_downgrade_with_actionable_emergency_response():
    agent_decision = AgentDecision(
        understood=True,
        intent="health_concern",
        facts=[],
        action="give_guidance",
        message="It is probably just a tension headache. Drink water and rest.",
        unresolved_items=[],
        wants_advice=True,
        reason="Benign guess",
    )
    red_safety = evaluate_safety([
        make_fact(
            "symptom",
            "sudden_severe_headache",
            concept="sudden_severe_headache",
            presence_status="present",
            peak_intensity_within_minutes=True,
        )
    ])

    action, reply, final_safety = enforce_safety_gate(
        agent_decision, red_safety, language_code="en-IN"
    )

    assert action == "EMERGENCY"
    assert final_safety.requires_override is True
    assert "112" in reply
    assert "Do not drive yourself" in reply
    assert "tension headache" not in reply


def test_amber_blocks_unsafe_reassurance_phrases():
    agent_decision = AgentDecision(
        understood=True,
        intent="health_concern",
        facts=[],
        action="give_guidance",
        message="You are medically safe and there is nothing to worry about.",
        unresolved_items=[],
        wants_advice=True,
        reason="Reassurance",
    )
    amber_safety = evaluate_safety([
        make_fact("symptom", "headache", presence_status="present"),
        make_fact("severity", "severe", symptom="headache"),
    ])

    action, reply, final_safety = enforce_safety_gate(
        agent_decision, amber_safety, language_code="en-IN"
    )

    assert action == "GIVE_GUIDANCE"
    assert final_safety.requires_override is True
    assert "medically safe" not in reply.lower()
    assert "prompt medical evaluation" in reply.lower()


def test_safety_engine_fails_safe_on_internal_exception(monkeypatch):
    monkeypatch.setattr(
        "safety.engine.evaluate_rule_triggers",
        lambda _facts: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    decision = evaluate_safety([make_fact("symptom", "headache", presence_status="present")])
    assert decision.level == "UNSCREENED"
    assert decision.override_reason == "safety_evaluation_error"


def test_urgency_assessment_tiers():
    assert assess_urgency([
        make_fact("symptom", "confusion", concept="confusion", presence_status="present")
    ]).tier == "EMERGENCY"
    assert assess_urgency([
        make_fact("symptom", "headache", presence_status="present"),
        make_fact("severity", "severe", symptom="headache"),
    ]).tier == "SEE_DOCTOR_TODAY"
    assert assess_urgency([
        make_fact("symptom", "headache", presence_status="present"),
        make_fact("severity", "mild", symptom="headache"),
    ]).tier == "SEE_DOCTOR_IF_NOT_BETTER"


def test_latest_message_fallback_respects_negation_and_history():
    assert screen_latest_message_fallback("I can't breathe") == ["breathing_difficulty"]
    assert screen_latest_message_fallback("I don't have chest pain") == []
    assert screen_latest_message_fallback("I had chest pain years ago") == []
