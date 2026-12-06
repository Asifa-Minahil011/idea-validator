from services.idea_generator.src.models import GenerationRequest
from services.orchestrator.src.pipeline import (
    _m9_evidence,
    _m11_duplicates,
    _m11_evidence,
    _verdict_payload,
)
from services.validation.src.projection import to_m11_scores
from services.validation.src.scorers import run_scorers


def make_request():
    return GenerationRequest.model_validate({
        "profile": {
            "hours_per_week": 10,
            "weeks_available": 12,
            "team_size": 1,
            "compute": "laptop",
            "goal": "course_project",
            "skills": ["python"],
            "interests": ["AI"],
        },
        "run_id": "test-run",
    })


def make_survivor():
    return {
        "idea": {
            "id": "idea-1",
            "version": 1,
            "title": "Test idea",
            "summary": "A test project",
            "target_user": "Students",
            "core_features": ["Search"],
            "differentiators": [],
            "gap_ids": [],
            "evidence_ids": ["ev-1"],
            "claims": [],
            "required_skills": ["python"],
            "compute_needed": "laptop",
            "estimated_hours": 20,
            "rationale": "",
            "generated_by": "mock",
        },
        "evidence": [
            {
                "evidence_id": "ev-1",
                "quote": "Users report this problem.",
                "source": "hackernews",
                "url": "https://example.com",
            },
            {
                "evidence_id": "ev-2",
                "quote": "Another source confirms the problem.",
                "source": "reddit",
                "url": "https://example.org",
            },
        ],
        "hours": {
            "effective": 20,
            "usable": 100,
        },
        "duplicate_check": {
            "verdict": "clear",
            "closest_product": None,
        },
    }


def test_m9_evidence_contains_research_and_profile():
    evidence = _m9_evidence(make_survivor(), make_request())

    assert [item.source_type for item in evidence] == [
        "research",
        "research",
        "student_profile",
    ]
    assert evidence[-1].evidence_id.startswith("student-profile:")


def test_m9_abstentions_are_preserved_for_m11():
    evidence = _m9_evidence(make_survivor(), make_request())
    results = run_scorers(evidence)
    projected = to_m11_scores(results)

    assert len(results) == 6
    assert all(result.abstained and result.score is None for result in results)
    assert set(projected) == {
        "demand_pain", "competition", "differentiation",
        "feasibility", "risk", "learning",
    }
    assert all(value is None for value in projected.values())


def test_m11_evidence_counts_only_research_sources():
    evidence = _m11_evidence(make_survivor())

    assert evidence["n_sources"] == 2
    assert evidence["n_platforms"] == 2
    assert evidence["evidence_ids"] == ["ev-1", "ev-2"]


def test_duplicate_mapping_does_not_turn_missing_reference_into_clear():
    survivor = make_survivor()

    survivor["duplicate_check"]["verdict"] = "no_reference_products"
    assert _m11_duplicates(survivor) is None

    survivor["duplicate_check"] = {
        "verdict": "duplicate",
        "closest_product": "Existing app",
    }
    assert _m11_duplicates(survivor) == [
        {"product": "Existing app", "evidence_ids": []}
    ]


def test_verdict_payload_keeps_unverified_risk_unknown():
    survivor = make_survivor()
    request = make_request()
    payload = _verdict_payload(
        survivor,
        request,
        {name: None for name in (
            "demand_pain", "competition", "differentiation",
            "feasibility", "risk", "learning",
        )},
    )

    assert payload["risk_blockers"] is None
    assert payload["feasibility"] == {
        "estimated_hours": 20,
        "available_hours": 100,
        "evidence_ids": ["ev-1"],
    }
    assert payload["goal"] == "course_project"


def test_generated_run_id_is_propagated_to_m11():
    request = make_request().model_copy(update={"run_id": None})
    effective_request = request.model_copy(
        update={"run_id": "m8-generated-run"}
    )

    payload = _verdict_payload(
        make_survivor(),
        effective_request,
        {name: None for name in (
            "demand_pain", "competition", "differentiation",
            "feasibility", "risk", "learning",
        )},
    )

    assert payload["run_id"] == "m8-generated-run"
