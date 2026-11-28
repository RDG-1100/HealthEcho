from health_safety.conversation_planner import (
    MAX_FOLLOW_UP_QUESTIONS,
    QUESTIONS,
    READY_MESSAGES,
    plan_conversation,
)
from health_safety.conversation_schemas import HealthContextExtraction


def make_extraction(categories=(), understood=True, clarification=False):
    facts = []
    for category in categories:
        facts.append({
            "category": category,
            "value": f"reported {category}",
            "evidence": f"reported {category}",
            "source_message_index": 0,
        })
    return HealthContextExtraction(
        understood=understood,
        facts=facts,
        clarification_needed=clarification,
    )


def test_asks_for_symptom_first():
    result = plan_conversation(make_extraction(), [])

    assert result["action"] == "ASK"
    assert result["reply"] == QUESTIONS["en-IN"]["symptom"]
    assert result["conversation_state"]["asked_categories"] == ["symptom"]


def test_asks_for_duration_after_symptom():
    result = plan_conversation(make_extraction(["symptom"]), [])

    assert result["reply"] == QUESTIONS["en-IN"]["duration"]
    assert result["conversation_state"]["missing_categories"] == [
        "duration",
        "severity",
        "onset",
    ]


def test_asks_for_severity_after_symptom_and_duration():
    result = plan_conversation(
        make_extraction(["symptom", "duration"]),
        [],
    )

    assert result["reply"] == QUESTIONS["en-IN"]["severity"]


def test_asks_for_onset_after_first_three_categories():
    result = plan_conversation(
        make_extraction(["symptom", "duration", "severity"]),
        [],
    )

    assert result["reply"] == QUESTIONS["en-IN"]["onset"]


def test_returns_ready_when_core_categories_are_answered():
    result = plan_conversation(
        make_extraction(["symptom", "duration", "severity", "onset"]),
        [],
    )

    assert result["action"] == "READY"
    assert result["reply"] == READY_MESSAGES["en-IN"]
    assert result["conversation_state"]["missing_categories"] == []


def test_requests_clarification_when_extraction_is_ambiguous():
    result = plan_conversation(
        make_extraction(["symptom"], clarification=True),
        [],
    )

    assert result["action"] == "CLARIFY"
    assert result["conversation_state"]["stage"] == "clarification"


def test_requests_clarification_when_extraction_was_not_understood():
    result = plan_conversation(
        make_extraction(understood=False, clarification=True),
        [],
    )

    assert result["action"] == "CLARIFY"


def test_uses_hindi_question_for_selected_language():
    result = plan_conversation(make_extraction(), [], "hi-IN")

    assert result["reply"] == QUESTIONS["hi-IN"]["symptom"]


def test_uses_bengali_question_for_selected_language():
    result = plan_conversation(make_extraction(), [], "bn-IN")

    assert result["reply"] == QUESTIONS["bn-IN"]["symptom"]


def test_falls_back_to_english_for_unknown_language():
    result = plan_conversation(make_extraction(), [], "unknown")

    assert result["reply"] == QUESTIONS["en-IN"]["symptom"]


def test_tracks_prior_questions_and_asks_next_missing_category():
    conversation = [
        {"role": "assistant", "content": QUESTIONS["en-IN"]["symptom"]},
        {"role": "user", "content": "I have a headache."},
    ]

    result = plan_conversation(
        make_extraction(["symptom"]),
        conversation,
    )

    assert result["reply"] == QUESTIONS["en-IN"]["duration"]
    assert result["conversation_state"]["asked_categories"] == [
        "symptom",
        "duration",
    ]
    assert result["conversation_state"]["follow_up_count"] == 2


def test_stops_after_maximum_follow_up_questions():
    conversation = [
        {
            "role": "assistant",
            "content": QUESTIONS["en-IN"]["symptom"],
        }
        for _ in range(MAX_FOLLOW_UP_QUESTIONS)
    ]

    result = plan_conversation(make_extraction(), conversation)

    assert result["action"] == "READY"
    assert result["conversation_state"]["follow_up_count"] == 4
