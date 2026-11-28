import json
import unittest
from unittest.mock import Mock

from pydantic import ValidationError

from health_safety.extractor import (
    _find_ambiguous_confirmation_index,
    extract_symptoms,
)
from health_safety.rules import evaluate_safety
from health_safety.schemas import SymptomExtraction


class SymptomSchemaTests(unittest.TestCase):
    def test_normalizes_missing_severity_to_unknown(self):
        extraction = SymptomExtraction.model_validate({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "severity": None,
                "evidence": "chest pain",
            }],
            "clarification_needed": False,
        })

        self.assertEqual(extraction.findings[0].severity, "unknown")

    def test_rejects_unsupported_concepts_and_extra_fields(self):
        with self.assertRaises(ValidationError):
            SymptomExtraction.model_validate({
                "understood": True,
                "findings": [{
                    "concept": "headache",
                    "status": "present",
                    "evidence": "My head hurts",
                }],
                "clarification_needed": False,
            })

        with self.assertRaises(ValidationError):
            SymptomExtraction.model_validate({
                "understood": True,
                "findings": [],
                "extra": True,
                "clarification_needed": False,
            })


class SymptomExtractorTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()

    def set_response(self, content: str):
        choice = Mock()
        choice.message.content = content
        self.client.chat.completions.return_value.choices = [choice]

    def test_extracts_only_valid_findings_with_exact_evidence(self):
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "severity": "moderate",
                "sudden_onset": True,
                "evidence": "I have chest pain",
            }],
            "clarification_needed": False,
        }))

        extraction = extract_symptoms(
            self.client,
            "I have chest pain today.",
        )

        self.assertEqual(extraction.findings[0].concept, "chest_pain")
        self.assertEqual(
            self.client.chat.completions.call_args.kwargs["temperature"],
            0,
        )

    def test_conversation_context_preserves_roles_and_original_indices(self):
        messages = [
            {"role": "user", "content": "I have chest pain."},
            {"role": "assistant", "content": "Are you having chest pain?"},
            {"role": "user", "content": "I cannot breathe."},
        ]
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "breathing_difficulty",
                "status": "present",
                "severity": "unknown",
                "sudden_onset": None,
                "source_message_index": 2,
                "temporal_status": "current",
                "evidence": "I cannot breathe",
            }],
            "clarification_needed": False,
        }))

        extraction = extract_symptoms(self.client, messages)

        self.assertEqual(
            extraction.findings[0].source_message_index,
            2,
        )
        sent_messages = json.loads(
            self.client.chat.completions.call_args.kwargs["messages"][1]["content"]
        )
        self.assertEqual(
            sent_messages,
            [
                {
                    "role": "user",
                    "source_message_index": 0,
                    "content": "I have chest pain.",
                },
                {
                    "role": "assistant",
                    "source_message_index": 1,
                    "content": "Are you having chest pain?",
                },
                {
                    "role": "user",
                    "source_message_index": 2,
                    "content": "I cannot breathe.",
                },
            ],
        )

    def test_short_confirmation_uses_assistant_question_as_context(self):
        messages = [
            {"role": "assistant", "content": "Are you experiencing chest pain?"},
            {"role": "user", "content": "Yes."},
        ]
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "severity": "unknown",
                "sudden_onset": None,
                "source_message_index": 1,
                "temporal_status": "uncertain",
                "evidence": "Yes.",
            }],
            "clarification_needed": False,
        }))

        extraction = extract_symptoms(self.client, messages)

        self.assertEqual(extraction.findings[0].concept, "chest_pain")
        self.assertEqual(extraction.findings[0].status, "present")
        self.assertEqual(extraction.findings[0].evidence, "Yes.")

    def test_ambiguous_multi_symptom_confirmation_is_marked_uncertain(self):
        messages = [
            {
                "role": "assistant",
                "content": (
                    "Are you experiencing chest pain or difficulty breathing?"
                ),
            },
            {"role": "user", "content": "Yes."},
        ]
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "severity": "unknown",
                "sudden_onset": None,
                "source_message_index": 1,
                "temporal_status": "uncertain",
                "evidence": "Yes.",
            }],
            "clarification_needed": False,
        }))

        extraction = extract_symptoms(self.client, messages)

        self.assertTrue(extraction.clarification_needed)
        self.assertEqual(extraction.findings[0].status, "uncertain")

    def test_uses_latest_ambiguous_confirmation_index(self):
        messages = [
            {
                "role": "assistant",
                "source_message_index": 0,
                "content": "Do you have chest pain or trouble breathing?",
            },
            {
                "role": "user",
                "source_message_index": 1,
                "content": "Yes.",
            },
            {
                "role": "assistant",
                "source_message_index": 2,
                "content": "Do you have chest pain or shortness of breath?",
            },
            {
                "role": "user",
                "source_message_index": 3,
                "content": "No.",
            },
        ]

        self.assertEqual(
            _find_ambiguous_confirmation_index(messages),
            3,
        )

    def test_rejects_conversation_evidence_from_assistant_message(self):
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "source_message_index": 1,
                "evidence": "chest pain",
            }],
            "clarification_needed": False,
        }))

        with self.assertRaisesRegex(ValueError, "must reference a user message"):
            extract_symptoms(self.client, [
                {"role": "user", "content": "I feel dizzy."},
                {"role": "assistant", "content": "Do you have chest pain?"},
            ])

    def test_rejects_invalid_json(self):
        self.set_response("not json")

        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            extract_symptoms(self.client, "I have chest pain.")

    def test_rejects_evidence_not_in_user_text(self):
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "chest_pain",
                "status": "present",
                "evidence": "I have severe chest pain",
            }],
            "clarification_needed": False,
        }))

        with self.assertRaisesRegex(ValueError, "evidence must exactly match"):
            extract_symptoms(self.client, "I have chest pain.")

    def test_rejects_unsupported_concepts(self):
        self.set_response(json.dumps({
            "understood": True,
            "findings": [{
                "concept": "headache",
                "status": "present",
                "evidence": "My head hurts",
            }],
            "clarification_needed": False,
        }))

        with self.assertRaisesRegex(ValueError, "invalid findings"):
            extract_symptoms(self.client, "My head hurts.")


class SafetyRulesTests(unittest.TestCase):
    def test_present_emergency_symptom_returns_red(self):
        extraction = SymptomExtraction.model_validate({
            "understood": True,
            "findings": [{
                "concept": "breathing_difficulty",
                "status": "present",
                "evidence": "I cannot breathe",
            }],
            "clarification_needed": False,
        })

        self.assertEqual(evaluate_safety(extraction), {
            "emergency_detected": True,
            "level": "RED",
            "detected_signs": ["breathing_difficulty"],
        })

    def test_absent_or_uncertain_symptom_stays_unscreened(self):
        extraction = SymptomExtraction.model_validate({
            "understood": True,
            "findings": [
                {
                    "concept": "chest_pain",
                    "status": "absent",
                    "evidence": "no chest pain",
                },
                {
                    "concept": "possible_stroke",
                    "status": "uncertain",
                    "evidence": "maybe weak",
                },
            ],
            "clarification_needed": False,
        })

        result = evaluate_safety(extraction)
        self.assertFalse(result["emergency_detected"])
        self.assertEqual(result["level"], "UNSCREENED")
        self.assertEqual(result["detected_signs"], [])


if __name__ == "__main__":
    unittest.main()
