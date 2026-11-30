"""Canonical fact deduplication, correction, negation, and conflict resolution."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable

from conversation.schemas import (
    FactUpdate,
    HealthFact,
    HealthFactProposal,
    UserIntent,
)

ANSWER_RANK: dict[str, int] = {"unknown": 0, "inferred": 1, "reported": 2}
PRESENCE_RANK: dict[str | None, int] = {
    None: 1,
    "unknown": 0,
    "uncertain": 1,
    "present": 2,
    "absent": 2,
}

SINGLE_VALUE_SLOTS: frozenset[str] = frozenset({
    "symptom",
    "onset_time",
    "onset_pattern",
    "peak_speed",
    "duration",
    "severity",
    "progression",
    "pattern",
})

SYMPTOM_ALIASES: dict[str, str] = {
    "dizzy": "dizziness",
    "dizziness": "dizziness",
    "feeling dizzy": "dizziness",
    "vertigo": "dizziness",
    "चक्कर": "dizziness",
    "चक्कर आना": "dizziness",
    "মাথা ঘোরা": "dizziness",
    "headache": "headache",
    "head pain": "headache",
    "headaches": "headache",
    "सिरदर्द": "headache",
    "सिर दर्द": "headache",
    "মাথাব্যথা": "headache",
    "মাথা ব্যথা": "headache",
    "nausea": "nausea",
    "nauseous": "nausea",
    "उबकाई": "nausea",
    "मतली": "nausea",
    "বমি বমি ভাব": "nausea",
    "chest pain": "chest_pain",
    "chest pressure": "chest_pain",
    "chest tightness": "chest_pain",
    "सीने में दर्द": "chest_pain",
    "छाती में दर्द": "chest_pain",
    "বুকে ব্যথা": "chest_pain",
    "difficulty breathing": "breathing_difficulty",
    "shortness of breath": "breathing_difficulty",
    "trouble breathing": "breathing_difficulty",
    "breathing difficulty": "breathing_difficulty",
    "শ্বাসকষ্ট": "breathing_difficulty",
    "सांस लेने में दिक्कत": "breathing_difficulty",
    "fever": "fever",
    "feverish": "fever",
    "बुखार": "fever",
    "জ্বর": "fever",
    "stiff neck": "stiff_neck",
    "neck stiffness": "stiff_neck",
    "vomiting": "vomiting",
    "vision change": "vision_change",
    "blurry vision": "vision_change",
    "weakness or numbness": "weakness_or_numbness",
    "confusion": "confusion",
    "fainting": "loss_of_consciousness",
    "passed out": "loss_of_consciousness",
    "loss of consciousness": "loss_of_consciousness",
    "possible stroke": "possible_stroke",
    "sudden severe headache": "sudden_severe_headache",
}


def normalize_text(value: str) -> str:
    """Normalize text for case-insensitive Unicode comparison."""
    return " ".join(
        unicodedata.normalize("NFC", value).casefold().replace("-", " ").replace("_", " ").split()
    )


def canonicalize_symptom(value: str | None) -> str | None:
    """Map multilingual or variant symptom names to a canonical identifier."""
    if value is None:
        return None
    normalized = normalize_text(value)
    if not normalized:
        return None
    if normalized == "unknown":
        return "unknown"
    if normalized in SYMPTOM_ALIASES:
        return SYMPTOM_ALIASES[normalized]
    return normalized.replace(" ", "_")


def temporal_bucket(temporal_status: str) -> str:
    """Group temporal statuses into active, historical, or non-actual buckets."""
    if temporal_status in ("historical", "resolved"):
        return "historical"
    if temporal_status in ("hypothetical", "quoted"):
        return "non_actual"
    return "active"


SEVERITY_WORDS: frozenset[str] = frozenset({
    "mild", "moderate", "severe", "bad", "terrible", "awful",
    "intense", "strong", "slight", "minor", "extreme",
})


def _to_health_fact(raw: HealthFact | HealthFactProposal | dict) -> HealthFact:
    if isinstance(raw, HealthFact):
        fact = raw.model_copy(deep=True)
    elif isinstance(raw, HealthFactProposal):
        fact = HealthFact.model_validate(raw.model_dump())
    elif isinstance(raw, dict):
        fact = HealthFact.model_validate(raw)
    else:
        raise TypeError("Facts must be HealthFact, HealthFactProposal, or dict.")

    canonical_concept = canonicalize_symptom(fact.concept) if fact.concept else None
    canonical_symptom = canonicalize_symptom(fact.symptom) if fact.symptom else None

    if fact.category in ("symptom", "associated_symptom") and fact.value != "unknown":
        normalized_val = normalize_text(fact.value)
        # Guard: reject severity words used as symptom names.
        if normalized_val in SEVERITY_WORDS:
            raise ValueError(
                f"Symptom fact 'value' must be a symptom name, not a severity word "
                f"(got '{fact.value}'). Put severity in the 'severity' field."
            )
        canonical_val = canonicalize_symptom(fact.value) or fact.value
        fact.value = canonical_val
        canonical_symptom = canonical_symptom or canonical_val
        if canonical_concept is None and canonical_val in SYMPTOM_ALIASES.values():
            canonical_concept = canonical_val
    elif fact.category == "severity" and fact.value != "unknown":
        lowered = normalize_text(fact.value)
        if lowered in ("mild", "moderate", "severe"):
            fact.value = lowered
    elif fact.category == "onset_pattern" and fact.value != "unknown":
        lowered = normalize_text(fact.value)
        if lowered in ("sudden", "suddenly", "abrupt"):
            fact.value = "sudden"
        elif lowered in ("gradual", "gradually"):
            fact.value = "gradual"

    fact.concept = canonical_concept
    fact.symptom = canonical_symptom
    return fact


def _fact_key(fact: HealthFact) -> tuple[str | None, str, str, str | None]:
    slot = fact.slot or fact.category
    symptom = fact.symptom
    if slot == "symptom" and fact.value != "unknown":
        symptom = symptom or canonicalize_symptom(fact.value)
    bucket = temporal_bucket(fact.temporal_status)
    extra = None if slot in SINGLE_VALUE_SLOTS else normalize_text(fact.value)
    return symptom, slot, bucket, extra


def _active_symptoms_in_bucket(facts: list[HealthFact], bucket: str) -> list[str]:
    seen: list[str] = []
    for fact in facts:
        if (
            fact.state != "superseded"
            and fact.slot == "symptom"
            and temporal_bucket(fact.temporal_status) == bucket
            and fact.symptom
            and fact.symptom not in seen
            and fact.presence_status != "absent"
        ):
            seen.append(fact.symptom)
    return seen


def _same_fact_meaning(old: HealthFact, new: HealthFact) -> bool:
    return (
        normalize_text(old.value) == normalize_text(new.value)
        and old.presence_status == new.presence_status
        and old.answer_status == new.answer_status
        and old.temporal_status == new.temporal_status
        and old.severity == new.severity
        and old.sudden_onset == new.sudden_onset
        and old.peak_intensity_within_minutes == new.peak_intensity_within_minutes
    )


def _bind_implicit_symptom(
    fact: HealthFact,
    existing_facts: list[HealthFact],
) -> HealthFact:
    """Attach a slot update with omitted symptom to a unique matching symptom."""
    if fact.symptom is not None or fact.slot == "symptom":
        return fact
    bucket = temporal_bucket(fact.temporal_status)
    active_symptoms = _active_symptoms_in_bucket(existing_facts, bucket)
    if len(active_symptoms) == 1:
        candidate = active_symptoms[0]
        # Bind when there is already a prior fact for that symptom+slot or
        # when it is clearly a correction/clarification of the single active symptom.
        has_prior = any(
            existing.state != "superseded"
            and existing.symptom == candidate
            and existing.slot == fact.slot
            and temporal_bucket(existing.temporal_status) == bucket
            for existing in existing_facts
        )
        if has_prior or fact.is_correction or fact.slot in SINGLE_VALUE_SLOTS:
            return fact.model_copy(update={"symptom": candidate})
    return fact


def _apply_update(facts: list[HealthFact], update: FactUpdate) -> None:
    if update.operation == "no_change":
        return
    assert update.proposed_fact is not None
    proposed = update.proposed_fact.model_copy(deep=True)
    if update.operation == "create":
        facts.append(proposed)
        return

    target_key = None
    for existing in facts:
        if existing.fact_id == update.target_fact_id and existing.state != "superseded":
            target_key = _fact_key(existing)
            break
    if target_key is None:
        raise ValueError("Fact update must target an existing non-superseded fact.")

    matching = [
        existing for existing in facts
        if existing.state != "superseded" and _fact_key(existing) == target_key
    ]
    if update.operation in ("update", "clarify"):
        for existing in matching:
            existing.state = "superseded"
            existing.superseded_by = proposed.fact_id
        proposed.state = "active"
        proposed.related_fact_ids = [existing.fact_id for existing in matching]
    elif update.operation == "contradict":
        for existing in matching:
            existing.state = "conflicted"
        proposed.state = "conflicted"
        proposed.related_fact_ids = [existing.fact_id for existing in matching]
    facts.append(proposed)


def resolve_fact_updates(
    previous_facts: Iterable[HealthFact | HealthFactProposal | dict],
    new_facts: Iterable[HealthFact | HealthFactProposal | dict],
    *,
    intent: UserIntent = "unknown",
    clarifying_turn: bool = False,
) -> tuple[list[FactUpdate], list[HealthFact]]:
    """Resolve incoming facts against prior state, handling corrections and conflicts."""
    facts = [_to_health_fact(f) for f in previous_facts]
    incoming = sorted(
        (_to_health_fact(f) for f in new_facts),
        key=lambda f: f.source_message_index,
    )

    updates: list[FactUpdate] = []
    for raw_new in incoming:
        new = _bind_implicit_symptom(raw_new, facts)
        key = _fact_key(new)
        same = [
            existing for existing in facts
            if existing.state != "superseded" and _fact_key(existing) == key
        ]

        if not same:
            update = FactUpdate(
                operation="create",
                proposed_fact=new,
                explanation="New fact recorded.",
                evidence=new.evidence,
            )
            updates.append(update)
            _apply_update(facts, update)
            continue

        old = max(same, key=lambda f: f.source_message_index)
        has_conflict = any(existing.state == "conflicted" for existing in same)

        if _same_fact_meaning(old, new):
            update = FactUpdate(
                operation="no_change",
                explanation="Duplicate fact already recorded.",
            )
        elif new.is_correction or intent == "correction":
            update = FactUpdate(
                operation="update",
                target_fact_id=old.fact_id,
                proposed_fact=new,
                explanation="Explicit correction supersedes previous fact.",
                evidence=new.evidence,
            )
        elif (has_conflict or clarifying_turn or intent == "clarification") and (
            ANSWER_RANK[new.answer_status] >= ANSWER_RANK[old.answer_status]
            and PRESENCE_RANK[new.presence_status] >= PRESENCE_RANK[old.presence_status]
        ):
            update = FactUpdate(
                operation="clarify",
                target_fact_id=old.fact_id,
                proposed_fact=new,
                explanation="Clarification resolves earlier ambiguity or conflict.",
                evidence=new.evidence,
            )
        elif (
            ANSWER_RANK[new.answer_status] > ANSWER_RANK[old.answer_status]
            or (
                PRESENCE_RANK[new.presence_status] > PRESENCE_RANK[old.presence_status]
                and new.presence_status in ("present", "absent")
            )
        ):
            update = FactUpdate(
                operation="update",
                target_fact_id=old.fact_id,
                proposed_fact=new,
                explanation="Higher-certainty report updates earlier uncertain/unknown fact.",
                evidence=new.evidence,
            )
        elif (
            ANSWER_RANK[new.answer_status] < ANSWER_RANK[old.answer_status]
            or PRESENCE_RANK[new.presence_status] < PRESENCE_RANK[old.presence_status]
        ):
            update = FactUpdate(
                operation="no_change",
                explanation="Lower-certainty report does not overwrite existing fact.",
                evidence=new.evidence,
            )
        else:
            update = FactUpdate(
                operation="contradict",
                target_fact_id=old.fact_id,
                proposed_fact=new,
                explanation="Conflicting values of equal certainty require clarification.",
                evidence=new.evidence,
            )

        updates.append(update)
        _apply_update(facts, update)

    return updates, facts


def merge_facts(
    previous_facts: Iterable[HealthFact | HealthFactProposal | dict],
    new_facts: Iterable[HealthFact | HealthFactProposal | dict],
    *,
    intent: UserIntent = "unknown",
    clarifying_turn: bool = False,
) -> list[HealthFact]:
    """Merge new facts into previous facts and return the resulting canonical list."""
    _, resolved = resolve_fact_updates(
        previous_facts,
        new_facts,
        intent=intent,
        clarifying_turn=clarifying_turn,
    )
    return resolved


def conflicted_facts(facts: Iterable[HealthFact]) -> list[HealthFact]:
    """Return facts currently in a conflicted state."""
    return [fact for fact in facts if fact.state == "conflicted"]


def active_facts(facts: Iterable[HealthFact]) -> list[HealthFact]:
    """Return facts currently in an active state."""
    return [fact for fact in facts if fact.state == "active"]
