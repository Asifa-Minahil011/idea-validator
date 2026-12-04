import pytest

from src.models import EvidenceItem
from src.scorers import DIMENSIONS, run_scorers, score_dimension


def test_all_six_dimensions_return_results():
    results = run_scorers([])
    assert len(results) == 6
    assert {result.dimension for result in results} == set(DIMENSIONS)


def test_scorers_abstain_instead_of_inventing_scores():
    results = run_scorers([])
    assert all(result.abstained for result in results)
    assert all(result.score is None for result in results)


def test_unknown_dimension_is_rejected():
    with pytest.raises(ValueError, match="Unknown dimension"):
        score_dimension("made_up_dimension", [])


def test_scorers_do_not_invent_evidence_ids():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Students need a better study planner.",
            source_type="research",
        )
    ]
    results = run_scorers(evidence)
    assert all(result.evidence_ids == [] for result in results)
    assert all(result.abstained for result in results)


def test_evaluator_accepts_score_with_valid_evidence():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Students report difficulty tracking deadlines.",
            source_type="research",
        )
    ]

    def evaluator(dimension, items):
        from src.models import ScoreResult

        return ScoreResult(
            dimension=dimension,
            score=4,
            confidence=0.85,
            evidence_ids=["EV-001"],
            reasoning="The evidence supports a strong demand signal.",
        )

    result = score_dimension("demand_pain", evidence, evaluator)

    assert result.score == 4
    assert result.evidence_ids == ["EV-001"]
    assert not result.abstained


def test_evaluator_rejects_fabricated_evidence_id():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Students report difficulty tracking deadlines.",
            source_type="research",
        )
    ]

    def evaluator(dimension, items):
        from src.models import ScoreResult

        return ScoreResult(
            dimension=dimension,
            score=5,
            confidence=0.95,
            evidence_ids=["FAKE-999"],
            reasoning="Unsupported claim.",
        )

    with pytest.raises(ValueError, match="Unknown evidence IDs"):
        score_dimension("demand_pain", evidence, evaluator)


def test_five_agents_are_dispatched_concurrently():
    from threading import Lock

    from src.models import ScoreResult

    lock = Lock()
    calls = []

    def evaluator(dimension, evidence):
        with lock:
            calls.append(dimension)

        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.7,
            evidence_ids=[
                "PROFILE-001" if dimension in {"learning_value", "portfolio_value"} else "EV-001"
            ],
            reasoning="Supported test result.",
        )

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Supporting research evidence.",
            source_type="research",
        ),
        EvidenceItem(
            evidence_id="PROFILE-001",
            content="Student learning goals and skills.",
            source_type="student_profile",
        ),
    ]

    results = run_scorers(evidence, evaluator)

    assert len(results) == 6
    assert set(calls) == set(DIMENSIONS)
    assert len(calls) == 6
