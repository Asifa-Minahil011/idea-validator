from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from .evidence import validate_evidence
from .models import EvidenceItem, ScoreResult

DIMENSIONS = [
    "demand_pain",
    "competition_differentiation",
    "feasibility",
    "risk",
    "learning_value",
    "portfolio_value",
]

CORE_DIMENSIONS = DIMENSIONS[:4]
STUDENT_DIMENSIONS = DIMENSIONS[4:]

Evaluator = Callable[[str, list[EvidenceItem]], ScoreResult]


def abstain(dimension: str) -> ScoreResult:
    return ScoreResult(
        dimension=dimension,
        confidence=0.0,
        reasoning="No rubric evaluator is connected yet.",
        limitations=["Scoring is not implemented; review is required."],
        abstained=True,
    )


def score_dimension(
    dimension: str,
    evidence: list[EvidenceItem],
    evaluator: Evaluator | None = None,
) -> ScoreResult:
    if dimension not in DIMENSIONS:
        raise ValueError(f"Unknown dimension: {dimension}")

    if evaluator is None:
        return abstain(dimension)

    result = evaluator(dimension, evidence)

    if result.dimension != dimension:
        raise ValueError("Evaluator returned a result for the wrong dimension")

    validate_evidence(result, evidence)
    return result


def score_student_value(
    evidence: list[EvidenceItem],
    evaluator: Evaluator | None = None,
) -> list[ScoreResult]:
    return [
        score_dimension(dimension, evidence, evaluator)
        for dimension in STUDENT_DIMENSIONS
    ]


def run_scorers(
    evidence: list[EvidenceItem],
    evaluator: Evaluator | None = None,
) -> list[ScoreResult]:
    """Run four core agents and one Student Value agent concurrently."""
    with ThreadPoolExecutor(max_workers=5) as executor:
        core_futures = [
            executor.submit(score_dimension, dimension, evidence, evaluator)
            for dimension in CORE_DIMENSIONS
        ]

        student_future = executor.submit(
            score_student_value, evidence, evaluator
        )

        results = [future.result() for future in core_futures]
        results.extend(student_future.result())

    return results
