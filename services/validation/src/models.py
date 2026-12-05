from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


# Must match the M11 Verdict Engine's six dimensions exactly (names and order).
Dimension = Literal[
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]


class EvidenceItem(BaseModel):
    evidence_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    source_type: Literal["research", "student_profile"]
    source: str | None = None
    url: str | None = None
    retrieval_score: float | None = None

    @field_validator("evidence_id", "content")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value cannot be blank")
        return value


class ScoreResult(BaseModel):
    dimension: Dimension
    # Numeric 0-5 (decimals allowed). 0 is a real score; abstention is score=None.
    score: float | None = Field(default=None, ge=0, le=5, strict=True, allow_inf_nan=False)
    confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    evidence_ids: list[str] = Field(default_factory=list)
    reasoning: str = Field(min_length=1)
    limitations: list[str] = Field(default_factory=list)
    abstained: bool = False

    @field_validator("reasoning")
    @classmethod
    def require_nonblank_reasoning(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Reasoning cannot be blank")
        return value

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values]
        if any(not value for value in cleaned):
            raise ValueError("Evidence IDs cannot be blank")
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Duplicate evidence IDs are not allowed")
        return cleaned

    @model_validator(mode="after")
    def check_score(self):
        if self.abstained and self.score is not None:
            raise ValueError("An abstained result cannot have a score")
        if not self.abstained and self.score is None:
            raise ValueError("A scored result must have a score")
        if not self.abstained and not self.evidence_ids:
            raise ValueError("A scored result requires evidence IDs")
        return self

    def to_m11_input(self) -> dict[str, Any] | None:
        """Project to the M11 ScoreInput fields, or None for an abstention.

        Only existing values are copied; nothing is invented or defaulted.
        """
        if self.abstained or self.score is None:
            return None
        return {
            "score": float(self.score),
            "confidence": self.confidence,
            "evidence_ids": list(self.evidence_ids),
        }
