import itertools

import pytest
from pydantic import ValidationError

from src.engine import (
    evaluate,
    perturb_weights,
    resolve_weights,
    weighted_score,
    what_if,
    what_would_make_go,
)
from src.models import VerdictInputError, VerdictRequest, WhatIfRequest

from .conftest import DIMS, WORKED, make_request, req


def run(cfg, **kw):
    return evaluate(req(**kw), cfg)


def all_same(v):
    return {d: v for d in DIMS}


# ---------------------------------------------------------------- verdicts


def test_go_verdict_stable(cfg):
    r = run(cfg, scores=all_same(4.0))
    assert r.verdict == "GO" and r.weighted_score == 80.0
    assert r.stability == "STABLE" and r.sensitivity.flipped == 0
    assert all(g.status == "pass" for g in r.gates)


def test_nogo_low_score(cfg):
    r = run(cfg, scores=all_same(1.0))
    assert r.verdict == "NO-GO" and r.weighted_score == 20.0


def test_pivot_between_thresholds_names_weakest(cfg):
    r = run(cfg, scores={**all_same(3.0), "competition": 2.5})
    assert r.verdict == "PIVOT" and r.weakest_dimension == "competition"


def test_threshold_edges(cfg):
    # all scores 3.5 -> 70.0 exactly = T_go -> GO ; all 2.5 -> 50.0 = T_no -> PIVOT
    assert run(cfg, scores=all_same(3.5)).verdict == "GO"
    assert run(cfg, scores=all_same(2.5)).verdict == "PIVOT"
    assert run(cfg, scores=all_same(2.0)).verdict == "NO-GO"


def test_floor_breach_gives_pivot_despite_high_score(cfg):
    r = run(cfg, scores={**all_same(5.0), "risk": 1.0})
    assert r.weighted_score >= 70 and r.verdict == "PIVOT"
    assert r.floor_breaches == ["risk"] and r.weakest_dimension == "risk"


def test_learning_has_no_floor(cfg):
    r = run(cfg, scores={**all_same(5.0), "learning": 0.0})
    assert r.floor_breaches == [] and r.verdict == "GO"


def test_floor_breach_below_t_no_is_nogo(cfg):
    r = run(cfg, scores={**all_same(1.0)})
    assert r.verdict == "NO-GO" and len(r.floor_breaches) == 5


# ---------------------------------------------------------------- gates

GATE_CASES = [
    (
        "evidence",
        {"evidence": {"n_sources": 2, "n_platforms": 2, "evidence_ids": ["a"]}},
        "INSUFFICIENT_EVIDENCE",
    ),
    (
        "evidence",
        {"evidence": {"n_sources": 5, "n_platforms": 1, "evidence_ids": ["a"]}},
        "INSUFFICIENT_EVIDENCE",
    ),
    (
        "evidence",
        {"evidence": {"n_sources": 5, "n_platforms": 2, "evidence_ids": []}},
        "INSUFFICIENT_EVIDENCE",
    ),
    ("feasibility", {"feasibility": {"estimated_hours": 120, "available_hours": 100}}, "NO-GO"),
    (
        "risk",
        {"risk_blockers": [{"description": "Stores minors' data", "evidence_ids": ["r1"]}]},
        "NO-GO",
    ),
    ("duplicate", {"duplicates": [{"product": "CloneApp", "evidence_ids": ["d1"]}]}, "NO-GO"),
]


@pytest.mark.parametrize(("gate", "over", "expected"), GATE_CASES)
def test_each_gate_failure_blocks_go_even_with_great_score(cfg, gate, over, expected):
    scores = {**all_same(5.0), "differentiation": 2.0}
    r = run(cfg, scores=scores, **over)
    assert r.weighted_score >= 70
    assert r.verdict == expected and r.decisive_gate == gate
    g = next(x for x in r.gates if x.gate == gate)
    assert g.status == "fail" and g.decisive and g.reason


def test_feasibility_gate_states_hours_gap(cfg):
    r = run(cfg, feasibility={"estimated_hours": 120, "available_hours": 100})
    g = r.gates[1]
    assert g.details["hours_gap"] == 20 and "20" in g.reason


def test_risk_gate_names_blocker_and_evidence(cfg):
    r = run(cfg, risk_blockers=[{"description": "Violates platform ToS", "evidence_ids": ["r9"]}])
    g = r.gates[2]
    assert "Violates platform ToS" in g.reason and "r9" in g.evidence_ids


