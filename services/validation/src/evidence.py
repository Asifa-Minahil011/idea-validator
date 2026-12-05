from math import isfinite

from .models import EvidenceItem, ScoreResult


STUDENT_DIMENSIONS = {"learning"}


def kb_results_to_evidence(results: list[dict]) -> list[EvidenceItem]:
    """Convert usable KB search results into M9 research evidence.

    Incomplete records are skipped rather than turned into empty evidence.
    """
    evidence = []

    for item in results:
        if not isinstance(item, dict):
            continue

        evidence_id = item.get("evidence_id")
        content = item.get("quote") or item.get("name")

        if not isinstance(evidence_id, str) or not evidence_id.strip():
            continue
        if not isinstance(content, str) or not content.strip():
            continue

        source = item.get("source")
        url = item.get("url")
        retrieval_score = item.get("score")

        if not isinstance(source, str) or not source.strip():
            source = None
        else:
            source = source.strip()

        if not isinstance(url, str) or not url.strip():
            url = None
        else:
            url = url.strip()

        if (
            isinstance(retrieval_score, bool)
            or not isinstance(retrieval_score, (int, float))
            or not isfinite(retrieval_score)
        ):
            retrieval_score = None

        evidence.append(
            EvidenceItem(
                evidence_id=evidence_id,
                content=content,
                source_type="research",
                source=source,
                url=url,
                retrieval_score=retrieval_score,
            )
        )

    return evidence


def validate_evidence(
    result: ScoreResult,
    evidence: list[EvidenceItem],
) -> None:
    """Ensure every cited ID exists and student-specific scores use a profile."""
    available = {}

    for item in evidence:
        if item.evidence_id in available:
            raise ValueError(
                f"Duplicate evidence ID in supplied evidence: {item.evidence_id}"
            )
        available[item.evidence_id] = item

    missing = set(result.evidence_ids) - available.keys()

    if missing:
        raise ValueError(f"Unknown evidence IDs: {sorted(missing)}")

    if result.abstained:
        return

    if result.dimension in STUDENT_DIMENSIONS:
        has_profile = any(
            available[evidence_id].source_type == "student_profile"
            for evidence_id in result.evidence_ids
        )
        if not has_profile:
            raise ValueError(
                "Learning scores require student profile evidence"
            )
