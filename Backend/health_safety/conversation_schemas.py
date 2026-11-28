from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FactCategory = Literal[
    "symptom",
    "duration",
    "onset",
    "severity",
    "pattern",
    "trigger",
    "relevant_context",
]


class HealthFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: FactCategory
    # A short description of what the user explicitly reported.
    value: str = Field(min_length=1, max_length=200)
    # Exact words copied from the original user message.
    evidence: str = Field(min_length=1, max_length=300)
    # Index of the original user message containing the evidence.
    source_message_index: int = Field(ge=0)


class HealthContextExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    understood: bool
    facts: list[HealthFact] = Field(default_factory=list)
    clarification_needed: bool
