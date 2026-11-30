"""Chat endpoint router."""

from __future__ import annotations

from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from conversation.orchestrator import process_chat_turn
from core.config import normalize_language_code
from core.exceptions import ConversationCapacityError

router = APIRouter(prefix="/api", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)
    # Accept both "language_code" (canonical) and "language" (frontend alias).
    language_code: str = "en-IN"
    language: str | None = Field(default=None)
    conversation_id: str | None = Field(default=None, max_length=128)

    @field_validator("language_code", "language", mode="before")
    @classmethod
    def _normalize_language(cls, value: object) -> str | None:
        if value is None:
            return None
        return normalize_language_code(value if isinstance(value, str) else None)

    @model_validator(mode="after")
    def _merge_language_fields(self) -> "ChatRequest":
        # If the client sent "language" but not a non-default "language_code", prefer "language".
        if self.language and self.language_code == "en-IN":
            self.language_code = self.language
        return self


_client_provider: Callable[[], Any] = lambda: None


def configure_chat_dependencies(client_provider: Callable[[], Any]) -> None:
    """Bind a callable returning the current SarvamAI client."""
    global _client_provider
    _client_provider = client_provider


@router.post("/chat")
def chat_endpoint(data: ChatRequest) -> dict[str, Any]:
    """Process one conversational health-assistant turn."""
    latest_user_message = next(
        (m.content for m in reversed(data.messages) if m.role == "user"),
        "",
    ).strip()
    if not latest_user_message:
        raise HTTPException(status_code=400, detail="A user message is required.")

    try:
        return process_chat_turn(
            client=_client_provider(),
            messages=data.messages,
            language_code=data.language_code,
            conversation_id=data.conversation_id,
        )
    except ConversationCapacityError as error:
        raise HTTPException(
            status_code=503,
            detail="Conversation capacity is temporarily unavailable.",
        ) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
