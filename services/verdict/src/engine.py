"""M11 deterministic Verdict Engine. Plain code: no LLM, no I/O, same input -> same output.

Flow (Description Sec. 5.2/5.3, Figure 4):
gates in order (evidence, feasibility, risk, duplicate) -> weighted score -> confidence check
-> GO / PIVOT / NO-GO by T_go, T_no and floors -> sensitivity.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .config import VerdictConfig
from .models import (
    DIMENSION_LABELS,
    DIMENSIONS,
    ENGINE_VERSION,
    GATE_ORDER,
    MAX_SCORE,
    ConfidenceFactors,
    ConfidenceResult,
    DimensionChange,
    DimensionResult,
    DimensionStatus,
    EvidenceInfo,
    EvidenceReference,
    GateResult,
    ScoreChange,
    ScoreInput,
    ScoresInput,
    SensitivityResult,
    SensitivityRun,
    Stability,
    Verdict,
    VerdictInputError,
    VerdictRequest,
    VerdictResponse,
    WhatIfOption,
    WhatIfRequest,
    WhatIfResponse,
    WhatWouldMakeGo,
    check_weights,
)

Scores = dict[str, ScoreInput | None]
EPS = 1e-9


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:g}"


def _r(x: float, cfg: VerdictConfig) -> float:
    return round(x, cfg.score_decimals)


# ------------------------------------------------------------------ weights & scores


def resolve_weights(
    goal: str | None, override: Mapping[str, float] | None, cfg: VerdictConfig
) -> tuple[dict[str, float], str]:
    """Return (weights, source label). A request override wins over the goal preset."""
    if override is not None:
        try:
            weights = check_weights(override)
        except ValueError as exc:
            raise VerdictInputError(str(exc)) from exc
        return weights, "request_override"
    if goal is None:
        raise VerdictInputError("provide either 'goal' (a preset name) or custom 'weights'")
    if goal not in cfg.goal_presets:
        raise VerdictInputError(
            f"unknown goal '{goal}'; available presets: {sorted(cfg.goal_presets)}"
        )
    return check_weights(cfg.goal_presets[goal], name=f"goal_presets.{goal}"), f"preset:{goal}"


def weighted_score(scores: Mapping[str, float], weights: Mapping[str, float]) -> float:
    """Sum(weight x score) scaled to 0..100 (weights are normalised by their total)."""
    total = math.fsum(weights.values())
    return 100.0 * math.fsum(weights[d] * scores[d] for d in DIMENSIONS) / (total * MAX_SCORE)


def effective_scores(
    scores: Scores, cfg: VerdictConfig
) -> tuple[Scores, dict[str, DimensionStatus]]:
    """Drop abstained scores. Missing evidence is never turned into a zero."""
    eff: Scores = {}
    status: dict[str, DimensionStatus] = {}
    for d in DIMENSIONS:
        s = scores[d]
        if s is None:
            eff[d], status[d] = None, "missing"
        elif cfg.evidence_gate.require_evidence_ids and not s.evidence_ids:
            eff[d], status[d] = None, "abstained_no_evidence"
        else:
            eff[d], status[d] = s, "scored"
    return eff, status


def _uniq(*lists: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for lst in lists:
        for item in lst:
            seen.setdefault(item, None)
    return list(seen)


# ------------------------------------------------------------------ confidence


def compute_confidence(
    eff: Scores, evidence: EvidenceInfo | None, cfg: VerdictConfig
) -> ConfidenceResult:
    """confidence = w_d x mean dimension confidence + w_s x min(1, sources / full_credit)."""
    c = cfg.confidence
    per = {d: s.confidence for d, s in eff.items() if s is not None}
    mean = math.fsum(per.values()) / len(per) if per else None
    missing: list[str] = []
    if mean is None:
        missing.append("no usable dimension confidence")
    n_sources = evidence.n_sources if evidence else None
    source_factor = None
    if evidence is None:
        missing.append("evidence info (n_sources)")
    else:
        source_factor = min(1.0, evidence.n_sources / c.sources_for_full_credit)
    value = None
    if mean is not None and source_factor is not None:
        value = round(c.dimension_weight * mean + c.source_weight * source_factor, 4)
    sufficient = None if value is None else value >= c.min_confidence
    factors = ConfidenceFactors(
        mean_dimension_confidence=None if mean is None else round(mean, 4),
        dimensions_counted=len(per),
        per_dimension=per,
        n_sources=n_sources,
        source_factor=None if source_factor is None else round(source_factor, 4),
        dimension_weight=c.dimension_weight,
        source_weight=c.source_weight,
        sources_for_full_credit=c.sources_for_full_credit,
        missing_inputs=missing,
    )
    if value is None:
        text = "Confidence cannot be computed: " + ", ".join(missing) + "."
    else:
        text = (
            f"confidence = {c.dimension_weight:g} x mean dimension confidence "
            f"({_fmt(factors.mean_dimension_confidence)}, over {len(per)} scored dimension(s)) "
            f"+ {c.source_weight:g} x min(1, {n_sources}/{c.sources_for_full_credit:g}) "
            f"({_fmt(factors.source_factor)}) = {value:g}; abstains below {c.min_confidence:g}. "
            "This measures how reliable the inputs are, not how good the idea is."
        )
        if len(per) < len(DIMENSIONS):
            text += f" Only {len(per)} of {len(DIMENSIONS)} dimensions were scored."
    return ConfidenceResult(
        value=value,
        threshold=c.min_confidence,
        sufficient=sufficient,
        factors=factors,
        explanation=text,
    )


# ------------------------------------------------------------------ gates


def _gate(
    name: str,
    status: str,
    reason: str,
    evidence_ids: list[str],
    details: dict[str, Any],
) -> GateResult:
    return GateResult.model_construct(
        gate=name,  # type: ignore[arg-type]
        order=GATE_ORDER.index(name) + 1,
        status=status,  # type: ignore[arg-type]
        passed=status == "pass",
        decisive=False,
        verdict_if_failed="INSUFFICIENT_EVIDENCE" if name == "evidence" else "NO-GO",
        reason=reason,
        evidence_ids=evidence_ids,
        details=details,
    )


def evaluate_gates(inp: VerdictRequest, eff: Scores, cfg: VerdictConfig) -> list[GateResult]:
    """Evaluate all four gates in the mandatory order. Missing gate inputs give `unknown`."""
    out: list[GateResult] = []
    det: dict[str, Any]

    # 1. evidence
    g = cfg.evidence_gate
    ev = inp.evidence
    if ev is None:
        out.append(_gate("evidence", "unknown", "Evidence information was not provided.", [], {}))
    else:
        det = {
            "n_sources": ev.n_sources,
            "n_platforms": ev.n_platforms,
            "required_sources": g.min_sources,
            "required_platforms": g.min_platforms,
        }
        problems = []
        if ev.n_sources < g.min_sources:
            problems.append(f"{ev.n_sources} independent source(s), need at least {g.min_sources}")
        if ev.n_platforms < g.min_platforms:
            problems.append(f"{ev.n_platforms} platform(s), need at least {g.min_platforms}")
        if g.require_evidence_ids and not ev.evidence_ids:
            problems.append("no evidence ids were cited")
        if problems:
            out.append(
                _gate(
                    "evidence",
                    "fail",
                    "Not enough evidence: " + "; ".join(problems) + ".",
                    list(ev.evidence_ids),
                    det,
                )
            )
        else:
            out.append(
                _gate(
                    "evidence",
                    "pass",
                    f"{ev.n_sources} sources on {ev.n_platforms} platforms.",
                    list(ev.evidence_ids),
                    det,
                )
            )

    # 2. feasibility (hours)
    fe = inp.feasibility
    fs = eff["feasibility"]
    dim_ids = list(fs.evidence_ids) if fs else []
    if fe is None:
        out.append(
            _gate(
                "feasibility",
                "unknown",
                "Estimated effort and available hours were not provided.",
                dim_ids,
                {},
            )
        )
    else:
        limit = fe.available_hours * cfg.feasibility_gate.hours_fit_ratio
        det = {
            "estimated_hours": fe.estimated_hours,
            "available_hours": fe.available_hours,
            "hours_fit_ratio": cfg.feasibility_gate.hours_fit_ratio,
            "usable_hours": limit,
        }
        ids = _uniq(fe.evidence_ids, dim_ids)
        if fe.estimated_hours <= limit + EPS:
            out.append(
                _gate(
                    "feasibility",
                    "pass",
                    f"Estimated {fe.estimated_hours:g} h fits within {limit:g} usable h.",
                    ids,
                    det,
                )
            )
        else:
            gap = fe.estimated_hours - limit
            det["hours_gap"] = gap
            out.append(
                _gate(
                    "feasibility",
                    "fail",
                    f"Too big for this student: estimated {fe.estimated_hours:g} h vs "
                    f"{limit:g} usable h (gap {gap:g} h).",
                    ids,
                    det,
                )
            )

    # 3. risk
    rb = inp.risk_blockers
    rs = eff["risk"]
    rids = list(rs.evidence_ids) if rs else []
    if rb is None:
        out.append(_gate("risk", "unknown", "Risk blockers were not provided.", rids, {}))
    elif rb:
        names = [b.description for b in rb]
        out.append(
            _gate(
                "risk",
                "fail",
                "Legal/safety blocker(s): " + "; ".join(names) + ".",
                _uniq(*[b.evidence_ids for b in rb], rids),
                {"blockers": names},
            )
        )
    else:
        out.append(
            _gate("risk", "pass", "No legal or safety blocker reported.", rids, {"blockers": []})
        )

    # 4. duplicate
    dup = inp.duplicates
    ds = eff["differentiation"]
    min_diff = cfg.duplicate_gate.min_differentiation_to_override
    if dup is None:
        out.append(_gate("duplicate", "unknown", "Duplicate information was not provided.", [], {}))
    elif not dup:
        out.append(
            _gate(
                "duplicate",
                "pass",
                "No existing product with the same core features.",
                [],
                {"products": []},
            )
        )
    else:
        names = [d.product for d in dup]
        ids = _uniq(*[d.evidence_ids for d in dup], list(ds.evidence_ids) if ds else [])
        det = {
            "products": names,
            "min_differentiation_to_override": min_diff,
            "differentiation": ds.score if ds else None,
        }
        if ds is None:
            out.append(
                _gate(
                    "duplicate",
                    "unknown",
                    "Same-feature product(s) found (" + ", ".join(names) + ") but the "
                    "Differentiation score is missing, so the override cannot be judged.",
                    ids,
                    det,
                )
            )
        elif ds.score >= min_diff:
            det["override_applied"] = True
            out.append(
                _gate(
                    "duplicate",
                    "pass",
                    f"Same-feature product(s) exist ({', '.join(names)}) but "
                    f"Differentiation {ds.score:g} >= {min_diff:g}.",
                    ids,
                    det,
                )
            )
        else:
            out.append(
                _gate(
                    "duplicate",
                    "fail",
                    f"Existing product(s) with the same core features: {', '.join(names)}; "
                    f"Differentiation {ds.score:g} < {min_diff:g}.",
                    ids,
                    det,
                )
            )
    return out


# ------------------------------------------------------------------ core decision


@dataclass
class Core:
    verdict: Verdict
    reasons: list[str]
    gates: list[GateResult]
    decisive: GateResult | None
    score: float | None
    confidence: ConfidenceResult
    statuses: dict[str, DimensionStatus]
    eff: Scores
    weakest: str | None
    floor_breaches: list[str]


def _core(
    inp: VerdictRequest, cfg: VerdictConfig, weights: dict[str, float], scores: Scores
) -> Core:
    eff, statuses = effective_scores(scores, cfg)
    gates = evaluate_gates(inp, eff, cfg)
    conf = compute_confidence(eff, inp.evidence, cfg)
    decisive = next((g for g in gates if g.status != "pass"), None)
    if decisive is not None:
        decisive.decisive = True

    complete = all(eff[d] is not None for d in DIMENSIONS)
    score: float | None = None
    weakest: str | None = None
    breaches: list[str] = []
    if complete:
        vals = {d: s.score for d, s in eff.items() if s is not None}
        score = _r(weighted_score(vals, weights), cfg)
        weakest = min(DIMENSIONS, key=lambda d: vals[d])
        breaches = [
            d
            for d in DIMENSIONS
            if cfg.floors.get(d) is not None and vals[d] < (cfg.floors[d] or 0.0)
        ]

    t = cfg.thresholds
    reasons: list[str] = []
    verdict: Verdict
    if decisive is not None:
        verdict = (
            "INSUFFICIENT_EVIDENCE" if decisive.status == "unknown" else decisive.verdict_if_failed
        )
        reasons.append(f"{decisive.gate.capitalize()} gate {decisive.status}: {decisive.reason}")
        if score is not None and score >= t.t_go:
            reasons.append(
                f"A gate decides regardless of score (weighted score {score:g} >= "
                f"T_go {t.t_go:g})."
            )
    elif not complete:
        verdict = "INSUFFICIENT_EVIDENCE"
        gone = [f"{d} ({statuses[d]})" for d in DIMENSIONS if eff[d] is None]
        reasons.append("Scores missing or abstained, not treated as zero: " + ", ".join(gone) + ".")
    elif conf.value is None or conf.value < cfg.confidence.min_confidence:
        verdict = "INSUFFICIENT_EVIDENCE"
        reasons.append(
            f"Confidence {_fmt(conf.value)} is below the minimum "
            f"{cfg.confidence.min_confidence:g}; the engine abstains."
        )
    else:
        assert score is not None and weakest is not None
        if score >= t.t_go and not breaches:
            verdict = "GO"
            reasons.append(
                f"Weighted score {score:g} >= T_go {t.t_go:g} and no dimension is "
                "below its floor."
            )
        elif score >= t.t_no:
            verdict = "PIVOT"
            if breaches:
                reasons.append(
                    "Floor breached: "
                    + ", ".join(
                        f"{d} {eff[d].score:g} < {cfg.floors[d]:g}"  # type: ignore[union-attr]
                        for d in breaches
                    )
                    + "."
                )
            if score < t.t_go:
                reasons.append(
                    f"Weighted score {score:g} is between T_no {t.t_no:g} and " f"T_go {t.t_go:g}."
                )
            reasons.append(f"Weakest dimension: {weakest}.")
        else:
            verdict = "NO-GO"
            reasons.append(f"Weighted score {score:g} is below T_no {t.t_no:g}.")
    return Core(verdict, reasons, gates, decisive, score, conf, statuses, eff, weakest, breaches)


# ------------------------------------------------------------------ sensitivity


def perturb_weights(weights: Mapping[str, float], dim: str, rel: float) -> dict[str, float] | None:
    """Move one weight by `rel` (e.g. +0.2) and share the difference over the others pro rata."""
    total = math.fsum(weights.values())
    old = weights[dim]
    rest = total - old
    if old <= 0 or rest <= 0:
        return None
    new = min(total, max(0.0, old * (1 + rel)))
    factor = (total - new) / rest
    return {d: (new if d == dim else w * factor) for d, w in weights.items()}


def _with_score(scores: Scores, dim: str, value: float) -> Scores:
    old = scores[dim]
    assert old is not None
    out = dict(scores)
    out[dim] = ScoreInput.model_construct(
        score=value, confidence=old.confidence, evidence_ids=list(old.evidence_ids)
    )
    return out


def run_sensitivity(
    inp: VerdictRequest, cfg: VerdictConfig, weights: dict[str, float], scores: Scores, base: Core
) -> SensitivityResult | None:
    """Re-run the full decision with each weight +/-delta and the target score +/-delta.

    Returns None when not all six scores are usable (nothing meaningful to perturb).
    """
    if base.score is None:
        return None
    sc = cfg.sensitivity
    runs: list[SensitivityRun] = []
    skipped: list[str] = []

    def add(kind: str, dim: str, direction: str, old: float, new: float, core: Core) -> None:
        runs.append(
            SensitivityRun(
                kind=kind,
                dimension=dim,
                direction=direction,
                old_value=round(old, 4),
                new_value=round(new, 4),
                weighted_score=core.score,
                verdict=core.verdict,
                flipped=core.verdict != base.verdict,
            )
        )

    for dim in DIMENSIONS:
        for direction, sign in (("up", 1), ("down", -1)):
            nw = perturb_weights(weights, dim, sign * sc.weight_delta)
            if nw is None:
                skipped.append(f"{dim} weight {direction}: weight is 0 or the only non-zero weight")
                continue
            add("weight", dim, direction, weights[dim], nw[dim], _core(inp, cfg, nw, scores))

    eff = base.eff
    if sc.score_target == "weakest":
        target = base.weakest
    else:
        target = min(DIMENSIONS, key=lambda d: eff[d].confidence)  # type: ignore[union-attr]
    assert target is not None and eff[target] is not None
    cur = eff[target].score  # type: ignore[union-attr]
    for direction, sign in (("up", 1), ("down", -1)):
        new = cur + sign * sc.score_delta
        if new < -EPS or new > MAX_SCORE + EPS:
            skipped.append(f"{target} score {direction}: {_fmt(new)} is outside 0..{MAX_SCORE:g}")
            continue
        add(
            "score",
            target,
            direction,
            cur,
            new,
            _core(inp, cfg, weights, _with_score(scores, target, new)),
        )

    flipped = [r for r in runs if r.flipped]
    status: Stability = "STABLE" if len(flipped) <= sc.max_flips_for_stable else "BORDERLINE"
    pct = f"{sc.weight_delta * 100:g}%"
    if not flipped:
        lo = min(r.weighted_score for r in runs if r.weighted_score is not None)
        hi = max(r.weighted_score for r in runs if r.weighted_score is not None)
        text = (
            f"STABLE: none of the {len(runs)} runs changed the verdict {base.verdict}. "
            f"Each weight was moved by +/-{pct} and the {sc.score_target} score ({target}) by "
            f"+/-{sc.score_delta:g}; weighted score stayed between {lo:g} and {hi:g}."
        )
    else:

        def describe(r: SensitivityRun) -> str:
            what = (
                f"{r.dimension} weight {'+' if r.direction == 'up' else '-'}{pct}"
                if r.kind == "weight"
                else f"{r.dimension} score {_fmt(r.old_value)}->{_fmt(r.new_value)}"
            )
            return f"{what} -> {r.verdict} ({_fmt(r.weighted_score)})"

        shown = "; ".join(describe(r) for r in flipped[:5])
        more = f"; and {len(flipped) - 5} more" if len(flipped) > 5 else ""
        text = (
            f"BORDERLINE: {len(flipped)} of {len(runs)} runs changed the verdict "
            f"{base.verdict} (baseline score {_fmt(base.score)}, T_go {cfg.thresholds.t_go:g}, "
            f"T_no {cfg.thresholds.t_no:g}). Flips: {shown}{more}."
        )
        if len(flipped) <= sc.max_flips_for_stable:
            text = text.replace("BORDERLINE", "STABLE (within allowed flips)", 1)
    return SensitivityResult(
        status=status,
        baseline_score=base.score,
        baseline_verdict=base.verdict,
        runs=len(runs),
        flipped=len(flipped),
        results=runs,
        skipped=skipped,
        explanation=text,
    )


# ------------------------------------------------------------------ what would make GO


def _targets(score: float, step: float) -> list[float]:
    out: list[float] = []
    k = 1
    while round(score + k * step, 6) < MAX_SCORE - EPS:
        out.append(round(score + k * step, 6))
        k += 1
    if MAX_SCORE - score > EPS:
        out.append(MAX_SCORE)
    return out


def _option(
    inp: VerdictRequest,
    cfg: VerdictConfig,
    weights: dict[str, float],
    scores: Scores,
    changes: dict[str, float],
    base_scores: dict[str, float],
) -> WhatIfOption:
    new_scores = dict(scores)
    for d, v in changes.items():
        new_scores = _with_score(new_scores, d, v)
    core = _core(inp, cfg, weights, new_scores)
    sens = run_sensitivity(inp, cfg, weights, new_scores, core)
    dc = [
        DimensionChange(
            dimension=d,
            from_score=base_scores[d],
            to_score=v,
            increase=round(v - base_scores[d], 6),
        )
        for d, v in changes.items()
    ]
    text = "; ".join(
        f"Raise {c.dimension} from {_fmt(c.from_score)} to {_fmt(c.to_score)}" for c in dc
    )
    return WhatIfOption(
        change=text,
        changes=dc,
        total_increase=round(sum(c.increase for c in dc), 6),
        new_score=core.score,
        new_verdict=core.verdict,
        new_stability=sens.status if sens else None,
    )


def _suggest(
    inp: VerdictRequest,
    cfg: VerdictConfig,
    weights: dict[str, float],
    scores: Scores,
    base: Core,
    base_sens: SensitivityResult | None,
    require_stable: bool | None,
) -> WhatWouldMakeGo:
    """Smallest total score increase (grid `what_if.step`, <= max_changed_dimensions dims) to GO."""
    wc = cfg.what_if
    if require_stable is None:
        need_stable = (
            base.verdict == "GO" and base_sens is not None and base_sens.status == "BORDERLINE"
        )
    else:
        need_stable = require_stable
    target = "STABLE_GO" if need_stable else "GO"

    if base.verdict == "GO" and (not need_stable or (base_sens and base_sens.status == "STABLE")):
        return WhatWouldMakeGo(
            achievable=True,
            already_satisfied=True,
            target=target,
            options=[],
            blockers=[],
            explanation="The verdict is already " + ("a stable GO." if need_stable else "GO."),
        )

    # Upper bound: every scored dimension at 5. If that is not GO, scores cannot fix it.
    best_scores = dict(scores)
    for d in DIMENSIONS:
        if base.eff[d] is not None:
            best_scores = _with_score(best_scores, d, MAX_SCORE)
    best = _core(inp, cfg, weights, best_scores)
    if best.verdict != "GO":
        blockers = [r for r in best.reasons]
        return WhatWouldMakeGo(
            achievable=False,
            already_satisfied=False,
            target=target,
            options=[],
            blockers=blockers,
            explanation=(
                "GO cannot be reached by improving scores: even with every scored "
                f"dimension at {MAX_SCORE:g} the verdict is {best.verdict}. "
                "Scores cannot fix this; the inputs behind it must change."
            ),
        )

    cur = {d: s.score for d, s in base.eff.items() if s is not None}
    improvable = [d for d in DIMENSIONS if d in cur and cur[d] < MAX_SCORE - EPS]
    grid = {d: _targets(cur[d], wc.step) for d in improvable}

    def ok(changes: dict[str, float]) -> bool:
        ns = scores
        for d, v in changes.items():
            ns = _with_score(ns, d, v)
        core = _core(inp, cfg, weights, ns)
        if core.verdict != "GO":
            return False
        if need_stable:
            sens = run_sensitivity(inp, cfg, weights, ns, core)
            return sens is not None and sens.status == "STABLE"
        return True

    def rank(changes: dict[str, float]) -> tuple[float, int, int, tuple[int, ...]]:
        cost = round(sum(v - cur[d] for d, v in changes.items()), 6)
        has_weakest = 0 if base.weakest in changes else 1
        return cost, len(changes), has_weakest, tuple(DIMENSIONS.index(d) for d in changes)

    cands: list[dict[str, float]] = []
    for size in range(1, wc.max_changed_dimensions + 1):
        for combo in itertools.combinations(improvable, size):
            for vals in itertools.product(*(grid[d] for d in combo)):
                cands.append(dict(zip(combo, vals, strict=True)))
    cands.sort(key=lambda c: (rank(c), tuple(c.values())))

    found = next((c for c in cands if ok(c)), None)
    if found is None:
        return WhatWouldMakeGo(
            achievable=False,
            already_satisfied=False,
            target=target,
            options=[],
            blockers=[],
            explanation=(
                f"No combination of up to {wc.max_changed_dimensions} dimension(s) in steps "
                f"of {wc.step:g} reaches {target.replace('_', ' ')}. GO is reachable only "
                "with larger or more changes (see config what_if)."
            ),
        )

    picks: list[dict[str, float]] = [found]
    singles: list[dict[str, float]] = []
    for d in improvable:
        s = next(({d: v} for v in grid[d] if ok({d: v})), None)
        if s is not None and s != found:
            singles.append(s)
    singles.sort(key=lambda c: (rank(c), tuple(c.values())))
    picks += singles
    picks = picks[: wc.max_options]
    options = [_option(inp, cfg, weights, scores, c, cur) for c in picks]
    first = options[0]
    return WhatWouldMakeGo(
        achievable=True,
        already_satisfied=False,
        target=target,
        options=options,
        blockers=[],
        explanation=(
            f"Smallest change found for {target.replace('_', ' ')}: {first.change} "
            f"(+{first.total_increase:g} point(s) in total, "
            f"weighted score {_fmt(first.new_score)}). "
            f"Search: scores only increase, steps of {wc.step:g}, at most "
            f"{wc.max_changed_dimensions} dimension(s), maximum {MAX_SCORE:g}; "
            "gates and floors are "
            "re-checked for every candidate. These are hypothetical: applying one means re-running "
            "the scorers and the engine."
        ),
    )


# ------------------------------------------------------------------ public API


def _evidence_refs(inp: VerdictRequest, core: Core) -> list[EvidenceReference]:
    used: dict[str, list[str]] = {}

    def add(ids: list[str], who: str) -> None:
        for i in ids:
            if who not in used.setdefault(i, []):
                used[i].append(who)

    for g in core.gates:
        add(g.evidence_ids, f"gate:{g.gate}")
    for d in DIMENSIONS:
        s = core.eff[d] if core.eff[d] is not None else inp.scores.as_dict()[d]
        if s is not None:
            add(list(s.evidence_ids), f"dimension:{d}")
    return [EvidenceReference(evidence_id=i, used_by=u) for i, u in used.items()]


def _dimension_results(
    cfg: VerdictConfig, weights: dict[str, float], scores: Scores, core: Core
) -> list[DimensionResult]:
    out = []
    for d in DIMENSIONS:
        s = scores[d]
        st = core.statuses[d]
        out.append(
            DimensionResult(
                dimension=d,
                label=DIMENSION_LABELS[d],
                status=st,
                score=s.score if s else None,
                confidence=s.confidence if s else None,
                evidence_ids=list(s.evidence_ids) if s else [],
                weight=weights[d],
                weighted_contribution=(
                    round(weights[d] * s.score / MAX_SCORE, 4) if s and st == "scored" else None
                ),
            )
        )
    return out


def _explanation(core: Core, sens: SensitivityResult | None) -> str:
    parts = [f"Verdict {core.verdict}."] + core.reasons
    parts.append(core.confidence.explanation)
    if sens is not None:
        parts.append(sens.explanation)
    else:
        parts.append("Sensitivity was not run because not all six dimension scores are usable.")
    return " ".join(parts)


def evaluate(inp: VerdictRequest, cfg: VerdictConfig) -> VerdictResponse:
    """Compute the full verdict for a request."""
    weights, wsource = resolve_weights(inp.goal, inp.weights, cfg)
    scores = inp.scores.as_dict()
    core = _core(inp, cfg, weights, scores)
    sens = run_sensitivity(inp, cfg, weights, scores, core)
    suggestion = (
        _suggest(inp, cfg, weights, scores, core, sens, None) if inp.include_suggestions else None
    )
    return VerdictResponse(
        idea_id=inp.idea_id,
        version=inp.version,
        run_id=inp.run_id,
        verdict=core.verdict,
        weighted_score=core.score,
        scores=_dimension_results(cfg, weights, scores, core),
        weakest_dimension=core.weakest,
        floor_breaches=core.floor_breaches,
        gates=core.gates,
        gate_summary={g.gate: g.status for g in core.gates},
        decisive_gate=core.decisive.gate if core.decisive else None,
        confidence=core.confidence,
        stability=sens.status if sens else None,
        sensitivity=sens,
        evidence_references=_evidence_refs(inp, core),
        goal=inp.goal,
        weights=weights,
        weights_source=wsource,
        thresholds={"T_go": cfg.thresholds.t_go, "T_no": cfg.thresholds.t_no},
        floors=dict(cfg.floors),
        config_version=cfg.config_version,
        engine_version=ENGINE_VERSION,
        reasons=core.reasons,
        explanation=_explanation(core, sens),
        what_would_make_go=suggestion,
    )


def what_would_make_go(
    inp: VerdictRequest, cfg: VerdictConfig, require_stable: bool | None = None
) -> WhatWouldMakeGo:
    """Smallest score improvement that reaches GO (or a stable GO), respecting gates and floors."""
    weights, _ = resolve_weights(inp.goal, inp.weights, cfg)
    scores = inp.scores.as_dict()
    core = _core(inp, cfg, weights, scores)
    sens = run_sensitivity(inp, cfg, weights, scores, core)
    return _suggest(inp, cfg, weights, scores, core, sens, require_stable)


def apply_changes(inp: VerdictRequest, changes: Mapping[Any, ScoreChange]) -> VerdictRequest:
    """Return a copy of `inp` with the proposed score changes applied."""
    scores = inp.scores.as_dict()
    for dim, ch in changes.items():
        if dim not in DIMENSIONS:
            raise VerdictInputError(f"unknown dimension '{dim}'")
        old = scores[dim]
        conf = ch.confidence
        ids = ch.evidence_ids
        if conf is None:
            if old is None:
                raise VerdictInputError(
                    f"'{dim}' has no score yet; supply 'confidence' (and evidence_ids) "
                    "with the change"
                )
            conf = old.confidence
        if ids is None:
            ids = list(old.evidence_ids) if old else []
        scores[dim] = ScoreInput(score=ch.score, confidence=conf, evidence_ids=ids)
    return inp.model_copy(update={"scores": ScoresInput(**scores)})


def what_if(req: WhatIfRequest, cfg: VerdictConfig) -> WhatIfResponse:
    """Apply proposed score changes, re-run gates/score/verdict and explain the difference."""
    inp = req.verdict_input
    original = evaluate(inp, cfg)
    new_inp = apply_changes(inp, req.changes)
    modified = evaluate(new_inp, cfg)

    old_scores = inp.scores.as_dict()
    applied = []
    for d in DIMENSIONS:
        if d in req.changes:
            old = old_scores[d]
            before = old.score if old else float("nan")
            after = req.changes[d].score  # type: ignore[index]
            applied.append(
                DimensionChange(
                    dimension=d,
                    from_score=before,
                    to_score=after,
                    increase=round(after - before, 6),
                )
            )

    suggestion = None
    if not req.changes:
        suggestion = what_would_make_go(inp, cfg, req.require_stable)

    parts = []
    if applied:
        parts.append(
            "Changes: "
            + "; ".join(
                f"{c.dimension} {_fmt(None if math.isnan(c.from_score) else c.from_score)} -> "
                f"{_fmt(c.to_score)}"
                for c in applied
            )
            + "."
        )
    else:
        parts.append("No score changes were proposed.")
    parts.append(
        f"Weighted score {_fmt(original.weighted_score)} -> "
        f"{_fmt(modified.weighted_score)}; verdict {original.verdict} -> {modified.verdict}"
        + (" (unchanged)." if original.verdict == modified.verdict else ".")
    )
    if original.stability != modified.stability:
        parts.append(f"Stability {original.stability} -> {modified.stability}.")
    for og, mg in zip(original.gates, modified.gates, strict=True):
        if og.status != mg.status:
            parts.append(f"{mg.gate.capitalize()} gate {og.status} -> {mg.status}.")
    reaches = modified.verdict == "GO"
    if not reaches and modified.decisive_gate:
        dg = next(g for g in modified.gates if g.gate == modified.decisive_gate)
        parts.append(f"GO is not reached: the {dg.gate} gate is still {dg.status} ({dg.reason})")
    elif not reaches:
        parts.append("GO is not reached: " + " ".join(modified.reasons))
    if suggestion is not None:
        parts.append(suggestion.explanation)

    return WhatIfResponse(
        original_verdict=original.verdict,
        original_weighted_score=original.weighted_score,
        original_stability=original.stability,
        changes_applied=applied,
        modified_scores=modified.scores,
        modified_weighted_score=modified.weighted_score,
        modified_gates=modified.gates,
        new_verdict=modified.verdict,
        new_stability=modified.stability,
        verdict_changed=original.verdict != modified.verdict,
        reaches_go=reaches,
        modified=modified,
        suggestion=suggestion,
        config_version=cfg.config_version,
        explanation=" ".join(parts),
    )
