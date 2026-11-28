from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SymptomConcept = Literal[
    "chest_pain",
    "breathing_difficulty",
    "possible_stroke",
    "loss_of_consciousness",
]
SymptomStatus = Literal[
    "present",
    "absent",
    "uncertain",
]
SymptomSeverity = Literal[
    "mild",
    "moderate",
    "severe",
    "unknown",
]
SymptomTime = Literal[
    "current",
    "recent",
    "historical",
    "uncertain",
]


class SymptomFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concept: SymptomConcept
    status: SymptomStatus
    severity: SymptomSeverity = "unknown"
    sudden_onset: bool | None = None
    # Identifies which user message contains the evidence.
    source_message_index: int = Field(default=0, ge=0)
    # Helps distinguish current symptoms from old medical history.
    temporal_status: SymptomTime = "uncertain"
    # Must be copied exactly from the original user message.
    evidence: str = Field(min_length=1, max_length=300)

    @field_validator("severity", mode="before")
    @classmethod
    def normalize_severity(cls, value):
        if value is None:
            return "unknown"
        return value


class SymptomExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    understood: bool
    findings: list[SymptomFinding] = Field(default_factory=list)
    clarification_needed: bool
