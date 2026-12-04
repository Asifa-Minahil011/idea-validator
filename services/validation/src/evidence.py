from .models import EvidenceItem, ScoreResult


STUDENT_DIMENSIONS = {"learning_value", "portfolio_value"}


def kb_results_to_evidence(results: list[dict]) -> list[EvidenceItem]:
    """Convert Person A's KB search results into M9 evidence items."""
    return [
        EvidenceItem(
            evidence_id=item["evidence_id"],
            content=item.get("quote") or item.get("name") or "",
            source_type="research",
            source=item.get("source"),
            url=item.get("url"),
            retrieval_score=item.get("score"),
        )
        for item in results
        if item.get("evidence_id")
    ]


def validate_evidence(
    result: ScoreResult,
    evidence: list[EvidenceItem],
) -> None:
    if result.abstained:
        return

    available = {item.evidence_id: item for item in evidence}
    missing = set(result.evidence_ids) - available.keys()

    if missing:
        raise ValueError(f"Unknown evidence IDs: {sorted(missing)}")

    if result.dimension in STUDENT_DIMENSIONS:
        has_profile = any(
            available[evidence_id].source_type == "student_profile"
            for evidence_id in result.evidence_ids
        )
        if not has_profile:
            raise ValueError(
                "Learning and portfolio scores require student profile evidence"
            )
