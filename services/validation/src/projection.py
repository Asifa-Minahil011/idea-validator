from .models import ScoreResult
from .scorers import DIMENSIONS


def to_m11_scores(results: list[ScoreResult]) -> dict[str, dict | None]:
    """Build the `scores` object of an M11 /verdict request from M9 results.

    Scored dimensions become {score, confidence, evidence_ids}. Abstentions, and
    dimensions with no result, become None, which M11 treats as an abstention.
    Nothing is defaulted, averaged or invented.
    """
    projected: dict[str, dict | None] = dict.fromkeys(DIMENSIONS)
    seen: set[str] = set()

    for result in results:
        if not isinstance(result, ScoreResult):
            raise TypeError("Projection requires ScoreResult objects")
        if result.dimension in seen:
            raise ValueError(f"Duplicate result for dimension: {result.dimension}")
        seen.add(result.dimension)
        projected[result.dimension] = result.to_m11_input()

    return projected
