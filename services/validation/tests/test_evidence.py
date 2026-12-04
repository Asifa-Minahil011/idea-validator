import pytest

from src.models import EvidenceItem, ScoreResult
from src.evidence import validate_evidence


def sample_result(dimension="demand_pain", evidence_ids=None):
    return ScoreResult(
        dimension=dimension,
        score=4,
        confidence=0.8,
        evidence_ids=evidence_ids or ["EV-001"],
        reasoning="Supported by the supplied evidence.",
    )


def test_valid_research_evidence():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Students report this problem.",
            source_type="research",
        )
    ]
    validate_evidence(sample_result(), evidence)


def test_unknown_evidence_id_is_rejected():
    with pytest.raises(ValueError, match="Unknown evidence IDs"):
        validate_evidence(sample_result(), [])


def test_learning_score_requires_student_profile():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Students report this problem.",
            source_type="research",
        )
    ]
    with pytest.raises(ValueError, match="student profile evidence"):
        validate_evidence(sample_result("learning_value"), evidence)


def test_learning_score_accepts_student_profile():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Student wants to learn machine learning.",
            source_type="student_profile",
        )
    ]
    validate_evidence(sample_result("learning_value"), evidence)


def test_abstained_result_can_have_no_evidence():
    result = ScoreResult(
        dimension="demand_pain",
        confidence=0.0,
        reasoning="Not enough information.",
        abstained=True,
    )
    validate_evidence(result, [])


def test_kb_search_result_is_converted():
    from src.evidence import kb_results_to_evidence

    results = [{
        "evidence_id": "card123#c0",
        "quote": "Students struggle to track deadlines.",
        "source": "devto",
        "url": "https://example.com/article",
        "score": 0.042,
    }]

    evidence = kb_results_to_evidence(results)

    assert len(evidence) == 1
    assert evidence[0].evidence_id == "card123#c0"
    assert evidence[0].content == "Students struggle to track deadlines."
    assert evidence[0].source_type == "research"
    assert evidence[0].retrieval_score == 0.042
