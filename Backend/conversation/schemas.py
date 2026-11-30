"""Canonical Pydantic schemas for conversation state and Sarvam agent decisions."""

from __future__ import annotations

from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

UserIntent = Literal[
    "health_concern",
    "health_question",
    "clarification",
    "correction",
    "general_conversation",
    "unknown",
]

AgentAction = Literal[
    "ask_question",
    "clarify",
    "give_guidance",
    "finish",
]

ApiAction = Literal[
    "ASK_QUESTION",
    "CLARIFY",
    "GIVE_GUIDANCE",
    "FINISH",
    "EMERGENCY",
    "FALLBACK",
]

FactCategory = Literal[
    "symptom",
    "duration",
    "onset",
    "onset_pattern",
    "peak_speed",
    "severity",
    "progression",
    "pattern",
    "trigger",
    "associated_symptom",
    "medical_history",
    "relevant_context",
    "context",
    "measurement",
    "medication_context",
    "other",
    "unknown",
]

PresenceStatus = Literal[
    "present",
    "absent",
    "uncertain",
    "unknown",
]

AnswerStatus = Literal[
    "reported",
    "inferred",
    "unknown",
]

FactState = Literal[
    "active",
    "conflicted",
    "superseded",
]

SeverityLevel = Literal[
    "mild",
    "moderate",
    "severe",
    "unknown",
]

TemporalStatus = Literal[
    "current",
    "recent",
    "historical",
    "resolved",
    "hypothetical",
    "quoted",
    "uncertain",
    "unknown",
]

FactUpdateOperation = Literal[
    "create",
    "update",
    "clarify",
    "contradict",
    "no_change",
]

QuestionStatus = Literal[
    "asked",
    "answered",
    "unknown",
    "unresolved",
]

ConversationStage = Literal[
    "intake",
    "clarification",
    "guidance",
    "completed",
    "emergency",
    "general",
    "fallback",
]

SLOT_BY_CATEGORY: dict[str, str] = {
    "symptom": "symptom",
    "duration": "duration",
    "onset": "onset_time",
    "onset_pattern": "onset_pattern",
    "peak_speed": "peak_speed",
    "severity": "severity",
    "progression": "progression",
    "pattern": "pattern",
    "trigger": "trigger",
    "associated_symptom": "associated_symptom",
    "medical_history": "medical_history",
    "relevant_context": "context",
    "context": "context",
    "measurement": "measurement",
    "medication_context": "medication_context",
}


def _normalize_fact_semantics(obj: HealthFactProposal | HealthFact) -> None:
    expected_slot = SLOT_BY_CATEGORY.get(obj.category)
    if obj.slot is None:
        obj.slot = expected_slot or obj.category
    elif expected_slot is not None and obj.slot != expected_slot:
        # Allow onset category with onset_time slot cleanly
        raise ValueError(
            f"Category '{obj.category}' requires slot '{expected_slot}'."
        )

    if obj.category in ("symptom", "associated_symptom") and obj.symptom is None:
        if obj.value != "unknown":
            obj.symptom = obj.value

    if obj.category in ("symptom", "associated_symptom") and obj.presence_status is None:
        obj.presence_status = "unknown" if obj.answer_status == "unknown" else "present"

    if obj.value == "unknown" and obj.answer_status == "reported":
        raise ValueError("The value 'unknown' requires unknown answer status.")

    if obj.answer_status == "unknown" and obj.value != "unknown":
        if obj.category not in ("symptom", "associated_symptom"):
            raise ValueError("Unknown facts must use the value 'unknown'.")


class HealthFactProposal(BaseModel):
    """Untrusted fact extracted by Sarvam; IDs and lifecycle state belong to Python."""

    model_config = ConfigDict(extra="forbid")

    category: FactCategory
    concept: Optional[str] = Field(default=None, max_length=100)
    symptom: Optional[str] = Field(default=None, max_length=100)
    slot: Optional[str] = Field(default=None, max_length=100)
    value: str = Field(min_length=1, max_length=200)
    presence_status: Optional[PresenceStatus] = None
    answer_status: AnswerStatus = "reported"
    severity: Optional[SeverityLevel] = None
    sudden_onset: Optional[bool] = None
    peak_intensity_within_minutes: Optional[bool] = None
    temporal_status: TemporalStatus = "current"
    evidence: str = Field(min_length=1, max_length=300)
    source_message_index: int = Field(ge=0)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    is_correction: bool = False

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: object) -> object:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in ("mild", "moderate", "severe", "unknown"):
                return lowered
        return value

    @model_validator(mode="after")
    def validate_proposal_semantics(self) -> HealthFactProposal:
        _normalize_fact_semantics(self)
        return self


