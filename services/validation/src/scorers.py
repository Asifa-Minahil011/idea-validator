from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .evidence import validate_evidence
from .models import EvidenceItem, ScoreResult

# Same six names and order as the M11 Verdict Engine.
DIMENSIONS = [
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]

CORE_DIMENSIONS = DIMENSIONS[:5]
STUDENT_DIMENSIONS = DIMENSIONS[5:]

Rubric = dict[str, Any]
Evaluator = Callable[[str, list[EvidenceItem], Rubric], ScoreResult]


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
    rubric: Rubric | None = None,
) -> ScoreResult:
    if dimension not in DIMENSIONS:
        raise ValueError(f"Unknown dimension: {dimension}")

    if evaluator is None:
        return abstain(dimension)

    if rubric is None:
        from .rubrics import load_rubrics

        rubric = load_rubrics()["dimensions"][dimension]

    result = evaluator(dimension, evidence, rubric)

    if not isinstance(result, ScoreResult):
        raise TypeError("Evaluator must return a ScoreResult")

    if result.dimension != dimension:
        raise ValueError("Evaluator returned a result for the wrong dimension")

    validate_evidence(result, evidence)
    return result


def score_student_value(
    evidence: list[EvidenceItem],
    evaluator: Evaluator | None = None,
    rubrics: dict[str, Rubric] | None = None,
) -> list[ScoreResult]:
    if evaluator is None:
        return [abstain(dimension) for dimension in STUDENT_DIMENSIONS]

    if rubrics is None:
        from .rubrics import load_rubrics

        rubrics = load_rubrics()["dimensions"]

    return [
        score_dimension(dimension, evidence, evaluator, rubrics[dimension])
        for dimension in STUDENT_DIMENSIONS
    ]


def run_scorers(
    evidence: list[EvidenceItem],
    evaluator: Evaluator | None = None,
) -> list[ScoreResult]:
    """Run the five core scorers and the Learning (student) scorer concurrently."""
    if evaluator is None:
        return [abstain(dimension) for dimension in DIMENSIONS]

    from .rubrics import load_rubrics

    rubrics = load_rubrics()["dimensions"]

    with ThreadPoolExecutor(max_workers=len(CORE_DIMENSIONS) + 1) as executor:
        core_futures = [
            executor.submit(
                score_dimension,
                dimension,
                evidence,
                evaluator,
                rubrics[dimension],
            )
            for dimension in CORE_DIMENSIONS
        ]

        student_future = executor.submit(
            score_student_value,
            evidence,
            evaluator,
            rubrics,
        )

        results = [future.result() for future in core_futures]
        results.extend(student_future.result())

    return results
