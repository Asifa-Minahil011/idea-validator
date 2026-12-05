import pytest
from pydantic import ValidationError

from src.models import ScoreResult
from src.scorers import DIMENSIONS

SIX = [
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]


def scored(score, dimension="demand_pain", evidence_ids=("EV-001",)):
    return ScoreResult(
        dimension=dimension,
        score=score,
        confidence=0.8,
        evidence_ids=list(evidence_ids),
        reasoning="Supported by the supplied evidence.",
    )


def test_dimensions_are_exactly_the_six_m11_names_in_order():
    assert DIMENSIONS == SIX


@pytest.mark.parametrize("dimension", SIX)
def test_each_exact_dimension_name_is_accepted(dimension):
    assert scored(3, dimension).dimension == dimension


@pytest.mark.parametrize(
    "old", ["competition_differentiation", "learning_value", "portfolio_value", "Risk", ""]
)
def test_old_or_unknown_dimension_names_are_rejected(old):
    with pytest.raises(ValidationError):
        scored(3, old)


@pytest.mark.parametrize("value", [0, 1, 3, 5, 0.0, 0.5, 2.75, 4.5, 5.0])
def test_integer_and_decimal_scores_including_0_and_5(value):
    result = scored(value)
    assert result.score == value and not result.abstained


def test_zero_is_a_real_score_not_an_abstention():
    result = scored(0)
    assert result.score == 0 and result.abstained is False
    assert result.to_m11_input()["score"] == 0.0


@pytest.mark.parametrize("value", [-0.01, -1, 5.01, 6, 100])
def test_scores_outside_zero_to_five_are_rejected(value):
    with pytest.raises(ValidationError):
        scored(value)


@pytest.mark.parametrize("value", [True, "3", float("nan"), float("inf")])
def test_non_numeric_or_non_finite_scores_are_rejected(value):
    with pytest.raises(ValidationError):
        scored(value)


def test_abstention_uses_null_score():
    result = ScoreResult(
        dimension="risk",
        confidence=0.0,
        reasoning="Insufficient evidence.",
        abstained=True,
    )
    assert result.score is None and result.evidence_ids == []


def test_abstained_result_cannot_have_a_score():
    with pytest.raises(ValidationError, match="abstained result cannot have a score"):
        ScoreResult(
            dimension="risk",
            score=0,
            confidence=0.5,
            reasoning="x",
            abstained=True,
        )


def test_scored_result_requires_a_score():
    with pytest.raises(ValidationError, match="must have a score"):
        ScoreResult(dimension="risk", confidence=0.5, reasoning="x")


def test_scored_result_requires_evidence_ids():
    with pytest.raises(ValidationError, match="requires evidence IDs"):
        scored(0, evidence_ids=())


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan")])
def test_confidence_must_be_between_zero_and_one(confidence):
    with pytest.raises(ValidationError):
        ScoreResult(
            dimension="risk",
            score=3,
            confidence=confidence,
            evidence_ids=["EV-001"],
            reasoning="x",
        )
