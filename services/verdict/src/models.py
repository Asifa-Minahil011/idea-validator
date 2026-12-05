"""Request/response schemas and shared constants for the M11 Verdict Engine."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ENGINE_VERSION = "m11@v1"
MAX_SCORE = 5.0
WEIGHT_TOTAL = 100.0
WEIGHT_TOLERANCE = 1e-6

DIMENSIONS: tuple[str, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)
DIMENSION_LABELS: dict[str, str] = {
    "demand_pain": "Demand and pain",
    "competition": "Competition",
    "differentiation": "Differentiation",
    "feasibility": "Feasibility for this student",
    "risk": "Risk",
    "learning": "Learning and portfolio value",
}
GATE_ORDER: tuple[str, ...] = ("evidence", "feasibility", "risk", "duplicate")

Dimension = Literal[
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
]
GateName = Literal["evidence", "feasibility", "risk", "duplicate"]
GateStatus = Literal["pass", "fail", "unknown"]
Verdict = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
Stability = Literal["STABLE", "BORDERLINE"]
DimensionStatus = Literal["scored", "missing", "abstained_no_evidence"]


class VerdictInputError(ValueError):
    """The caller supplied input the engine cannot evaluate (maps to HTTP 422)."""


def check_weights(weights: Mapping[str, float], name: str = "weights") -> dict[str, float]:
    """Validate a weight mapping: exactly the six dimensions, finite, >= 0, summing to 100."""
    keys = set(weights)
    unknown = sorted(keys - set(DIMENSIONS))
    missing = [d for d in DIMENSIONS if d not in keys]
    if unknown:
        raise ValueError(f"{name}: unknown dimension(s) {unknown}")
    if missing:
        raise ValueError(f"{name}: missing dimension(s) {missing}")
    for dim, value in weights.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name}: weight for '{dim}' must be a finite number, got {value!r}")
        if value < 0:
            raise ValueError(f"{name}: weight for '{dim}' must be >= 0, got {value}")
    total = math.fsum(weights.values())
    if abs(total - WEIGHT_TOTAL) > WEIGHT_TOLERANCE:
        raise ValueError(f"{name} must add up to {WEIGHT_TOTAL:g}, got {total:g}")
    return {d: float(weights[d]) for d in DIMENSIONS}


Score = Annotated[float, Field(strict=True, ge=0, le=MAX_SCORE, allow_inf_nan=False)]
Confidence01 = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
Count = Annotated[int, Field(strict=True, ge=0)]
Hours = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
WeightValue = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
EvidenceId = Annotated[str, Field(min_length=1)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- input


class ScoreInput(_In):
    """One dimension score from a scorer (Guide Sec. 2.2)."""

    score: Score
    confidence: Confidence01
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class ScoresInput(_In):
    """The six dimension scores. `null`/absent means the scorer abstained."""

    demand_pain: ScoreInput | None = None
    competition: ScoreInput | None = None
    differentiation: ScoreInput | None = None
    feasibility: ScoreInput | None = None
    risk: ScoreInput | None = None
    learning: ScoreInput | None = None

    def as_dict(self) -> dict[str, ScoreInput | None]:
        return {d: getattr(self, d) for d in DIMENSIONS}


class EvidenceInfo(_In):
    n_sources: Count
    n_platforms: Count
    evidence_ids: list[EvidenceId] = Field(default_factory=list)

    @model_validator(mode="after")
    def _platforms_le_sources(self) -> EvidenceInfo:
        if self.n_platforms > self.n_sources:
            raise ValueError("n_platforms cannot be larger than n_sources")
        return self


class FeasibilityInfo(_In):
    estimated_hours: Hours
    available_hours: Hours
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class RiskBlocker(_In):
    description: str = Field(min_length=1)
    category: str | None = None
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class DuplicateProduct(_In):
    """An existing product with the same core features for the same user."""

    product: str = Field(min_length=1)
    evidence_ids: list[EvidenceId] = Field(default_factory=list)


class VerdictRequest(_In):
    idea_id: str | None = None
    version: int | None = None
    run_id: str | None = None
    goal: str | None = Field(default=None, description="Goal preset name from the config.")
    weights: dict[str, WeightValue] | None = Field(
        default=None, description="Optional custom weights (six dimensions, sum 100)."
    )
    scores: ScoresInput
    evidence: EvidenceInfo | None = None
    feasibility: FeasibilityInfo | None = None
    risk_blockers: list[RiskBlocker] | None = None
    duplicates: list[DuplicateProduct] | None = None
    include_suggestions: bool = False

    @model_validator(mode="after")
    def _check_weights(self) -> VerdictRequest:
        if self.weights is not None:
            check_weights(self.weights)
        return self


class ScoreChange(_In):
    score: Score
    confidence: Confidence01 | None = None
    evidence_ids: list[EvidenceId] | None = None


class WhatIfRequest(_In):
    verdict_input: VerdictRequest
    changes: dict[Dimension, ScoreChange] = Field(default_factory=dict)
    require_stable: bool | None = Field(
        default=None,
        description="Suggestions only: also require a STABLE GO. null = automatic.",
    )


# ---------------------------------------------------------------- output


class DimensionResult(_Out):
    dimension: str
    label: str
    status: DimensionStatus
    score: float | None
    confidence: float | None
    evidence_ids: list[str]
    weight: float
    weighted_contribution: float | None


class GateResult(_Out):
    gate: GateName
    order: int
    status: GateStatus
    passed: bool
    decisive: bool
    verdict_if_failed: Verdict
    reason: str
    evidence_ids: list[str]
    details: dict[str, Any]


class ConfidenceFactors(_Out):
    mean_dimension_confidence: float | None
    dimensions_counted: int
    per_dimension: dict[str, float]
    n_sources: int | None
    source_factor: float | None
    dimension_weight: float
    source_weight: float
    sources_for_full_credit: float
    missing_inputs: list[str]


class ConfidenceResult(_Out):
    value: float | None
    threshold: float
    sufficient: bool | None
    factors: ConfidenceFactors
    explanation: str


class SensitivityRun(_Out):
    kind: Literal["weight", "score"]
    dimension: str
    direction: Literal["up", "down"]
    old_value: float
    new_value: float
    weighted_score: float | None
    verdict: Verdict
    flipped: bool


class SensitivityResult(_Out):
    status: Stability
    baseline_score: float | None
    baseline_verdict: Verdict
    runs: int
    flipped: int
    results: list[SensitivityRun]
    skipped: list[str]
    explanation: str


class EvidenceReference(_Out):
    evidence_id: str
    used_by: list[str]


class DimensionChange(_Out):
    dimension: str
    from_score: float
    to_score: float
    increase: float


class WhatIfOption(_Out):
    change: str
    changes: list[DimensionChange]
    total_increase: float
    new_score: float | None
    new_verdict: Verdict
    new_stability: Stability | None


class WhatWouldMakeGo(_Out):
    achievable: bool
    already_satisfied: bool
    target: Literal["GO", "STABLE_GO"]
    options: list[WhatIfOption]
    blockers: list[str]
    explanation: str


class VerdictResponse(_Out):
    idea_id: str | None
    version: int | None
    run_id: str | None
    verdict: Verdict
    weighted_score: float | None
    scores: list[DimensionResult]
    weakest_dimension: str | None
    floor_breaches: list[str]
    gates: list[GateResult]
    gate_summary: dict[str, str]
    decisive_gate: str | None
    confidence: ConfidenceResult
    stability: Stability | None
    sensitivity: SensitivityResult | None
    evidence_references: list[EvidenceReference]
    goal: str | None
    weights: dict[str, float]
    weights_source: str
    thresholds: dict[str, float]
    floors: dict[str, float | None]
    config_version: str
    engine_version: str
    reasons: list[str]
    explanation: str
    what_would_make_go: WhatWouldMakeGo | None


class WhatIfResponse(_Out):
    original_verdict: Verdict
    original_weighted_score: float | None
    original_stability: Stability | None
    changes_applied: list[DimensionChange]
    modified_scores: list[DimensionResult]
    modified_weighted_score: float | None
    modified_gates: list[GateResult]
    new_verdict: Verdict
    new_stability: Stability | None
    verdict_changed: bool
    reaches_go: bool
    modified: VerdictResponse
    suggestion: WhatWouldMakeGo | None
    config_version: str
    explanation: str
