"""Unit tests for canonical fact resolution, corrections, negations, and memory."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import pytest

import conversation.memory as memory
from conversation.fact_resolver import (
    active_facts,
    conflicted_facts,
    merge_facts,
    resolve_fact_updates,
)
from conversation.memory import (
    clear_conversation,
    get_conversation,
    update_conversation,
)
from conversation.schemas import HealthFact, HealthFactProposal
from core.exceptions import ConversationCapacityError


def prop(category, value, *, symptom=None, source_message_index=0, **kwargs):
    return HealthFactProposal(
        category=category,
        value=value,
        symptom=symptom,
        evidence=value if "evidence" not in kwargs else kwargs.pop("evidence"),
        source_message_index=source_message_index,
        **kwargs,
    )


def test_correction_supersedes_previous_value_and_binds_single_symptom():
    initial = [
        prop("symptom", "headache", evidence="headache"),
        prop("onset", "yesterday", symptom="headache", evidence="yesterday"),
    ]
    state_facts = merge_facts([], initial)

    # Later user says: "Sorry, I meant this morning" (omitted symptom on proposal)
    correction = [
        prop(
            "onset",
            "this morning",
            symptom=None,
            evidence="this morning",
            source_message_index=2,
            is_correction=True,
        )
    ]
    updates, merged = resolve_fact_updates(
        state_facts,
        correction,
        intent="correction",
    )

    assert updates[0].operation == "update"
    onset_facts = [f for f in merged if f.slot == "onset_time"]
    assert [(f.value, f.state, f.symptom) for f in onset_facts] == [
        ("yesterday", "superseded", "headache"),
        ("this morning", "active", "headache"),
    ]


def test_negation_correction_supersedes_earlier_present_symptom():
    initial = [
        prop(
            "symptom",
            "chest_pain",
            concept="chest_pain",
            presence_status="present",
            evidence="chest pain",
        )
    ]
    facts = merge_facts([], initial)

    negation = [
        prop(
            "symptom",
            "chest_pain",
            concept="chest_pain",
            presence_status="absent",
            evidence="don't have chest pain",
            source_message_index=2,
            is_correction=True,
        )
    ]
    merged = merge_facts(facts, negation, intent="correction")

    assert [(f.presence_status, f.state) for f in merged] == [
        ("present", "superseded"),
        ("absent", "active"),
    ]


def test_historical_symptom_stays_isolated_from_current_symptoms():
    initial = [
        prop(
            "symptom",
            "chest_pain",
            concept="chest_pain",
            presence_status="present",
            temporal_status="resolved",
            evidence="chest pain two months ago",
        )
    ]
    later = [
        prop(
            "symptom",
            "headache",
            concept="headache",
            presence_status="present",
            temporal_status="current",
            evidence="headache now",
            source_message_index=2,
        )
    ]
    merged = merge_facts(initial, later)

    assert len(active_facts(merged)) == 2
    assert merged[0].temporal_status == "resolved"
    assert merged[1].temporal_status == "current"


def test_uncertain_finding_does_not_overwrite_reported_fact_and_stays_uncertain():
    initial = [
        prop(
            "symptom",
            "fever",
            concept="fever",
            presence_status="uncertain",
            evidence="might have a fever",
        )
    ]
    merged = merge_facts([], initial)
    assert merged[0].presence_status == "uncertain"
    assert merged[0].state == "active"

    # A reported severity is not overwritten by a later unknown answer
    reported = [prop("severity", "moderate", symptom="headache", evidence="moderate")]
    f1 = merge_facts([], reported)
    f2 = merge_facts(
        f1,
        [prop("severity", "unknown", symptom="headache", answer_status="unknown", evidence="not sure", source_message_index=2)],
    )
    assert [(f.value, f.state) for f in f2] == [("moderate", "active")]


def test_contradiction_creates_conflict_until_clarified():
    f1 = merge_facts([], [prop("severity", "mild", symptom="headache", evidence="mild")])
    f2 = merge_facts(
        f1,
        [prop("severity", "severe", symptom="headache", evidence="severe", source_message_index=2)],
    )

    assert [(f.value, f.state) for f in conflicted_facts(f2)] == [
        ("mild", "conflicted"),
        ("severe", "conflicted"),
    ]

    f3 = merge_facts(
        f2,
        [prop("severity", "moderate", symptom="headache", evidence="actually moderate", source_message_index=4)],
        intent="clarification",
        clarifying_turn=True,
    )
    assert conflicted_facts(f3) == []
    assert [(f.value, f.state) for f in active_facts(f3)] == [("moderate", "active")]


def test_duplicate_fact_is_deduplicated():
    f1 = merge_facts([], [prop("symptom", "dizzy", evidence="dizzy")])
    f2 = merge_facts(
        f1,
        [prop("symptom", "dizziness", evidence="feeling dizzy", source_message_index=2)],
    )
    assert len(f2) == 1
    assert f2[0].symptom == "dizziness"


def test_memory_concurrent_updates_and_capacity_protection(monkeypatch):
    conv_id = "concurrent-test"
    clear_conversation(conv_id)

    def bump(_):
        update_conversation(
            conv_id,
            lambda cur: cur.model_copy(update={"follow_up_count": cur.follow_up_count + 1}),
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(bump, range(40)))

    assert get_conversation(conv_id).follow_up_count == 40

    monkeypatch.setattr(memory, "_memory", OrderedDict())
    update_conversation("keep-me", lambda cur: cur.model_copy(update={"follow_up_count": 1}))
    monkeypatch.setattr(memory, "MAX_SESSIONS", 1)

    with pytest.raises(ConversationCapacityError):
        update_conversation("overflow", lambda cur: cur)

    assert get_conversation("keep-me").follow_up_count == 1
