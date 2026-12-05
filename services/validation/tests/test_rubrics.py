import json
from pathlib import Path

RUBRIC_PATH = Path(__file__).resolve().parents[3] / "rubrics" / "validation_rubrics.json"

SIX = [
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]


def load_rubric():
    with RUBRIC_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def test_rubric_version_is_present():
    assert load_rubric()["version"] == "2.0"


def test_scale_is_zero_to_five_and_zero_is_not_abstention():
    scale = load_rubric()["scale"]
    assert (scale["minimum"], scale["maximum"]) == (0, 5)
    assert "not an abstention" in scale["0"]
    assert "null" in scale["abstention"]


def test_exactly_the_six_m11_dimensions():
    assert list(load_rubric()["dimensions"]) == SIX


def test_every_dimension_has_anchors_0_to_5():
    for name, dimension in load_rubric()["dimensions"].items():
        assert set(dimension["anchors"]) == {"0", "1", "2", "3", "4", "5"}, name
        assert all(text.strip() for text in dimension["anchors"].values())


def test_every_dimension_has_an_example_for_every_level():
    for name, dimension in load_rubric()["dimensions"].items():
        examples = dimension["worked_examples"]
        assert {int(e["score"]) for e in examples} >= {0, 1, 2, 3, 4, 5}, name
        for example in examples:
            assert example["scenario"] and example["reason"]
            assert 0 <= example["score"] <= 5


def test_examples_are_marked_illustrative_with_placeholder_evidence():
    for dimension in load_rubric()["dimensions"].values():
        for example in dimension["worked_examples"]:
            assert example["illustrative"] is True
            assert example["required_evidence"]
            assert all(
                item.startswith("ILLUSTRATIVE-") for item in example["required_evidence"]
            )


def test_risk_score_direction_is_explicit():
    risk = load_rubric()["dimensions"]["risk"]
    assert "Higher scores mean better risk" in risk["description"]


def test_competition_and_differentiation_are_distinct():
    dims = load_rubric()["dimensions"]
    competition, differentiation = dims["competition"], dims["differentiation"]
    assert "landscape" in competition["description"].lower()
    assert "distinct" in differentiation["description"].lower()
    for level in "012345":
        assert competition["anchors"][level] != differentiation["anchors"][level]
    competition_examples = {e["scenario"] for e in competition["worked_examples"]}
    differentiation_examples = {e["scenario"] for e in differentiation["worked_examples"]}
    assert not competition_examples & differentiation_examples


def test_learning_is_one_dimension_covering_learning_and_portfolio():
    dims = load_rubric()["dimensions"]
    assert "learning_value" not in dims and "portfolio_value" not in dims
    description = dims["learning"]["description"].lower()
    assert "learning" in description and "portfolio" in description
    assert "student profile" in description


def test_evidence_and_abstention_rules_exist():
    rules = load_rubric()["rules"]
    assert any("abstention" in rule.lower() for rule in rules)
    assert any("evidence IDs" in rule for rule in rules)
    assert any("0 is a real score" in rule for rule in rules)