class HealthFact(BaseModel):
    """Authoritative canonical fact maintained by Python."""

    model_config = ConfigDict(extra="forbid")

    fact_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        max_length=64,
    )
    category: FactCategory = "other"
    concept: Optional[str] = Field(default=None, max_length=100)
    symptom: Optional[str] = Field(default=None, max_length=100)
    slot: Optional[str] = Field(default=None, max_length=100)
    value: str = Field(min_length=1, max_length=200)
    presence_status: Optional[PresenceStatus] = None
    answer_status: AnswerStatus = "reported"
    severity: Optional[SeverityLevel] = None
    sudden_onset: Optional[bool] = None
    peak_intensity_within_minutes: Optional[bool] = None
    temporal_status: TemporalStatus = "current"
    evidence: str = Field(min_length=1, max_length=300)
    source_message_index: int = Field(ge=0)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    is_correction: bool = False
    state: FactState = "active"
    superseded_by: Optional[str] = Field(default=None, max_length=64)
    related_fact_ids: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_fact_semantics(self) -> HealthFact:
        _normalize_fact_semantics(self)
        return self


class FactUpdate(BaseModel):
    """Auditable state transition emitted by the fact resolver."""

    model_config = ConfigDict(extra="forbid")

    operation: FactUpdateOperation
    target_fact_id: Optional[str] = Field(default=None, max_length=64)
    proposed_fact: Optional[HealthFact] = None
    explanation: str = Field(default="", max_length=500)
    evidence: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def validate_operation_target(self) -> FactUpdate:
        if self.operation == "create":
            if self.target_fact_id is not None or self.proposed_fact is None:
                raise ValueError("Create updates require a proposed fact and no target.")
        elif self.operation in {"update", "clarify", "contradict"}:
            if self.target_fact_id is None or self.proposed_fact is None:
                raise ValueError("Fact updates require a target and proposed fact.")
        elif self.target_fact_id is not None or self.proposed_fact is not None:
            raise ValueError("No-change updates cannot target or propose a fact.")
        return self


class QuestionRecord(BaseModel):
    """Record of an assistant question asked during the conversation."""

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        max_length=64,
    )
    question_text: str = Field(min_length=1, max_length=1000)
    message_index: int = Field(ge=0)
    status: QuestionStatus = "asked"
    answer: Optional[str] = Field(default=None, max_length=1000)
    answer_message_index: Optional[int] = Field(default=None, ge=0)


class ConversationMessage(BaseModel):
    """Indexed message stored in conversation history."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=3000)
    message_index: int = Field(ge=0)


class AgentDecision(BaseModel):
    """Structured conversational decision returned by Sarvam AI."""

    model_config = ConfigDict(extra="forbid")

    understood: bool
    intent: UserIntent
    facts: list[HealthFactProposal] = Field(default_factory=list)
    action: AgentAction
    message: str = Field(min_length=1, max_length=3000)
    unresolved_items: list[str] = Field(default_factory=list, max_length=50)
    wants_advice: bool = False
    reason: str = Field(default="", max_length=500)


class ConversationState(BaseModel):
    """Authoritative structured state for a single conversation."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=2, ge=1)
    conversation_id: Optional[str] = Field(default=None, max_length=128)
    messages: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=1000,
    )
    facts: list[HealthFact] = Field(default_factory=list)
    questions: list[QuestionRecord] = Field(default_factory=list)
    unresolved_items: list[str] = Field(default_factory=list, max_length=50)
    current_intent: UserIntent = "unknown"
    language: Optional[str] = Field(default=None, max_length=16)
    stage: ConversationStage = "intake"
    safety_status: dict = Field(default_factory=dict)
    follow_up_count: int = Field(default=0, ge=0)
    agent_failures: int = Field(default=0, ge=0)
    touched_at: float = 0.0

    @model_validator(mode="after")
    def validate_unique_state_records(self) -> ConversationState:
        fact_ids = [fact.fact_id for fact in self.facts]
        question_ids = [question.question_id for question in self.questions]
        message_indices = [message.message_index for message in self.messages]
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("Conversation fact IDs must be unique.")
        if len(question_ids) != len(set(question_ids)):
            raise ValueError("Conversation question IDs must be unique.")
        if len(message_indices) != len(set(message_indices)):
            raise ValueError("Conversation message indices must be unique.")
        if message_indices != sorted(message_indices):
            raise ValueError("Conversation messages must be in index order.")
        return self
