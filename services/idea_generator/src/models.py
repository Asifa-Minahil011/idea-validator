"""Data contracts for M8 (Idea Generator).

Inputs that come from other modules (profile from M2/Person C, evidence/gaps/products from
M6/M7/Person A) use extra="ignore" so a new field on their side never breaks M8.
The request root and everything the agents produce use extra="forbid" so typos fail loudly.
"""
from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import MAX_ROUNDS

Compute = Literal["laptop", "free_gpu", "paid"]
Goal = Literal["startup", "portfolio", "course_project"]
COMPUTE_RANK: dict[str, int] = {"laptop": 0, "free_gpu": 1, "paid": 2}

Category = Literal[
    "duplication", "feasibility", "resources", "unsupported_assumption",
    "weak_differentiation", "evidence", "other",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


def _clean_list(values: list[str], lower: bool = False) -> list[str]:
    out: list[str] = []
    for v in values:
        v = v.strip().lower() if lower else v.strip()
        if v and v not in out:
            out.append(v)
    return out


def make_gap_id(description: str, evidence_ids: list[str]) -> str:
    """Deterministic id for a gap that arrived without one."""
    h = hashlib.sha1((description + "|" + ",".join(sorted(evidence_ids))).encode()).hexdigest()
    return f"gap_{h[:8]}"


# ---------------------------------------------------------------- inputs (A / C)
class StudentProfile(_Lenient):
    """Guide 2.1 profile. hours_per_week is PER PERSON; team_size multiplies it."""
    user_id: str | None = None
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(gt=0, le=168)
    weeks_available: int = Field(ge=1, le=104)
    team_size: int = Field(1, ge=1, le=10)
    compute: Compute = "laptop"
    goal: Goal
    interests: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("skills", mode="after")
    @classmethod
    def _skills(cls, v: list[str]) -> list[str]:
        return _clean_list(v, lower=True)

    @field_validator("interests", mode="after")
    @classmethod
    def _interests(cls, v: list[str]) -> list[str]:
        return _clean_list(v)

    @property
    def total_hours(self) -> float:
        return self.hours_per_week * self.weeks_available * self.team_size


class EvidenceItem(_Lenient):
    """One item returned by M6 POST /search (guide 2.2). evidence_id must be exact."""
    evidence_id: str = Field(min_length=1, max_length=200)
    card_id: str | None = None
    name: str | None = None
    quote: str = Field("", max_length=2000)
    source: str = Field(min_length=1, max_length=100)  # platform, e.g. "hackernews"
    url: str | None = None
    date: str | None = None


class ExistingProduct(_Lenient):
    """A product that already exists (from KB cards). Used only for duplicate checks."""
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field("", max_length=2000)
    core_features: list[str] = Field(default_factory=list, max_length=30)
    target_user: str = Field("", max_length=300)


class NicheInfo(_Lenient):
    """Optional M7 niche summary; only used to order gaps (saturated niches last)."""
    name: str
    label: Literal["rising", "flat", "saturated"] | None = None
    trend_slope: float | None = None


class GapInput(_Lenient):
    """A market gap from M7. Map an M7 `gaps` row with GapInput.from_m7_row()."""
    gap_id: str | None = None
    niche: str = Field("", max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)

    @classmethod
    def from_m7_row(cls, niche: str, card_id: str, snippet: str, chunk: str = "c0") -> "GapInput":
        return cls(niche=niche, description=snippet, evidence_ids=[f"{card_id}#{chunk}"])


class ResearchBundle(_Lenient):
    evidence: list[EvidenceItem] = Field(default_factory=list, max_length=500)
    gaps: list[GapInput] = Field(default_factory=list, max_length=200)
    existing_products: list[ExistingProduct] = Field(default_factory=list, max_length=500)
    niches: list[NicheInfo] = Field(default_factory=list, max_length=200)


class GenerationRequest(_Strict):
    profile: StudentProfile
    research: ResearchBundle = Field(default_factory=ResearchBundle)
    niche: str | None = Field(None, max_length=200)   # restrict to a niche, or None = general
    focus: str | None = Field(None, max_length=500)   # free-text wish from the student
    max_ideas: int = Field(5, ge=1, le=10)
    max_rounds: int = Field(MAX_ROUNDS, ge=1, le=MAX_ROUNDS)
    run_id: str | None = Field(None, max_length=100)


# ---------------------------------------------------------------- ideas and critique
class Claim(_Strict):
    """A factual statement about the market. Must cite evidence or it is removed."""
    text: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class Idea(_Strict):
    id: str = Field(min_length=1, max_length=64)
    version: int = Field(1, ge=1)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=2000)
    target_user: str = Field(min_length=1, max_length=300)
    core_features: list[str] = Field(min_length=1, max_length=12)
    differentiators: list[str] = Field(default_factory=list, max_length=10)
    gap_ids: list[str] = Field(default_factory=list, max_length=20)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    claims: list[Claim] = Field(default_factory=list, max_length=20)
    required_skills: list[str] = Field(default_factory=list, max_length=20)
    compute_needed: Compute = "laptop"
    estimated_hours: float = Field(gt=0, le=100_000)  # total build effort for the MVP
    rationale: str = Field("", max_length=1000)
    generated_by: str = Field("", max_length=100)

    @field_validator("core_features", "differentiators", mode="after")
    @classmethod
    def _non_empty_items(cls, v: list[str]) -> list[str]:
        v = _clean_list(v)
        return v

    @field_validator("core_features", mode="after")
    @classmethod
    def _need_one_feature(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("core_features must contain at least one non-empty feature")
        return v

    @field_validator("required_skills", mode="after")
    @classmethod
    def _skills(cls, v: list[str]) -> list[str]:
        return _clean_list(v, lower=True)


class Objection(_Strict):
    category: Category
    text: str = Field(min_length=1, max_length=1000)
    severity: Literal["blocking", "minor"] = "blocking"
    suggestion: str = Field("", max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)
    source: Literal["system", "skeptic"] = "skeptic"
    # Set by the orchestrator, never trusted from an agent: True when backed by valid
    # evidence ids or by a check the code itself reproduced.
    supported: bool = False
    details: dict[str, float | str | None] = Field(default_factory=dict)


# ---------------------------------------------------------------- agent IO
class GapFinding(_Strict):
    gap_id: str | None = None
    niche: str = Field("", max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    idea_ids: list[str] = Field(default_factory=list, max_length=50)


class GapRecord(_Strict):
    """A gap after validation: every evidence id is known to exist in the research."""
    gap_id: str
    niche: str = ""
    description: str
    evidence_ids: list[str]
    origin: Literal["research", "gap_analyst"]


class SkepticAssessment(_Strict):
    idea_id: str
    verdict: Literal["accept", "refine", "reject"]
    objections: list[Objection] = Field(default_factory=list, max_length=20)
    summary: str = Field("", max_length=1000)


class RefineTask(_Strict):
    idea: Idea
    objections: list[Objection]


class EffortModel(_Strict):
    base_hours: float
    hours_per_feature: float
    hours_per_missing_skill: float

    def estimate(self, n_features: int, n_missing_skills: int) -> float:
        return (self.base_hours + self.hours_per_feature * n_features
                + self.hours_per_missing_skill * n_missing_skills)


class IdeatorInput(_Strict):
    round_number: int
    profile: StudentProfile
    research: ResearchBundle
    gaps: list[GapRecord]                 # validated gaps known so far
    niche: str | None = None
    focus: str | None = None
    want_new: int = 0                     # round 1: how many candidates to propose
    tasks: list[RefineTask] = Field(default_factory=list)  # later rounds: ideas to refine
    usable_hours: float
    effort: EffortModel


class GapAnalystInput(_Strict):
    round_number: int
    profile: StudentProfile
    research: ResearchBundle
    ideas: list[Idea]
    known_gaps: list[GapRecord]


class SkepticInput(_Strict):
    round_number: int
    is_final_round: bool
    profile: StudentProfile
    research: ResearchBundle
    ideas: list[Idea]
    gaps: list[GapRecord]
    hard_issues: dict[str, list[Objection]]  # facts the code already established, by idea id


# ---------------------------------------------------------------- checks and results
class HoursReport(_Strict):
    agent_estimate: float
    heuristic_floor: float
    effective: float          # max(agent_estimate, heuristic_floor)
    capacity_total: float     # hours_per_week * weeks * team
    usable: float             # capacity_total * margin
    missing_skills: list[str]
    fits: bool
    shortfall: float          # effective - usable, 0 when it fits


class DuplicateCheck(_Strict):
    verdict: Literal["clear", "rescued_by_differentiation", "duplicate", "no_reference_products"]
    closest_product: str | None = None
    similarity: float = 0.0
    feature_overlap: float | None = None
    same_user: bool | None = None


class SurvivingIdea(_Strict):
    idea: Idea
    explanation: str
    evidence: list[EvidenceItem]
    gaps: list[GapRecord]
    hours: HoursReport
    duplicate_check: DuplicateCheck
    caveats: list[Objection]
    warnings: list[str]
    rounds_to_survive: int
    refined: bool


class DroppedIdea(_Strict):
    idea_id: str
    title: str
    last_version: int
    round_dropped: int
    category: str
    reason: str
    objections: list[Objection]


class RoundSummary(_Strict):
    round: int
    evaluated: list[str]
    accepted: list[str]
    needs_refinement: list[str]
    dropped: list[str]
    new_gaps: int
    discarded_objections: int


class TraceEvent(_Strict):
    step_id: int
    round: int
    agent: str
    kind: Literal["agent_call", "check", "decision"]
    summary: str
    data: dict = Field(default_factory=dict)


class GenerationResult(_Strict):
    run_id: str
    status: Literal["ok", "empty"]
    termination_reason: Literal["all_resolved", "max_rounds_reached", "no_research", "no_candidates"]
    message: str
    rounds_run: int
    max_rounds: int
    mock_agents: bool
    agents: dict[str, str]
    survivors: list[SurvivingIdea]
    dropped: list[DroppedIdea]
    gaps: list[GapRecord]
    rounds: list[RoundSummary]
    warnings: list[str]
    trace: list[TraceEvent]

    @model_validator(mode="after")
    def _status_matches(self) -> "GenerationResult":
        if (self.status == "ok") != bool(self.survivors):
            raise ValueError("status must be 'ok' exactly when there are survivors")
        return self