def test_duplicate_gate_names_product(cfg):
    r = run(
        cfg,
        scores={**WORKED, "differentiation": 2.5},
        duplicates=[{"product": "CloneApp", "evidence_ids": ["d1"]}],
    )
    assert (
        r.verdict == "NO-GO" and "CloneApp" in r.gates[3].reason and "d1" in r.gates[3].evidence_ids
    )


def test_duplicate_override_with_differentiation_3(cfg):
    r = run(cfg, duplicates=[{"product": "CloneApp"}])  # differentiation 3.0
    assert r.gates[3].status == "pass" and r.gates[3].details["override_applied"] is True


def test_gate_order_and_first_failure_decides(cfg):
    bad = {
        "evidence": {"n_sources": 1, "n_platforms": 1, "evidence_ids": ["a"]},
        "feasibility": {"estimated_hours": 999, "available_hours": 1},
        "risk_blockers": [{"description": "x"}],
        "duplicates": [{"product": "P"}],
    }
    sc = {**WORKED, "differentiation": 1.0}
    r = run(cfg, scores=sc, **bad)
    assert [g.gate for g in r.gates] == ["evidence", "feasibility", "risk", "duplicate"]
    assert [g.order for g in r.gates] == [1, 2, 3, 4]
    assert r.decisive_gate == "evidence" and r.verdict == "INSUFFICIENT_EVIDENCE"
    assert [g.decisive for g in r.gates] == [True, False, False, False]
    assert all(g.status == "fail" for g in r.gates)
    del bad["evidence"]
    assert run(cfg, scores=sc, **bad).decisive_gate == "feasibility"
    del bad["feasibility"]
    assert run(cfg, scores=sc, **bad).decisive_gate == "risk"
    del bad["risk_blockers"]
    r = run(cfg, scores=sc, **bad)
    assert r.decisive_gate == "duplicate" and r.verdict == "NO-GO"


@pytest.mark.parametrize("missing", ["evidence", "feasibility", "risk_blockers", "duplicates"])
def test_missing_gate_input_is_unknown_not_pass(cfg, missing):
    body = make_request()
    body[missing] = None
    r = evaluate(VerdictRequest.model_validate(body), cfg)
    assert r.verdict == "INSUFFICIENT_EVIDENCE"
    assert (
        r.gate_summary[{"risk_blockers": "risk", "duplicates": "duplicate"}.get(missing, missing)]
        == "unknown"
    )


# ---------------------------------------------------------------- scores


def test_missing_score_is_insufficient_not_zero(cfg):
    r = run(cfg, scores={**WORKED, "demand_pain": None})
    assert r.verdict == "INSUFFICIENT_EVIDENCE" and r.weighted_score is None
    assert r.stability is None and r.sensitivity is None
    assert next(s for s in r.scores if s.dimension == "demand_pain").status == "missing"
    assert "demand_pain" in " ".join(r.reasons)
    zero = run(cfg, scores={**WORKED, "demand_pain": 0.0})
    assert zero.verdict != "INSUFFICIENT_EVIDENCE" and zero.weighted_score is not None


def test_score_without_evidence_ids_abstains(cfg):
    body = make_request()
    body["scores"]["risk"]["evidence_ids"] = []
    r = evaluate(VerdictRequest.model_validate(body), cfg)
    assert r.verdict == "INSUFFICIENT_EVIDENCE"
    assert next(s for s in r.scores if s.dimension == "risk").status == "abstained_no_evidence"


@pytest.mark.parametrize("bad", [-0.1, 5.1, float("nan"), float("inf"), "3", True, None])
def test_invalid_score_values_rejected(bad):
    body = make_request()
    body["scores"]["risk"]["score"] = bad
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(body)


def test_invalid_confidence_and_unknown_dimension_rejected():
    body = make_request()
    body["scores"]["risk"]["confidence"] = 1.5
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(body)
    body = make_request()
    body["scores"]["portfolio_value"] = body["scores"]["risk"]
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(body)


def test_platforms_cannot_exceed_sources():
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(
            make_request(evidence={"n_sources": 1, "n_platforms": 3, "evidence_ids": ["a"]})
        )


# ---------------------------------------------------------------- weights & presets


@pytest.mark.parametrize(
    "bad",
    [
        {**dict.fromkeys(DIMS, 10.0)},  # sums to 60
        {**dict.fromkeys(DIMS, 20.0)},  # sums to 120
        {**dict.fromkeys(DIMS[:5], 20.0)},  # missing learning
        {**dict(zip(DIMS, [30, 30, 30, 30, -20, 0], strict=True))},  # negative
        {**dict.fromkeys(DIMS, 100 / 6), "extra": 0.0},  # unknown key
    ],
)
def test_invalid_weights_rejected(bad):
    with pytest.raises(ValidationError):
        VerdictRequest.model_validate(make_request(weights=bad))


