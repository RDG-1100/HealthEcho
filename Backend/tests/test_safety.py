import json
from pathlib import Path

import pytest

from health_safety.rules import evaluate_safety
from health_safety.schemas import SymptomExtraction

DATA_FILE = Path(__file__).parent / "data" / "multilingual_cases.json"

with DATA_FILE.open("r", encoding="utf-8") as file:
    TEST_CASES = json.load(file)


@pytest.mark.parametrize(
    "case",
    TEST_CASES,
    ids=[case["id"] for case in TEST_CASES],
)
def test_multilingual_safety_rules(case):
    extraction = SymptomExtraction(
        understood=True,
        findings=case["expected_findings"],
        clarification_needed=False,
    )

    result = evaluate_safety(extraction)

    assert result["level"] == case["expected_level"]


@pytest.mark.parametrize(
    "temporal_status, expected_level",
    [
        ("current", "RED"),
        ("recent", "RED"),
        ("uncertain", "RED"),
        ("historical", "UNSCREENED"),
    ],
)
def test_present_emergency_symptom_respects_temporal_status(
    temporal_status,
    expected_level,
):
    extraction = SymptomExtraction(
        understood=True,
        findings=[
            {
                "concept": "chest_pain",
                "status": "present",
                "severity": "moderate",
                "temporal_status": temporal_status,
                "evidence": "My chest hurts",
            }
        ],
        clarification_needed=False,
    )

    result = evaluate_safety(extraction)

    assert result["level"] == expected_level


@pytest.mark.parametrize("status", ["absent", "uncertain"])
def test_non_present_emergency_symptoms_stay_unscreened(status):
    extraction = SymptomExtraction(
        understood=True,
        findings=[
            {
                "concept": "chest_pain",
                "status": status,
                "severity": "moderate",
                "temporal_status": "current",
                "evidence": "My chest hurts",
            }
        ],
        clarification_needed=False,
    )

    result = evaluate_safety(extraction)

    assert result["level"] == "UNSCREENED"
    assert result["detected_signs"] == []


def test_later_denial_does_not_silently_clear_current_emergency_finding():
    extraction = SymptomExtraction(
        understood=True,
        findings=[
            {
                "concept": "chest_pain",
                "status": "present",
                "temporal_status": "current",
                "evidence": "My chest hurts",
                "source_message_index": 0,
            },
            {
                "concept": "chest_pain",
                "status": "absent",
                "temporal_status": "current",
                "evidence": "I do not have chest pain",
                "source_message_index": 2,
            },
        ],
        clarification_needed=True,
    )

    result = evaluate_safety(extraction)

    assert result["level"] == "RED"
    assert result["emergency_detected"] is True
    assert "chest_pain" in result["detected_signs"]
