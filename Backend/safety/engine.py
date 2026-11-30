"""Independent deterministic safety engine and action validation gate."""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from conversation.schemas import AgentDecision, ApiAction, HealthFact
from safety.messages import (
    AMBER_EVALUATION_ADDENDUM,
    build_emergency_explanation,
    build_emergency_message,
    build_fallback_message,
)
from safety.rules import evaluate_rule_triggers
from safety.schemas import SafetyDecision

logger = logging.getLogger(__name__)

_UNSAFE_REASSURANCE_RE = re.compile(
    r"\b(?:"
    r"you are (?:medically )?safe|"
    r"nothing to worry about|"
    r"no need to (?:see|visit|consult) a doctor|"
    r"completely harmless|"
    r"definitely not serious|"
    r"don't worry,? it's (?:just|nothing)"
    r")\b",
    re.IGNORECASE,
)

_ACTION_MAP: dict[str, ApiAction] = {
    "ask_question": "ASK_QUESTION",
    "clarify": "CLARIFY",
    "give_guidance": "GIVE_GUIDANCE",
    "finish": "FINISH",
}


def evaluate_safety(
    facts: Iterable[HealthFact],
    *,
    language_code: str = "en-IN",
    has_active_symptom: bool | None = None,
) -> SafetyDecision:
    """Evaluate canonical facts deterministically and fail-safe on unexpected error."""
    try:
        fact_list = list(facts)
        red_signs, amber_reasons = evaluate_rule_triggers(fact_list)

        # If a red sign is present, check whether it has been explicitly NEGATED
        # (presence_status="absent") by a later fact for the same concept.
        # This handles corrections like "actually no, it's not chest pain."
        if red_signs:
            negated_concepts: set[str] = set()
            from safety.rules import _fact_concept, _is_active_window  # noqa: PLC0415
            for fact in fact_list:
                if (
                    _is_active_window(fact)
                    and fact.presence_status == "absent"
                    and fact.state != "superseded"
                ):
                    concept = _fact_concept(fact)
                    if concept:
                        negated_concepts.add(concept)
            # Remove red signs that are definitively negated.
            red_signs = [s for s in red_signs if s not in negated_concepts]

        if red_signs:
            return SafetyDecision(
                emergency_detected=True,
                level="RED",
                detected_signs=red_signs,
                reasons=red_signs,
                explanation=build_emergency_explanation(red_signs, language_code),
            )

        if amber_reasons:
            return SafetyDecision(
                emergency_detected=False,
                level="AMBER",
                detected_signs=[],
                reasons=amber_reasons,
                explanation=(
                    "Concerning or severe symptom characteristics require prompt "
                    "clinical evaluation."
                ),
            )

        # Distinguish GREEN (screened, no configured triggers found) vs UNSCREENED
        active_current_symptoms = [
            f for f in fact_list
            if f.state == "active"
            and f.category in ("symptom", "associated_symptom")
            and f.temporal_status not in ("historical", "resolved", "hypothetical", "quoted")
            and f.presence_status != "absent"
            and f.answer_status != "unknown"
        ]
        has_symptom = (
            has_active_symptom
            if has_active_symptom is not None
            else bool(active_current_symptoms)
        )
        has_supporting_context = any(
            f.state == "active"
            and f.temporal_status not in ("historical", "resolved", "hypothetical", "quoted")
            and (
                f.category != "symptom"
                or f.presence_status == "absent"
            )
            and f.answer_status != "unknown"
            for f in fact_list
        )
        has_conflicts = any(f.state == "conflicted" for f in fact_list)

        if has_symptom and has_supporting_context and not has_conflicts:
            return SafetyDecision(
                emergency_detected=False,
                level="GREEN",
                detected_signs=[],
                reasons=[],
                explanation="No configured emergency warning signs identified from reported facts.",
            )

        return SafetyDecision(
            emergency_detected=False,
            level="UNSCREENED",
            detected_signs=[],
            reasons=[],
            explanation="Insufficient reliable information to establish safety status.",
        )
    except Exception:
        logger.exception("Deterministic safety evaluation failed; failing safe.")
        return SafetyDecision(
            emergency_detected=False,
            level="UNSCREENED",
            detected_signs=[],
            reasons=["safety_evaluation_error"],
            explanation="Safety evaluation could not be completed reliably.",
            requires_override=True,
            override_reason="safety_evaluation_error",
        )


def enforce_safety_gate(
    decision: AgentDecision,
    safety: SafetyDecision,
    language_code: str = "en-IN",
) -> tuple[ApiAction, str, SafetyDecision]:
    """Validate Sarvam's proposed action against deterministic safety rules."""
    if safety.override_reason == "safety_evaluation_error":
        return "FALLBACK", build_fallback_message(language_code), safety

    if safety.level == "RED" or safety.emergency_detected:
        override = safety.model_copy(update={
            "requires_override": True,
            "override_reason": "emergency_warning_sign_detected",
        })
        return (
            "EMERGENCY",
            build_emergency_message(override.detected_signs, language_code),
            override,
        )

    api_action = _ACTION_MAP[decision.action]
    reply = decision.message.strip()

    # Never allow unsafe reassurance claims, especially at AMBER or UNSCREENED levels.
    if _UNSAFE_REASSURANCE_RE.search(reply):
        if safety.level == "AMBER":
            reply = AMBER_EVALUATION_ADDENDUM.get(
                language_code, AMBER_EVALUATION_ADDENDUM["en-IN"]
            )
            safety = safety.model_copy(update={
                "requires_override": True,
                "override_reason": "unsafe_reassurance_blocked",
            })
        else:
            reply = _UNSAFE_REASSURANCE_RE.sub(
                "it is important to monitor your symptoms and consult a clinician if concerned",
                reply,
            )

    # On AMBER guidance/finish turns, ensure prompt medical evaluation is advised.
    if safety.level == "AMBER" and decision.action in ("give_guidance", "finish"):
        lowered = reply.casefold()
        has_eval_advice = any(
            cue in lowered
            for cue in (
                "doctor", "clinician", "healthcare", "medical", "112", "urgent",
                "डॉक्टर", "चिकित्सक", "इमरजेंसी", "चिकित्सा",
                "ডাক্তার", "চিকিৎসক", "জরুরি",
            )
        )
        if not has_eval_advice:
            addendum = AMBER_EVALUATION_ADDENDUM.get(
                language_code, AMBER_EVALUATION_ADDENDUM["en-IN"]
            )
            reply = f"{reply} {addendum}"

    return api_action, reply, safety