def test_goal_required_unknown_goal_and_override(cfg):
    with pytest.raises(VerdictInputError, match="goal"):
        resolve_weights(None, None, cfg)
    with pytest.raises(VerdictInputError, match="unknown goal"):
        resolve_weights("hobby", None, cfg)
    w = dict(zip(DIMS, [20, 20, 20, 20, 10, 10], strict=True))
    weights, src = resolve_weights("portfolio", w, cfg)
    assert weights == w and src == "request_override"


def test_goal_presets_change_the_score(cfg):
    got = {g: run(cfg, goal=g).weighted_score for g in ("startup", "portfolio", "course_project")}
    assert got == {"startup": 64.5, "portfolio": 70.5, "course_project": 73.0}
    assert run(cfg, goal="startup").verdict == "PIVOT"
    for preset in cfg.goal_presets.values():
        assert sum(preset.values()) == 100


def test_weighted_score_formula():
    w = dict(zip(DIMS, [15, 15, 15, 25, 10, 20], strict=True))
    assert weighted_score(WORKED, w) == pytest.approx(70.5)


# ---------------------------------------------------------------- confidence


def test_confidence_formula_and_factors(cfg):
    r = run(cfg)
    assert r.confidence.value == 0.86
    f = r.confidence.factors
    assert f.mean_dimension_confidence == 0.8 and f.source_factor == 1.0 and f.n_sources == 5
    assert "0.86" in r.confidence.explanation


def test_confidence_source_factor_capped_and_scaled(cfg):
    r = run(cfg, evidence={"n_sources": 3, "n_platforms": 2, "evidence_ids": ["a"]}, conf=0.5)
    assert r.confidence.value == round(0.7 * 0.5 + 0.3 * 0.6, 4)
    r = run(cfg, evidence={"n_sources": 50, "n_platforms": 2, "evidence_ids": ["a"]})
    assert r.confidence.factors.source_factor == 1.0


def test_low_confidence_gives_insufficient_evidence(cfg):
    r = run(cfg, scores=all_same(5.0), conf=0.2)
    assert r.confidence.value == 0.44 and r.confidence.sufficient is False
    assert r.verdict == "INSUFFICIENT_EVIDENCE" and r.weighted_score == 100.0


def test_confidence_threshold_is_inclusive_and_independent_of_score(cfg):
    hi = run(cfg, scores=all_same(1.0), conf=0.8)
    lo = run(cfg, scores=all_same(5.0), conf=0.8)
    assert hi.confidence.value == lo.confidence.value
    edge = cfg.model_copy(
        update={"confidence": cfg.confidence.model_copy(update={"min_confidence": 0.86})}
    )
    assert evaluate(req(), edge).confidence.sufficient is True


# ---------------------------------------------------------------- sensitivity


def test_perturb_weights_keeps_total_and_shares_proportionally():
    w = dict(zip(DIMS, [15, 15, 15, 25, 10, 20], strict=True))
    n = perturb_weights(w, "feasibility", -0.2)
    assert n["feasibility"] == 20 and sum(n.values()) == pytest.approx(100)
    assert n["demand_pain"] == pytest.approx(15 * 80 / 75)
    assert perturb_weights({**dict.fromkeys(DIMS, 0.0), "risk": 100.0}, "risk", 0.2) is None


def test_sensitivity_run_count_and_baseline(cfg):
    r = run(cfg)
    s = r.sensitivity
    assert s.runs == 14 and s.baseline_verdict == "GO" and s.baseline_score == 70.5
    assert sum(1 for x in s.results if x.kind == "weight") == 12
    assert s.status == "BORDERLINE" == r.stability and s.flipped == 4
    assert "BORDERLINE" in s.explanation and "feasibility weight -20%" in s.explanation


def test_sensitivity_skips_out_of_bounds_score_moves(cfg):
    s = run(cfg, scores=all_same(5.0)).sensitivity
    assert s.runs == 13 and any("up" in x for x in s.skipped)
    s = run(cfg, scores={**all_same(3.0), "risk": 0.0}).sensitivity
    assert any("risk score down" in x for x in s.skipped)


def test_sensitivity_targets_weakest_score(cfg):
    s = run(cfg).sensitivity
    score_runs = [x for x in s.results if x.kind == "score"]
    assert {x.dimension for x in score_runs} == {"competition"}
    assert sorted(x.new_value for x in score_runs) == [1.0, 3.0]


