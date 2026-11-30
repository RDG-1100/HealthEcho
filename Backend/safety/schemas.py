"""Structured schemas for deterministic safety and urgency evaluation."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

SafetyLevel = Literal["RED", "AMBER", "GREEN", "UNSCREENED"]
UrgencyTier = Literal["EMERGENCY", "SEE_DOCTOR_TODAY", "SEE_DOCTOR_IF_NOT_BETTER"]


class SafetyDecision(BaseModel):
    """Authoritative output from the deterministic Python safety engine."""

    model_config = ConfigDict(extra="forbid")

    emergency_detected: bool
    level: SafetyLevel
    detected_signs: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    explanation: str = ""
    requires_override: bool = False
    override_reason: Optional[str] = None

    def to_api_dict(self) -> dict:
        """Return frontend-compatible safety payload."""
        return {
            "emergency_detected": self.emergency_detected,
            "level": self.level,
            "detected_signs": list(self.detected_signs),
            "reasons": list(self.reasons),
            "explanation": self.explanation,
        }


class UrgencyAssessment(BaseModel):
    """Experimental structured urgency metadata."""

    model_config = ConfigDict(extra="forbid")

    experimental: bool = True
    clinician_review_required: bool = True
    tier: UrgencyTier
    reasons: list[str] = Field(default_factory=list)
