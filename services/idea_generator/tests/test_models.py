import pytest
from pydantic import ValidationError

from src.models import GapInput, GenerationRequest, Idea
from .helpers import idea, profile, research


def test_valid_request_defaults():
    r = GenerationRequest(profile=profile())
    assert r.max_rounds == 3 and r.research.evidence == []


@pytest.mark.parametrize("bad", [
    dict(hours_per_week=0), dict(hours_per_week=-5), dict(weeks_available=0),
    dict(team_size=0), dict(goal="fame"), dict(compute="quantum"),
])
def test_invalid_profile_rejected(bad):
    with pytest.raises(ValidationError):
        profile(**bad)


def test_profile_normalises_skills():
    p = profile(skills=[" Python ", "python", "", "SQL"])
    assert p.skills == ["python", "sql"]
    assert p.total_hours == 100


def test_max_rounds_above_three_rejected():
    with pytest.raises(ValidationError):
        GenerationRequest(profile=profile(), max_rounds=4)
    with pytest.raises(ValidationError):
        GenerationRequest(profile=profile(), max_rounds=0)


def test_unknown_request_field_rejected():
    with pytest.raises(ValidationError):
        GenerationRequest.model_validate({"profile": profile().model_dump(), "reasearch": {}})


def test_external_inputs_ignore_extra_fields():
    ev = research().evidence[0].model_dump() | {"score": 0.9, "retrieved_at": "x"}
    GenerationRequest.model_validate({"profile": profile().model_dump(),
                                      "research": {"evidence": [ev]}})


def test_idea_needs_features_and_positive_hours():
    with pytest.raises(ValidationError):
        idea(core_features=[])
    with pytest.raises(ValidationError):
        idea(core_features=["  "])
    with pytest.raises(ValidationError):
        idea(estimated_hours=0)


def test_idea_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Idea.model_validate(idea().model_dump() | {"verdict": "GO"})  # M11 owns verdicts


def test_gap_from_m7_row():
    g = GapInput.from_m7_row("devtools", "card_1", "slow export")
    assert g.evidence_ids == ["card_1#c0"] and g.niche == "devtools"
