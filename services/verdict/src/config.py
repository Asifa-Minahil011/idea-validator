"""Configuration for the M11 Verdict Engine: schema, validation and loading.

All validation happens in `load_config` / `VerdictConfig`, before any calculation.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .models import DIMENSIONS, MAX_SCORE, check_weights


class ConfigError(ValueError):
    """The verdict configuration is missing or invalid."""


class _Cfg(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Thresholds(_Cfg):
    t_go: float = Field(ge=0, le=100)
    t_no: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _ordered(self) -> Thresholds:
        if self.t_no >= self.t_go:
            raise ValueError(f"t_no ({self.t_no:g}) must be lower than t_go ({self.t_go:g})")
        return self


class EvidenceGateCfg(_Cfg):
    min_sources: int = Field(ge=1)
    min_platforms: int = Field(ge=1)
    require_evidence_ids: bool


class FeasibilityGateCfg(_Cfg):
    hours_fit_ratio: float = Field(gt=0)


class DuplicateGateCfg(_Cfg):
    min_differentiation_to_override: float = Field(ge=0, le=MAX_SCORE)


class ConfidenceCfg(_Cfg):
    dimension_weight: float = Field(ge=0, le=1)
    source_weight: float = Field(ge=0, le=1)
    sources_for_full_credit: float = Field(gt=0)
    min_confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _sum_to_one(self) -> ConfidenceCfg:
        total = self.dimension_weight + self.source_weight
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"dimension_weight + source_weight must be 1, got {total:g}")
        return self


class SensitivityCfg(_Cfg):
    weight_delta: float = Field(gt=0, lt=1)
    score_delta: float = Field(gt=0, le=MAX_SCORE)
    score_target: Literal["weakest", "least_confident"]
    max_flips_for_stable: int = Field(ge=0)


class WhatIfCfg(_Cfg):
    step: float = Field(gt=0, le=MAX_SCORE)
    max_changed_dimensions: int = Field(ge=1, le=3)
    max_options: int = Field(ge=1)


class VerdictConfig(_Cfg):
    config_version: str = Field(min_length=1)
    status: str = "provisional"
    goal_presets: dict[str, dict[str, float]] = Field(min_length=1)
    thresholds: Thresholds
    floors: dict[str, float | None]
    evidence_gate: EvidenceGateCfg
    feasibility_gate: FeasibilityGateCfg
    duplicate_gate: DuplicateGateCfg
    confidence: ConfidenceCfg
    sensitivity: SensitivityCfg
    what_if: WhatIfCfg
    score_decimals: int = Field(ge=0, le=6)

    @model_validator(mode="after")
    def _check(self) -> VerdictConfig:
        for goal, weights in self.goal_presets.items():
            check_weights(weights, name=f"goal_presets.{goal}")
        for dim, floor in self.floors.items():
            if dim not in DIMENSIONS:
                raise ValueError(f"floors: unknown dimension '{dim}'")
            if floor is not None and not 0 <= floor <= MAX_SCORE:
                raise ValueError(f"floors.{dim} must be between 0 and {MAX_SCORE:g}")
        return self


def default_config_path() -> Path:
    """VERDICT_CONFIG env var, else repo config/verdict.yaml, else /app/config/verdict.yaml."""
    env = os.environ.get("VERDICT_CONFIG")
    if env:
        return Path(env)
    repo = Path(__file__).resolve().parents[3] / "config" / "verdict.yaml"
    return repo if repo.exists() else Path("/app/config/verdict.yaml")


def parse_config(data: Any) -> VerdictConfig:
    if not isinstance(data, dict):
        raise ConfigError("verdict config must be a YAML mapping")
    try:
        return VerdictConfig.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'config'}: {e['msg']}" for e in exc.errors()
        )
        raise ConfigError(f"invalid verdict config: {problems}") from exc


def load_config(path: str | Path | None = None) -> VerdictConfig:
    """Load and validate the YAML config. Raises ConfigError with a readable message."""
    p = Path(path) if path else default_config_path()
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read verdict config at {p}: {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"verdict config {p} is not valid YAML: {exc}") from exc
    return parse_config(data)
