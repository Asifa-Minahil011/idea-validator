"""Tunable settings for the M8 debate. Defaults are starting values, not truths:
justify any change in a decision record (docs/decisions/)."""
from pydantic import BaseModel, Field

# Hard ceiling from the project description: the debate loop repeats at most 3 rounds.
MAX_ROUNDS = 3


class DebateConfig(BaseModel):
    max_rounds: int = Field(MAX_ROUNDS, ge=1, le=MAX_ROUNDS)
    max_ideas: int = Field(5, ge=1, le=10)

    # --- student capacity ---------------------------------------------------
    # usable hours = hours_per_week * weeks_available * team_size * capacity_margin
    # (hours_per_week is PER PERSON; see README "Assumptions to confirm").
    capacity_margin: float = Field(0.8, gt=0, le=1)  # keep 20% slack ("fits with margin")

    # --- effort heuristic (a floor under the agent's own estimate) -----------
    base_hours: float = 20.0
    hours_per_feature: float = 12.0
    hours_per_missing_skill: float = 15.0

    # --- evidence -------------------------------------------------------------
    min_evidence_per_idea: int = Field(2, ge=1)  # blocking
    # M11's evidence gate wants 3 sources on 2 platforms: below this we only warn.
    warn_below_evidence: int = 3
    warn_below_platforms: int = 2

    # --- duplication ------------------------------------------------------------
    product_dup_hard: float = 0.85      # always a copy, differentiation cannot rescue it
    product_dup_same_user: float = 0.60  # copy if it also targets the same user
    feature_overlap_dup: float = 0.75    # share of idea features that exist in the product
    candidate_dup: float = 0.70          # two candidates this similar are the same idea
    min_novel_tokens: int = 3            # new words a differentiator must add to rescue
