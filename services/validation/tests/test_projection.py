import pytest

from src.models import ScoreResult
from src.projection import to_m11_scores
from src.scorers import DIMENSIONS, run_scorers

# Field names of the M11 Verdict Engine contract (services/verdict, ScoreInput / ScoresInput).
M11_SCORE_FIELDS = {"score", "confidence", "evidence_ids"}
M11_DIMENSIONS = {
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
}


def scored(dimension, score, ids=("EV-001",), confidence=0.75):
    return ScoreResult(
        dimension=dimension,
        score=score,
        confidence=confidence,
        evidence_ids=list(ids),
        reasoning="Supported.",
    )


def abstained(dimension):
    return ScoreResult(
        dimension=dimension, confidence=0.0, reasoning="No evidence.", abstained=True
    )


def test_projection_has_exactly_the_m11_dimension_keys():
    assert set(to_m11_scores([])) == M11_DIMENSIONS


def test_scored_result_projects_to_exact_m11_fields():
    projected = to_m11_scores([scored("competition", 3.5, ids=("A#1", "B#2"))])
    assert set(projected["competition"]) == M11_SCORE_FIELDS
    assert projected["competition"] == {
        "score": 3.5,
        "confidence": 0.75,
        "evidence_ids": ["A#1", "B#2"],
    }


def test_zero_score_is_projected_not_dropped():
    projected = to_m11_scores([scored("risk", 0)])
    assert projected["risk"] == {"score": 0.0, "confidence": 0.75, "evidence_ids": ["EV-001"]}


def test_abstention_and_missing_results_project_to_none():
    projected = to_m11_scores([abstained("risk"), scored("demand_pain", 4)])
    assert projected["risk"] is None
    assert projected["feasibility"] is None  # no result supplied: not invented
    assert projected["demand_pain"]["score"] == 4.0


def test_no_evaluator_results_project_to_all_none():
    assert set(to_m11_scores(run_scorers([])).values()) == {None}


def test_projection_does_not_leak_m9_only_metadata():
    projected = to_m11_scores([scored("learning", 2)])
    assert "reasoning" not in projected["learning"]
    assert "limitations" not in projected["learning"]
    assert "abstained" not in projected["learning"]


def test_duplicate_dimension_results_are_rejected():
    with pytest.raises(ValueError, match="Duplicate result"):
        to_m11_scores([scored("risk", 2), scored("risk", 3)])


def test_non_score_result_is_rejected():
    with pytest.raises(TypeError):
        to_m11_scores([{"dimension": "risk", "score": 3}])


def test_full_run_projects_all_six_dimensions():
    results = [scored(d, 3, ids=("PROFILE-001",) if d == "learning" else ("EV-001",)) for d in DIMENSIONS]
    projected = to_m11_scores(results)
    assert all(projected[d]["score"] == 3.0 for d in DIMENSIONS)
