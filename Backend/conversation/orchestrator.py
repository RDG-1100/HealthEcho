"""Single conversation orchestration pipeline for HealthEcho."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from conversation.agent import run_conversation_agent
from conversation.context_builder import normalize_messages
from conversation.fact_resolver import conflicted_facts, resolve_fact_updates
from conversation.memory import (
    ensure_conversation_capacity,
    get_conversation,
    save_conversation,
)
from conversation.schemas import (
    ApiAction,
    ConversationMessage,
    ConversationStage,
    ConversationState,
    HealthFact,
    QuestionRecord,
)
from core.config import normalize_language_code
from core.exceptions import ConversationAgentError, SarvamProviderError
from core.logging import log_event
from safety.engine import enforce_safety_gate, evaluate_safety
from safety.messages import (
    build_emergency_explanation,
    build_emergency_message,
    build_fallback_message,
)
from safety.rules import assess_urgency, screen_latest_message_fallback
from safety.schemas import SafetyDecision

logger = logging.getLogger(__name__)

_STAGE_BY_ACTION: dict[ApiAction, ConversationStage] = {
    "ASK_QUESTION": "intake",
    "CLARIFY": "clarification",
    "GIVE_GUIDANCE": "guidance",
    "FINISH": "completed",
    "EMERGENCY": "emergency",
    "FALLBACK": "fallback",
}


def _update_question_records(
    questions: list[QuestionRecord],
    *,
    latest_user_message: str,
    latest_user_index: int,
    new_facts_unknown_only: bool,
    new_facts_present: bool,
    api_action: ApiAction,
    reply: str,
    assistant_message_index: int,
) -> list[QuestionRecord]:
    updated = [q.model_copy(deep=True) for q in questions]

    # Mark the latest open assistant question as answered/unknown on user response.
    for idx in range(len(updated) - 1, -1, -1):
        if updated[idx].status in ("asked", "unresolved"):
            if new_facts_unknown_only and new_facts_present:
                updated[idx].status = "unknown"
            elif api_action == "CLARIFY":
                updated[idx].status = "unresolved"
            else:
                updated[idx].status = "answered"
            updated[idx].answer = latest_user_message[:1000]
            updated[idx].answer_message_index = latest_user_index
            break

    if api_action in ("ASK_QUESTION", "CLARIFY"):
        updated.append(
            QuestionRecord(
                question_text=reply[:1000],
                message_index=assistant_message_index,
                status="asked",
            )
        )
    return updated


def _public_conversation_state(state: ConversationState) -> dict[str, Any]:
    return {
        "conversation_id": state.conversation_id,
        "stage": state.stage,
        "intent": state.current_intent,
        "language": state.language or "en-IN",
        "follow_up_count": state.follow_up_count,
        "unresolved_items": list(state.unresolved_items),
        "facts": [
            {
                "fact_id": f.fact_id,
                "category": f.category,
                "concept": f.concept,
                "symptom": f.symptom,
                "slot": f.slot,
                "value": f.value,
                "presence_status": f.presence_status,
                "answer_status": f.answer_status,
                "severity": f.severity,
                "temporal_status": f.temporal_status,
                "state": f.state,
            }
            for f in state.facts
            if f.state != "superseded"
        ],
    }


def _handle_agent_failure(
    *,
    state: ConversationState,
    normalized_messages: list[ConversationMessage],
    latest_user_message: str,
    language_code: str,
    reason: str,
) -> dict[str, Any]:
    """Fail safely without falling back to any fixed questionnaire."""
    fallback_signs = screen_latest_message_fallback(latest_user_message)
    if fallback_signs:
        safety = SafetyDecision(
            emergency_detected=True,
            level="RED",
            detected_signs=fallback_signs,
            reasons=fallback_signs,
            explanation=build_emergency_explanation(fallback_signs, language_code),
            requires_override=True,
            override_reason=reason,
        )
        reply = build_emergency_message(fallback_signs, language_code)
        api_action: ApiAction = "EMERGENCY"
        stage: ConversationStage = "emergency"
    else:
        safety = SafetyDecision(
            emergency_detected=False,
            level="UNSCREENED",
            detected_signs=[],
            reasons=[reason],
            explanation=(
                "The health assessment could not be completed because the "
                "conversational service failed."
            ),
            requires_override=True,
            override_reason=reason,
        )
        reply = build_fallback_message(language_code)
        api_action = "FALLBACK"
        stage = "fallback"

    updated_messages = [
        *normalized_messages,
        ConversationMessage(
            role="assistant",
            content=reply,
            message_index=len(normalized_messages),
        ),
    ]
    next_state = state.model_copy(update={
        "messages": updated_messages,
        "language": language_code,
        "stage": stage,
        "safety_status": safety.to_api_dict(),
        "agent_failures": state.agent_failures + 1,
    })
    saved_state = save_conversation(next_state)
    urgency = assess_urgency(saved_state.facts)

    return {
        "reply": reply,
        "action": api_action,
        "safety": safety.to_api_dict(),
        "conversation_state": _public_conversation_state(saved_state),
        "urgency_assessment": urgency.model_dump(),
    }


def process_chat_turn(
    *,
    client: Any,
    messages: Sequence[Any],
    language_code: str | None = "en-IN",
    conversation_id: str | None = None,
    agent_fn: Any = run_conversation_agent,
) -> dict[str, Any]:
    """Execute one complete conversational turn through the HealthEcho pipeline."""
    lang = normalize_language_code(language_code)
    normalized_messages, user_text_by_index, latest_user_index = normalize_messages(
        messages
    )
    latest_user_message = user_text_by_index[latest_user_index].strip()
    if not latest_user_message:
        raise ValueError("A non-empty user message is required.")

    ensure_conversation_capacity(conversation_id)
    state = get_conversation(conversation_id)
    state = state.model_copy(update={
        "messages": normalized_messages,
        "language": lang,
    })

    safety_context = state.safety_status or {"level": "UNSCREENED"}

    try:
        decision = agent_fn(
            client,
            normalized_messages,
            state=state,
            safety_context=safety_context,
            language_code=lang,
        )
    except (SarvamProviderError, ConversationAgentError, ValueError) as error:
        log_event(
            logger,
            logging.WARNING,
            "chat_agent_fallback",
            conversation_id=conversation_id,
            error_type=type(error).__name__,
        )
        return _handle_agent_failure(
            state=state,
            normalized_messages=normalized_messages,
            latest_user_message=latest_user_message,
            language_code=lang,
            reason="sarvam_unavailable",
        )

    was_clarifying = state.stage == "clarification" or bool(state.unresolved_items)
    try:
        _, resolved_facts = resolve_fact_updates(
            state.facts,
            decision.facts,
            intent=decision.intent,
            clarifying_turn=was_clarifying,
        )
    except (ValueError, TypeError) as error:
        log_event(
            logger,
            logging.WARNING,
            "fact_resolution_error",
            conversation_id=conversation_id,
            error=str(error),
        )
        # Fall back to existing facts; don't crash the conversation.
        resolved_facts = list(state.facts)

    safety_decision = evaluate_safety(
        resolved_facts,
        language_code=lang,
    )
    api_action, reply, final_safety = enforce_safety_gate(
        decision,
        safety_decision,
        language_code=lang,
    )

    if final_safety.override_reason == "safety_evaluation_error":
        stage: ConversationStage = "fallback"
    elif api_action == "EMERGENCY":
        stage = "emergency"
    elif decision.intent == "general_conversation" and api_action != "EMERGENCY":
        stage = "general"
    else:
        stage = _STAGE_BY_ACTION[api_action]

    conflicted_keys = [
        f"{f.symptom or 'general'}:{f.slot}"
        for f in conflicted_facts(resolved_facts)
    ]
    unresolved_items = list(dict.fromkeys([
        *conflicted_keys,
        *(item for item in decision.unresolved_items if item),
    ]))[:50]

    new_facts_present = bool(decision.facts)
    new_facts_unknown_only = new_facts_present and all(
        f.answer_status == "unknown" for f in decision.facts
    )

    assistant_index = len(normalized_messages)
    updated_questions = _update_question_records(
        state.questions,
        latest_user_message=latest_user_message,
        latest_user_index=latest_user_index,
        new_facts_unknown_only=new_facts_unknown_only,
        new_facts_present=new_facts_present,
        api_action=api_action,
        reply=reply,
        assistant_message_index=assistant_index,
    )

    updated_messages = [
        *normalized_messages,
        ConversationMessage(
            role="assistant",
            content=reply,
            message_index=assistant_index,
        ),
    ]

    next_follow_up_count = (
        state.follow_up_count + 1
        if api_action in ("ASK_QUESTION", "CLARIFY")
        else state.follow_up_count
    )

    next_state = state.model_copy(update={
        "messages": updated_messages,
        "facts": resolved_facts,
        "questions": updated_questions,
        "unresolved_items": unresolved_items,
        "current_intent": decision.intent,
        "language": lang,
        "stage": stage,
        "safety_status": final_safety.to_api_dict(),
        "follow_up_count": next_follow_up_count,
        "agent_failures": 0,
    })
    saved_state = save_conversation(next_state)
    urgency = assess_urgency(saved_state.facts)

    log_event(
        logger,
        logging.INFO,
        "chat_turn_completed",
        conversation_id=conversation_id,
        intent=decision.intent,
        agent_action=decision.action,
        api_action=api_action,
        safety_level=final_safety.level,
        fact_count=len(saved_state.facts),
        unresolved_count=len(saved_state.unresolved_items),
    )

    return {
        "reply": reply,
        "action": api_action,
        "safety": final_safety.to_api_dict(),
        "conversation_state": _public_conversation_state(saved_state),
        "urgency_assessment": urgency.model_dump(),
    }