def test_sensitivity_least_confident_target(cfg):
    c2 = cfg.model_copy(
        update={
            "sensitivity": cfg.sensitivity.model_copy(update={"score_target": "least_confident"})
        }
    )
    body = make_request()
    body["scores"]["learning"]["confidence"] = 0.3
    s = evaluate(VerdictRequest.model_validate(body), c2).sensitivity
    assert {x.dimension for x in s.results if x.kind == "score"} == {"learning"}


def test_sensitivity_recomputes_gates(cfg):
    # duplicate gate passes only through differentiation 3.0, which is the weakest score here.
    sc = {**all_same(4.0), "differentiation": 3.0}
    r = run(cfg, scores=sc, duplicates=[{"product": "P"}])
    assert r.verdict == "GO" and r.stability == "BORDERLINE"
    down = next(x for x in r.sensitivity.results if x.kind == "score" and x.direction == "down")
    assert down.verdict == "NO-GO"


def test_deterministic(cfg):
    assert run(cfg).model_dump() == run(cfg).model_dump()


# ---------------------------------------------------------------- worked example (Sec. 5.4)


def test_worked_example_70_5_to_69_9_to_73_5(cfg):
    """Sec. 5.4: baseline 70.5 GO -> feasibility weight -20% gives ~69.9 PIVOT (card says
    GO, BORDERLINE) -> raising Competition 2.0 -> 3.0 gives 73.5, ~73.1 under the same weight
    change, a stable GO."""
    base = run(cfg)
    assert (base.verdict, base.weighted_score, base.stability) == ("GO", 70.5, "BORDERLINE")
    step2 = next(
        x
        for x in base.sensitivity.results
        if x.kind == "weight" and x.dimension == "feasibility" and x.direction == "down"
    )
    assert round(step2.weighted_score, 1) == 69.9 and step2.verdict == "PIVOT"

    wi = what_if(
        WhatIfRequest.model_validate(
            {"verdict_input": make_request(), "changes": {"competition": {"score": 3.0}}}
        ),
        cfg,
    )
    assert wi.modified_weighted_score == 73.5 and wi.new_verdict == "GO"
    assert wi.new_stability == "STABLE"
    step3 = next(
        x
        for x in wi.modified.sensitivity.results
        if x.kind == "weight" and x.dimension == "feasibility" and x.direction == "down"
    )
    assert round(step3.weighted_score, 1) == 73.1 and step3.verdict == "GO"

    suggestion = what_would_make_go(req(), cfg)
    assert suggestion.target == "STABLE_GO"
    top = suggestion.options[0]
    assert [(c.dimension, c.from_score, c.to_score) for c in top.changes] == [
        ("competition", 2.0, 3.0)
    ]
    assert top.new_score == 73.5 and top.new_stability == "STABLE"


# ---------------------------------------------------------------- what-if


PIVOT_SCORES = dict(zip(DIMS, [3.0, 2.0, 3.0, 4.0, 3.5, 4.5], strict=True))  # portfolio -> 69.0


def test_what_would_make_go_smallest_and_valid(cfg):
    r = run(cfg, scores=PIVOT_SCORES)
    assert r.verdict == "PIVOT" and r.weighted_score == 69.0
    s = what_would_make_go(req(scores=PIVOT_SCORES), cfg)
    assert s.achievable and s.target == "GO"
    best = s.options[0]
    assert best.new_verdict == "GO" and best.total_increase == 0.5
    assert [c.dimension for c in best.changes] == ["competition"]  # ties prefer the weakest
    assert all(o.new_verdict == "GO" for o in s.options)
    assert all(c.to_score <= 5 and c.to_score > c.from_score for o in s.options for c in o.changes)


def test_what_would_make_go_matches_brute_force(cfg):
    base = req(scores=PIVOT_SCORES)
    s = what_would_make_go(base, cfg)
    grid = [
        (d, v) for d in DIMS for v in (PIVOT_SCORES[d] + 0.5 * k for k in range(1, 11)) if v <= 5.0
    ]
    best = None
    for n in (1, 2):
        for combo in itertools.combinations(grid, n):
            if len({d for d, _ in combo}) < n:
                continue
            sc = dict(PIVOT_SCORES)
            sc.update(dict(combo))
            if evaluate(req(scores=sc), cfg).verdict == "GO":
                cost = sum(v - PIVOT_SCORES[d] for d, v in combo)
                best = cost if best is None else min(best, cost)
    assert best == s.options[0].total_increase


