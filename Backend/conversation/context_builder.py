"""Builds bounded, structured context payloads for the Sarvam conversation agent."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from conversation.schemas import ConversationMessage, ConversationState
from core.config import get_settings


def _msg_field(message: Any, field: str) -> Any:
    if isinstance(message, Mapping):
        return message.get(field)
    return getattr(message, field, None)


def normalize_messages(
    messages: Sequence[Any],
) -> tuple[list[ConversationMessage], dict[int, str], int]:
    """Validate and index incoming conversation messages."""
    if isinstance(messages, (str, bytes)) or not isinstance(messages, Sequence):
        raise ValueError("Conversation messages must be a sequence.")

    normalized: list[ConversationMessage] = []
    user_text_by_index: dict[int, str] = {}

    for index, raw in enumerate(messages):
        try:
            item = ConversationMessage(
                role=_msg_field(raw, "role"),
                content=_msg_field(raw, "content"),
                message_index=index,
            )
        except ValidationError as error:
            raise ValueError(f"Conversation message {index} is invalid.") from error
        normalized.append(item)
        if item.role == "user":
            user_text_by_index[index] = item.content

    if not user_text_by_index:
        raise ValueError("At least one user message is required.")

    return normalized, user_text_by_index, max(user_text_by_index)


def _summarize_facts(state: ConversationState) -> dict[str, list[dict[str, Any]]]:
    active: list[dict[str, Any]] = []
    conflicted: list[dict[str, Any]] = []
    for fact in state.facts:
        if fact.state == "superseded":
            continue
        summary = {
            "category": fact.category,
            "concept": fact.concept,
            "symptom": fact.symptom,
            "slot": fact.slot,
            "value": fact.value,
            "presence_status": fact.presence_status,
            "answer_status": fact.answer_status,
            "severity": fact.severity,
            "sudden_onset": fact.sudden_onset,
            "peak_intensity_within_minutes": fact.peak_intensity_within_minutes,
            "temporal_status": fact.temporal_status,
            "source_message_index": fact.source_message_index,
        }
        if fact.state == "conflicted":
            conflicted.append(summary)
        else:
            active.append(summary)
    return {"active_facts": active, "conflicted_facts": conflicted}


def _summarize_questions(state: ConversationState, limit: int = 12) -> list[dict[str, Any]]:
    recent = state.questions[-limit:]
    return [
        {
            "message_index": q.message_index,
            "question_text": q.question_text,
            "status": q.status,
            "answer": q.answer,
        }
        for q in recent
    ]


def build_agent_context(
    messages: Sequence[ConversationMessage],
    latest_user_index: int,
    *,
    state: ConversationState | Mapping[str, Any] | None = None,
    safety_context: Mapping[str, Any] | BaseModel | None = None,
    language_code: str | None = None,
    max_history: int | None = None,
) -> dict[str, Any]:
    """Build the JSON payload sent to Sarvam for the current conversational turn."""
    history_limit = max_history or get_settings().max_history_messages
    window = list(messages[-history_limit:])

    if isinstance(state, ConversationState):
        conv_state = state
    elif isinstance(state, Mapping):
        conv_state = ConversationState.model_validate(dict(state))
    else:
        conv_state = ConversationState()

    if isinstance(safety_context, BaseModel):
        safe_ctx = safety_context.model_dump(mode="json")
    elif isinstance(safety_context, Mapping):
        safe_ctx = dict(safety_context)
    else:
        safe_ctx = {"level": conv_state.safety_status.get("level", "UNSCREENED")}

    fact_groups = _summarize_facts(conv_state)
    latest_user_text = next(
        (m.content for m in reversed(messages) if m.message_index == latest_user_index),
        "",
    )

    # Identify the last assistant question text for STT/clarification context.
    questions_summary = _summarize_questions(conv_state)
    last_open_question: str | None = None
    for q in reversed(conv_state.questions):
        if q.status in ("asked", "unresolved"):
            last_open_question = q.question_text
            break

    # Build a short hint to help Sarvam detect likely STT errors.
    stt_hint = (
        "The user's input may be from a speech recognition (STT) system. "
        "If the latest message appears garbled, nonsensical, or unrelated to the pending question, "
        "treat it as a likely STT error: do NOT extract facts; use action='clarify'."
    )

    return {
        "preferred_language": language_code or conv_state.language or "en-IN",
        "latest_user_message_index": latest_user_index,
        "latest_user_message": latest_user_text,
        "messages": [m.model_dump() for m in window],
        "known_facts": fact_groups["active_facts"],
        "conflicted_facts": fact_groups["conflicted_facts"],
        "unresolved_items": list(conv_state.unresolved_items),
        "previous_questions": questions_summary,
        "last_open_question": last_open_question,
        "safety_context": safe_ctx,
        "turn_count": conv_state.follow_up_count,
        "stt_context_hint": stt_hint,
    }
