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
        validate_evidence(sample_result("learning"), evidence)


def test_learning_score_accepts_student_profile():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="Student wants to learn machine learning.",
            source_type="student_profile",
        )
    ]
    validate_evidence(sample_result("learning"), evidence)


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


def test_blank_evidence_content_is_rejected():
    with pytest.raises(ValueError, match="blank"):
        EvidenceItem(
            evidence_id="EV-002",
            content="   ",
            source_type="research",
        )


def test_blank_evidence_id_is_rejected():
    with pytest.raises(ValueError, match="blank"):
        EvidenceItem(
            evidence_id=" ",
            content="Useful evidence.",
            source_type="research",
        )


def test_duplicate_result_evidence_ids_are_rejected():
    with pytest.raises(ValueError, match="Duplicate evidence IDs"):
        sample_result(evidence_ids=["EV-001", "EV-001"])


def test_duplicate_supplied_evidence_ids_are_rejected():
    evidence = [
        EvidenceItem(
            evidence_id="EV-001",
            content="First source.",
            source_type="research",
        ),
        EvidenceItem(
            evidence_id="EV-001",
            content="Second source.",
            source_type="research",
        ),
    ]

    with pytest.raises(ValueError, match="Duplicate evidence ID"):
        validate_evidence(sample_result(), evidence)


def test_abstained_result_cannot_hide_unknown_evidence_ids():
    result = ScoreResult(
        dimension="demand_pain",
        confidence=0.0,
        evidence_ids=["FAKE-001"],
        reasoning="Insufficient evidence.",
        abstained=True,
    )

    with pytest.raises(ValueError, match="Unknown evidence IDs"):
        validate_evidence(result, [])


def test_kb_converter_skips_records_without_useful_content():
    from src.evidence import kb_results_to_evidence

    results = [
        {"evidence_id": "EV-001", "quote": "   "},
        {"evidence_id": "EV-002"},
        {"quote": "Missing ID"},
        {"evidence_id": "EV-003", "name": "Useful source name"},
    ]

    evidence = kb_results_to_evidence(results)

    assert len(evidence) == 1
    assert evidence[0].evidence_id == "EV-003"
    assert evidence[0].content == "Useful source name"


def test_kb_converter_skips_non_dictionary_records():
    from src.evidence import kb_results_to_evidence

    evidence = kb_results_to_evidence([None, "bad record", 123])

    assert evidence == []


@pytest.mark.parametrize(
    "bad_metadata",
    [
        {"source": 123},
        {"source": "   "},
        {"url": 123},
        {"url": "   "},
        {"score": "not-a-number"},
        {"score": True},
        {"score": float("nan")},
        {"score": float("inf")},
        {"score": float("-inf")},
    ],
)
def test_kb_converter_safely_handles_invalid_optional_metadata(bad_metadata):
    from src.evidence import kb_results_to_evidence

    record = {
        "evidence_id": "EV-META-001",
        "quote": "Students struggle to organize deadlines.",
        "source": "valid-source",
        "url": "https://example.com/article",
        "score": 0.25,
    }
    record.update(bad_metadata)

    evidence = kb_results_to_evidence([record])

    assert len(evidence) == 1
    assert evidence[0].evidence_id == "EV-META-001"
    assert evidence[0].content == "Students struggle to organize deadlines."

    if "source" in bad_metadata:
        assert evidence[0].source is None

    if "url" in bad_metadata:
        assert evidence[0].url is None

    if "score" in bad_metadata:
        assert evidence[0].retrieval_score is None


def test_kb_converter_normalizes_optional_metadata():
    from src.evidence import kb_results_to_evidence

    evidence = kb_results_to_evidence([
        {
            "evidence_id": "EV-META-002",
            "quote": "Useful research evidence.",
            "source": "  example-source  ",
            "url": "  https://example.com  ",
            "score": 0.5,
        }
    ])

    assert evidence[0].source == "example-source"
    assert evidence[0].url == "https://example.com"
    assert evidence[0].retrieval_score == 0.5