def test_what_would_make_go_respects_floor(cfg):
    sc = {**all_same(5.0), "demand_pain": 1.0}
    assert run(cfg, scores=sc).verdict == "PIVOT"
    s = what_would_make_go(req(scores=sc), cfg)
    assert s.achievable
    ch = s.options[0].changes
    assert [c.dimension for c in ch] == ["demand_pain"] and ch[0].to_score >= 1.5
    assert s.options[0].new_verdict == "GO"


def test_what_would_make_go_fixes_duplicate_gate_via_differentiation(cfg):
    kw = {
        "scores": {**all_same(4.0), "differentiation": 2.0}, "duplicates": [{"product": "CloneApp"}]
    }
    assert run(cfg, **kw).verdict == "NO-GO"
    s = what_would_make_go(req(**kw), cfg)
    assert s.achievable
    ch = {c.dimension: c.to_score for c in s.options[0].changes}
    assert ch["differentiation"] >= 3.0 and s.options[0].new_verdict == "GO"


@pytest.mark.parametrize(
    ("gate", "over"),
    [
        ("Evidence", {"evidence": {"n_sources": 1, "n_platforms": 1, "evidence_ids": ["a"]}}),
        ("Feasibility", {"feasibility": {"estimated_hours": 500, "available_hours": 10}}),
        ("Risk", {"risk_blockers": [{"description": "illegal"}]}),
    ],
)
def test_what_would_make_go_impossible_when_gate_fails(cfg, gate, over):
    s = what_would_make_go(req(scores=all_same(3.0), **over), cfg)
    assert not s.achievable and s.options == []
    assert gate in " ".join(s.blockers)


def test_what_would_make_go_impossible_with_missing_score_or_low_confidence(cfg):
    s = what_would_make_go(req(scores={**WORKED, "risk": None}), cfg)
    assert not s.achievable and "risk" in " ".join(s.blockers)
    s = what_would_make_go(req(scores=all_same(3.0), conf=0.2), cfg)
    assert not s.achievable and "Confidence" in " ".join(s.blockers)


def test_what_would_make_go_already_go(cfg):
    s = what_would_make_go(req(scores=all_same(4.0)), cfg)
    assert s.already_satisfied and s.achievable and s.options == []


def test_what_if_never_claims_go_when_gate_fails(cfg):
    body = make_request(
        scores=all_same(3.0), feasibility={"estimated_hours": 500, "available_hours": 10}
    )
    r = what_if(
        WhatIfRequest.model_validate(
            {"verdict_input": body, "changes": {d: {"score": 5.0} for d in DIMS}}
        ),
        cfg,
    )
    assert r.modified_weighted_score == 100.0 and r.new_verdict == "NO-GO" and not r.reaches_go
    assert "feasibility gate" in r.explanation.lower()
    assert r.modified_gates[1].status == "fail"


def test_what_if_changes_and_explanation(cfg):
    r = what_if(
        WhatIfRequest.model_validate(
            {
                "verdict_input": make_request(scores=PIVOT_SCORES),
                "changes": {"competition": {"score": 3.0}},
            }
        ),
        cfg,
    )
    assert r.original_verdict == "PIVOT" and r.new_verdict == "GO" and r.reaches_go
    assert r.verdict_changed and r.modified_weighted_score == 72.0
    assert r.changes_applied[0].increase == 1.0
    assert next(s for s in r.modified_scores if s.dimension == "competition").score == 3.0
    assert "PIVOT -> GO" in r.explanation


def test_what_if_without_changes_returns_suggestion(cfg):
    r = what_if(
        WhatIfRequest.model_validate({"verdict_input": make_request(scores=PIVOT_SCORES)}), cfg
    )
    assert r.suggestion is not None and r.suggestion.achievable
    assert r.new_verdict == r.original_verdict


def test_what_if_missing_dimension_needs_confidence(cfg):
    body = make_request(scores={**WORKED, "risk": None})
    with pytest.raises(VerdictInputError, match="confidence"):
        what_if(
            WhatIfRequest.model_validate(
                {"verdict_input": body, "changes": {"risk": {"score": 3.0}}}
            ),
            cfg,
        )
    r = what_if(
        WhatIfRequest.model_validate(
            {
                "verdict_input": body,
                "changes": {"risk": {"score": 3.5, "confidence": 0.8, "evidence_ids": ["x"]}},
            }
        ),
        cfg,
    )
    assert r.original_verdict == "INSUFFICIENT_EVIDENCE" and r.new_verdict == "GO"


def test_what_if_rejects_unknown_dimension_and_bad_score():
    for ch in ({"nope": {"score": 3}}, {"risk": {"score": 9}}):
        with pytest.raises(ValidationError):
            WhatIfRequest.model_validate({"verdict_input": make_request(), "changes": ch})
