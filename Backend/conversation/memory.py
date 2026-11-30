"""Thread-safe in-memory conversation store with TTL eviction and capacity limits."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from conversation.schemas import ConversationState
from core.exceptions import ConversationCapacityError

MAX_SESSIONS = 500
TTL_SECONDS = 30 * 60
MAX_QUESTIONS = 100

logger = logging.getLogger(__name__)

_memory: OrderedDict[str, dict] = OrderedDict()
_lock = threading.Lock()


def _expire_sessions(now: float) -> None:
    expired = [
        conv_id
        for conv_id, data in _memory.items()
        if now - data.get("touched_at", 0.0) > TTL_SECONDS
    ]
    for conv_id in expired:
        del _memory[conv_id]
    if expired:
        logger.info("Expired %d inactive conversation(s).", len(expired))


def ensure_conversation_capacity(conversation_id: str | None) -> None:
    """Verify capacity is available for a new or existing conversation."""
    if not conversation_id:
        return
    with _lock:
        _expire_sessions(time.time())
        if conversation_id not in _memory and len(_memory) >= MAX_SESSIONS:
            raise ConversationCapacityError(
                "Conversation capacity reached; active state was preserved."
            )


def get_conversation(conversation_id: str | None) -> ConversationState:
    """Return a copy of the conversation state, or a fresh state if unknown."""
    if not conversation_id:
        return ConversationState()
    with _lock:
        now = time.time()
        _expire_sessions(now)
        data = _memory.get(conversation_id)
        if data is None:
            return ConversationState(conversation_id=conversation_id)
        state = ConversationState.model_validate(data)
        state.touched_at = now
        _memory[conversation_id] = state.model_dump()
        _memory.move_to_end(conversation_id)
        return state.model_copy(deep=True)


def save_conversation(state: ConversationState) -> ConversationState:
    """Persist an updated conversation state atomically."""
    with _lock:
        now = time.time()
        _expire_sessions(now)
        saved = state.model_copy(deep=True)
        if len(saved.questions) > MAX_QUESTIONS:
            saved.questions = saved.questions[-MAX_QUESTIONS:]
        saved.touched_at = now
        conv_id = saved.conversation_id
        if conv_id:
            if conv_id not in _memory and len(_memory) >= MAX_SESSIONS:
                raise ConversationCapacityError(
                    "Conversation capacity reached; active state was preserved."
                )
            _memory[conv_id] = saved.model_dump()
            _memory.move_to_end(conv_id)
        return saved.model_copy(deep=True)


def update_conversation(
    conversation_id: str | None,
    fn: Callable[[ConversationState], ConversationState | None],
) -> ConversationState:
    """Atomically load, transform, and save a conversation state."""
    with _lock:
        now = time.time()
        _expire_sessions(now)
        data = _memory.get(conversation_id) if conversation_id else None
        current = (
            ConversationState.model_validate(data)
            if data is not None
            else ConversationState(conversation_id=conversation_id)
        )
        updated = fn(current) or current
        if not isinstance(updated, ConversationState):
            updated = ConversationState.model_validate(updated)
        if conversation_id:
            updated.conversation_id = conversation_id
        if len(updated.questions) > MAX_QUESTIONS:
            updated.questions = updated.questions[-MAX_QUESTIONS:]
        updated.touched_at = now
        if conversation_id:
            if conversation_id not in _memory and len(_memory) >= MAX_SESSIONS:
                raise ConversationCapacityError(
                    "Conversation capacity reached; active state was preserved."
                )
            _memory[conversation_id] = updated.model_dump()
            _memory.move_to_end(conversation_id)
        return updated.model_copy(deep=True)


def clear_conversation(conversation_id: str | None) -> None:
    """Remove a conversation from memory if present."""
    if not conversation_id:
        return
    with _lock:
        _memory.pop(conversation_id, None)


def clear_all_conversations() -> None:
    """Clear all conversations from memory (intended for tests)."""
    with _lock:
        _memory.clear()
