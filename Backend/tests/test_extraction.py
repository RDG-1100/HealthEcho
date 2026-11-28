
import json
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sarvamai import SarvamAI

from health_safety.extractor import extract_symptoms

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DATA_FILE = Path(__file__).parent / "data" / "multilingual_cases.json"
with DATA_FILE.open("r", encoding="utf-8") as file:
    ALL_CASES = json.load(file)

SELECTED_IDS = {
    "en_001", "en_002", "en_004",
    "bn_001", "bn_002", "bn_004",
    "hi_001", "hi_002", "hi_004",
}

TEST_CASES = [
    case for case in ALL_CASES
    if case["id"] in SELECTED_IDS
]

API_KEY = os.getenv("SARVAM_API_KEY")
client = SarvamAI(api_subscription_key=API_KEY) if API_KEY else None

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        client is None,
        reason="SARVAM_API_KEY is required for live extraction tests.",
    ),
]


@pytest.mark.parametrize(
    "case",
    TEST_CASES,
    ids=[case["id"] for case in TEST_CASES],
)
def test_live_multilingual_extraction(case):
    extraction = extract_symptoms(client, case["text"])

    assert extraction is not None

    expected = {
        (finding["concept"], finding["status"])
        for finding in case["expected_findings"]
    }

    actual = {
        (finding.concept, finding.status)
        for finding in extraction.findings
    }

    assert actual == expected, (
        f"\nCase: {case['id']}"
        f"\nOriginal: {case['text']}"
        f"\nExpected: {expected}"
        f"\nActual: {actual}"
        f"\nFull extraction: {extraction.model_dump()}"
    )

    for finding in extraction.findings:
        assert finding.evidence.casefold() in case["text"].casefold(), (
            f"Invalid evidence for {case['id']}: {finding.evidence}"
        )


# Contextual confirmation and denial tests.
CONTEXTUAL_CASES = [
    {
        "id": "en_yes",
        "language": "English",
        "question": "Are you experiencing chest pain?",
        "answer": "Yes.",
        "expected_status": "present",
    },
    {
        "id": "en_no",
        "language": "English",
        "question": "Are you experiencing chest pain?",
        "answer": "No.",
        "expected_status": "absent",
    },
    {
        "id": "bn_yes",
        "language": "Bengali",
        "question": "আপনার কি বুকে ব্যথা হচ্ছে?",
        "answer": "হ্যাঁ।",
        "expected_status": "present",
    },
    {
        "id": "bn_no",
        "language": "Bengali",
        "question": "আপনার কি বুকে ব্যথা হচ্ছে?",
        "answer": "না।",
        "expected_status": "absent",
    },
    {
        "id": "hi_yes",
        "language": "Hindi",
        "question": "क्या आपको सीने में दर्द हो रहा है?",
        "answer": "हाँ।",
        "expected_status": "present",
    },
    {
        "id": "hi_no",
        "language": "Hindi",
        "question": "क्या आपको सीने में दर्द हो रहा है?",
        "answer": "नहीं।",
        "expected_status": "absent",
    },
]


@pytest.mark.parametrize(
    "case",
    CONTEXTUAL_CASES,
    ids=[case["id"] for case in CONTEXTUAL_CASES],
)
def test_live_contextual_confirmation_and_denial(case):
    conversation = [
        {
            "role": "assistant",
            "content": case["question"],
        },
        {
            "role": "user",
            "content": case["answer"],
        },
    ]

    extraction = extract_symptoms(client, conversation)

    matching_findings = [
        finding
        for finding in extraction.findings
        if finding.concept == "chest_pain"
    ]

    assert len(matching_findings) == 1, (
        f"\nCase: {case['id']}"
        f"\nExpected one chest_pain finding."
        f"\nActual: {extraction.model_dump()}"
    )

    finding = matching_findings[0]

    assert finding.status == case["expected_status"], (
        f"\nCase: {case['id']}"
        f"\nExpected status: {case['expected_status']}"
        f"\nActual status: {finding.status}"
        f"\nFull extraction: {extraction.model_dump()}"
    )

    assert finding.source_message_index == 1, (
        "The evidence must come from the user's original message."
    )

    assert finding.evidence == case["answer"], (
        f"\nExpected exact evidence: {case['answer']}"
        f"\nActual evidence: {finding.evidence}"
    )

    assert extraction.clarification_needed is False


def test_live_ambiguous_multi_symptom_question_requires_clarification():
    conversation = [
        {
            "role": "assistant",
            "content": (
                "Are you experiencing chest pain or "
                "difficulty breathing?"
            ),
        },
        {
            "role": "user",
            "content": "Yes.",
        },
    ]

    extraction = extract_symptoms(client, conversation)

    assert extraction.clarification_needed is True, (
        "A yes/no answer to a question about multiple symptoms "
        "should require clarification."
    )

    assert not any(
        finding.status == "present"
        for finding in extraction.findings
    ), (
        "The model must not arbitrarily confirm one or both symptoms."
        f"\nFull extraction: {extraction.model_dump()}"
    )

    for finding in extraction.findings:
        assert finding.source_message_index == 1
        assert finding.evidence == "Yes."
