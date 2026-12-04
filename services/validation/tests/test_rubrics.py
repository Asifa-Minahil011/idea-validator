import json
from pathlib import Path


RUBRIC_PATH = (
    Path(__file__).resolve().parents[3]
    / "rubrics"
    / "validation_rubrics.json"
)


def load_rubric():
    with RUBRIC_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def test_rubric_version_is_present():
    assert load_rubric()["version"] == "1.1"


def test_all_six_dimensions_have_anchors_and_examples():
    rubric = load_rubric()

    expected = {
        "demand_pain",
        "competition_differentiation",
        "feasibility",
        "risk",
        "learning_value",
        "portfolio_value",
    }

    assert set(rubric["dimensions"]) == expected

    for dimension in rubric["dimensions"].values():
        assert set(dimension["anchors"]) == {"1", "2", "3", "4", "5"}
        assert 1 <= dimension["worked_example"]["illustrative_score"] <= 5
        assert dimension["worked_example"]["scenario"]
        assert dimension["worked_example"]["reason"]


def test_risk_score_direction_is_explicit():
    risk = load_rubric()["dimensions"]["risk"]
    assert "Higher scores mean better risk" in risk["description"]


def test_evidence_and_abstention_rules_exist():
    rules = load_rubric()["rules"]
    assert any("abstention" in rule.lower() for rule in rules)
    assert any("evidence IDs" in rule for rule in rules)
