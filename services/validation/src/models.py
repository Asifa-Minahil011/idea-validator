from typing import Literal

from pydantic import BaseModel, Field, model_validator


Dimension = Literal[
    "demand_pain",
    "competition_differentiation",
    "feasibility",
    "risk",
    "learning_value",
    "portfolio_value",
]


class EvidenceItem(BaseModel):
    evidence_id: str
    content: str
    source_type: Literal["research", "student_profile"]
    source: str | None = None
    url: str | None = None
    retrieval_score: float | None = None


class ScoreResult(BaseModel):
    dimension: Dimension
    score: int | None = Field(default=None, ge=1, le=5)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    reasoning: str
    limitations: list[str] = Field(default_factory=list)
    abstained: bool = False

    @model_validator(mode="after")
    def check_score(self):
        if self.abstained and self.score is not None:
            raise ValueError("An abstained result cannot have a score")
        if not self.abstained and self.score is None:
            raise ValueError("A scored result must have a score")
        if not self.abstained and not self.evidence_ids:
            raise ValueError("A scored result requires evidence IDs")
        return self
