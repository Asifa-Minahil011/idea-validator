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

    def evaluator(dimension, items, rubric):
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

    def evaluator(dimension, items, rubric):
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


def test_all_six_dimensions_are_dispatched():
    from threading import Lock

    from src.models import ScoreResult

    lock = Lock()
    calls = []

    def evaluator(dimension, evidence, rubric):
        with lock:
            calls.append(dimension)

        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.7,
            evidence_ids=[
                "PROFILE-001" if dimension in {"learning"} else "EV-001"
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


def test_evaluator_must_return_score_result():
    def evaluator(dimension, evidence, rubric):
        return {"dimension": dimension, "score": 4}

    with pytest.raises(TypeError, match="ScoreResult"):
        score_dimension("demand_pain", [], evaluator)


def test_evaluator_must_return_the_requested_dimension():
    from src.models import ScoreResult

    def evaluator(dimension, evidence, rubric):
        return ScoreResult(
            dimension="risk",
            score=3,
            confidence=0.7,
            evidence_ids=["EV-001"],
            reasoning="Test result.",
        )

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Supporting research.",
            source_type="research",
        )
    ]

    with pytest.raises(ValueError, match="wrong dimension"):
        score_dimension("demand_pain", evidence, evaluator)


def test_scorer_calls_overlap_in_time():
    from threading import Lock
    from time import sleep

    from src.models import ScoreResult

    lock = Lock()
    active = 0
    max_active = 0

    def evaluator(dimension, evidence, rubric):
        nonlocal active, max_active

        with lock:
            active += 1
            max_active = max(max_active, active)

        # Give other worker threads time to enter the evaluator.
        sleep(0.08)

        with lock:
            active -= 1

        evidence_id = (
            "PROFILE-001"
            if dimension == "learning"
            else "EV-001"
        )

        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.7,
            evidence_ids=[evidence_id],
            reasoning="Supported test result.",
        )

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Supporting research.",
            source_type="research",
        ),
        EvidenceItem(
            evidence_id="PROFILE-001",
            content="Student skills and goals.",
            source_type="student_profile",
        ),
    ]

    results = run_scorers(evidence, evaluator)

    assert len(results) == 6
    assert max_active >= 2, "Scoring calls did not overlap"


def test_all_five_core_agents_can_run_concurrently():
    from threading import Barrier, Lock

    from src.models import ScoreResult
    from src.scorers import CORE_DIMENSIONS

    barrier = Barrier(5)
    lock = Lock()
    active_core = 0
    max_active_core = 0

    def evaluator(dimension, evidence, rubric):
        nonlocal active_core, max_active_core

        is_core = dimension in CORE_DIMENSIONS

        if is_core:
            with lock:
                active_core += 1
                max_active_core = max(max_active_core, active_core)

            # All five core agents must reach this point together.
            barrier.wait(timeout=3)

            with lock:
                active_core -= 1

        evidence_id = (
            "PROFILE-001"
            if dimension == "learning"
            else "EV-001"
        )

        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.8,
            evidence_ids=[evidence_id],
            reasoning="Supported by test evidence.",
        )

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Research evidence.",
            source_type="research",
        ),
        EvidenceItem(
            evidence_id="PROFILE-001",
            content="Student profile evidence.",
            source_type="student_profile",
        ),
    ]

    results = run_scorers(evidence, evaluator)

    assert len(results) == 6
    assert max_active_core == 5


def test_evaluator_receives_matching_dimension_rubric():
    from src.models import ScoreResult

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Target users report this problem.",
            source_type="research",
        )
    ]
    received = {}

    def evaluator(dimension, items, rubric):
        received["dimension"] = dimension
        received["rubric"] = rubric

        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.8,
            evidence_ids=["EV-001"],
            reasoning="Supported by the supplied evidence.",
        )

    result = score_dimension("demand_pain", evidence, evaluator)

    assert result.score == 3
    assert received["dimension"] == "demand_pain"
    assert received["rubric"]["description"]
    assert set(received["rubric"]["anchors"]) == {"0", "1", "2", "3", "4", "5"}


def test_decimal_score_is_accepted():
    from src.models import ScoreResult

    result = ScoreResult(
        dimension="demand_pain",
        score=4.5,
        confidence=0.8,
        evidence_ids=["EV-001"],
        reasoning="Test score.",
    )
    assert result.score == 4.5


def test_scheduler_groups_five_core_and_one_student_dimension():
    from src.scorers import CORE_DIMENSIONS, STUDENT_DIMENSIONS

    assert CORE_DIMENSIONS == [
        "demand_pain",
        "competition",
        "differentiation",
        "feasibility",
        "risk",
    ]
    assert STUDENT_DIMENSIONS == ["learning"]


def test_learning_scorer_requires_student_profile_evidence():
    from src.models import ScoreResult

    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Research only.",
            source_type="research",
        )
    ]

    def evaluator(dimension, items, rubric):
        return ScoreResult(
            dimension=dimension,
            score=3,
            confidence=0.7,
            evidence_ids=["EV-001"],
            reasoning="Uses research evidence only.",
        )

    with pytest.raises(ValueError, match="student profile evidence"):
        score_dimension("learning", evidence, evaluator)


def test_student_value_abstains_without_evaluator():
    from src.scorers import score_student_value

    results = score_student_value([])
    assert [r.dimension for r in results] == ["learning"]
    assert results[0].abstained and results[0].score is None
