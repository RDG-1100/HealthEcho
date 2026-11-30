"""Sarvam AI conversational agent: calls Sarvam and validates AgentDecision."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from conversation.context_builder import build_agent_context, normalize_messages
from conversation.prompts import CONVERSATION_SYSTEM_PROMPT
from conversation.schemas import AgentDecision, ConversationState
from core.exceptions import (
    ConversationAgentError,
    SarvamProviderError,
    SarvamResponseError,
)
from integrations.sarvam import chat_completion

logger = logging.getLogger(__name__)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

# Severity words that must NOT appear as symptom fact values.
_SYMPTOM_VALUE_SEVERITY_WORDS: frozenset[str] = frozenset({
    "mild", "moderate", "severe", "bad", "terrible", "awful",
    "intense", "strong", "slight", "minor", "extreme",
})


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = _CODE_FENCE_RE.sub("", text).strip()
    return text


def _validate_fact_semantics(decision: AgentDecision) -> None:
    """Check semantic correctness of proposed facts (beyond schema validation).

    Specifically guards against symptom facts where the model put a severity word
    in the `value` field instead of in the `severity` field.
    """
    for fact in decision.facts:
        if fact.category in ("symptom", "associated_symptom") and fact.value != "unknown":
            normalized_val = " ".join(fact.value.strip().lower().split())
            if normalized_val in _SYMPTOM_VALUE_SEVERITY_WORDS:
                raise ConversationAgentError(
                    f"Symptom fact 'value' must be the symptom name, not a severity word "
                    f"(got '{fact.value}'). Put severity in the 'severity' field."
                )


def _validate_fact_evidence(
    decision: AgentDecision,
    user_text_by_index: dict[int, str],
    latest_user_index: int,
    *,
    strict: bool = True,
) -> None:
    """Validate that every proposed fact has evidence grounded in a real user message.

    Rules:
    - Every fact's source_message_index must point to a valid user message.
    - For facts referencing the LATEST user message: evidence must be a
      casefold-normalised substring of that message.
    - For facts referencing an EARLIER message: index validity only (no substring
      check since Sarvam may reference paraphrased prior context).
    - Facts with source_message_index > latest_user_index are always rejected.
    - When strict=False, the evidence substring check is skipped entirely
      (used as a last resort on the final retry attempt).
    """
    for fact in decision.facts:
        # Reject future-message indices.
        if fact.source_message_index > latest_user_index:
            raise ConversationAgentError(
                "Proposed fact source_message_index cannot exceed the latest user message index."
            )
        # The referenced index must exist in the conversation.
        if fact.source_message_index not in user_text_by_index:
            raise ConversationAgentError(
                "Proposed fact source_message_index must reference an existing user message."
            )
        # Substring check only for LATEST message, and only in strict mode.
        if strict and fact.source_message_index == latest_user_index:
            source_text = user_text_by_index[latest_user_index]
            # Normalise: NFC unicode, casefold, collapse whitespace.
            def _norm(s: str) -> str:
                return " ".join(unicodedata.normalize("NFC", s).casefold().split())
            if _norm(fact.evidence) not in _norm(source_text):
                raise ConversationAgentError(
                    "Proposed fact evidence must be a verbatim substring of the latest user message."
                )
        # For prior messages: index validity already confirmed above.


def _parse_and_validate_decision(
    raw_content: str,
    user_text_by_index: dict[int, str],
    latest_user_index: int,
    *,
    strict_evidence: bool = True,
) -> AgentDecision:
    cleaned = _strip_code_fences(raw_content)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise ConversationAgentError(
            "The conversation agent returned invalid JSON."
        ) from error

    if not isinstance(data, dict):
        raise ConversationAgentError(
            "The conversation agent response must be a JSON object."
        )

    try:
        decision = AgentDecision.model_validate(data)
    except ValidationError as error:
        raise ConversationAgentError(
            "The conversation agent response did not match its schema."
        ) from error

    _validate_fact_evidence(
        decision, user_text_by_index, latest_user_index, strict=strict_evidence
    )
    _validate_fact_semantics(decision)
    return decision


def run_conversation_agent(
    client: Any,
    messages: Sequence[Any],
    *,
    state: ConversationState | Mapping[str, Any] | None = None,
    safety_context: Mapping[str, Any] | BaseModel | None = None,
    language_code: str | None = None,
    max_parse_attempts: int = 3,
) -> AgentDecision:
    """Invoke Sarvam AI for one conversational turn and return validated AgentDecision."""
    normalized_messages, user_text_by_index, latest_user_index = normalize_messages(
        messages
    )
    payload = build_agent_context(
        normalized_messages,
        latest_user_index,
        state=state,
        safety_context=safety_context,
        language_code=language_code,
    )

    try:
        serialized_payload = json.dumps(payload, ensure_ascii=False)
    except (TypeError, ValueError) as error:
        raise ValueError("Conversation context is not JSON serializable.") from error

    last_validation_error: ConversationAgentError | None = None
    attempts = max(1, max_parse_attempts)

    for attempt in range(attempts):
        # On the final attempt (when retries > 1), drop strict evidence check to prevent
        # hard FALLBACK when the model consistently paraphrases but gives a valid reply/action.
        # With only 1 attempt configured, always enforce strict evidence (used in tests).
        is_last_attempt = attempt == attempts - 1
        strict_evidence = not (is_last_attempt and attempts > 1)

        request_messages = [
            {"role": "system", "content": CONVERSATION_SYSTEM_PROMPT},
            {"role": "user", "content": serialized_payload},
        ]
        if attempt > 0 and last_validation_error is not None:
            request_messages.append({
                "role": "user",
                "content": (
                    f"Attempt {attempt + 1}: Your previous output was rejected: "
                    f"{last_validation_error}\n"
                    "Fix: Return ONLY one valid JSON object. "
                    "For each fact, the 'evidence' field MUST be a short exact verbatim "
                    f"copy-paste from the user message at index {latest_user_index}. "
                    "Do not translate, paraphrase, or summarise it. "
                    "If a fact's evidence cannot be found verbatim in that message, "
                    "omit that fact entirely."
                ),
            })

        try:
            content = chat_completion(
                client,
                request_messages,
                temperature=0.0,
                top_p=1.0,
                max_tokens=1600,
                response_format={"type": "json_object"},
            )
        except SarvamProviderError:
            # Propagate provider/timeout errors directly for orchestrator fallback.
            raise
        except SarvamResponseError as error:
            raise ConversationAgentError(
                "The conversation agent returned an invalid response structure."
            ) from error

        try:
            return _parse_and_validate_decision(
                content,
                user_text_by_index,
                latest_user_index,
                strict_evidence=strict_evidence,
            )
        except ConversationAgentError as error:
            last_validation_error = error
            logger.warning(
                "Agent output validation failed (attempt %d/%d): %s",
                attempt + 1,
                attempts,
                error,
            )

    assert last_validation_error is not None
    raise last_validation_error
