from copy import deepcopy

import pytest

from src.rubrics import load_rubrics, validate_rubrics


def test_project_rubrics_load_successfully():
    data = load_rubrics()

    assert data["version"] == "2.0"
    assert len(data["dimensions"]) == 6


def test_rubrics_contain_all_six_anchors():
    data = load_rubrics()

    for rubric in data["dimensions"].values():
        assert set(rubric["anchors"]) == {"0", "1", "2", "3", "4", "5"}


def test_missing_dimension_is_rejected():
    data = load_rubrics()
    data["dimensions"].pop("risk")

    with pytest.raises(ValueError, match="dimensions mismatch"):
        validate_rubrics(data)


def test_missing_scoring_anchor_is_rejected():
    data = load_rubrics()
    data["dimensions"]["demand_pain"]["anchors"].pop("0")

    with pytest.raises(ValueError, match="anchors must cover"):
        validate_rubrics(data)


def test_invalid_illustrative_score_is_rejected():
    data = load_rubrics()
    data["dimensions"]["risk"]["worked_examples"][0]["score"] = 8

    with pytest.raises(ValueError, match="illustrative score"):
        validate_rubrics(data)


def test_empty_required_evidence_is_rejected():
    data = load_rubrics()
    data["dimensions"]["feasibility"]["worked_examples"][0][
        "required_evidence"
    ] = []

    with pytest.raises(ValueError, match="required evidence"):
        validate_rubrics(data)


def test_missing_example_level_is_rejected():
    data = load_rubrics()
    examples = data["dimensions"]["learning"]["worked_examples"]
    data["dimensions"]["learning"]["worked_examples"] = [
        e for e in examples if e["score"] != 0
    ]

    with pytest.raises(ValueError, match="missing for score levels"):
        validate_rubrics(data)


def test_example_must_be_marked_illustrative():
    data = load_rubrics()
    data["dimensions"]["risk"]["worked_examples"][2]["illustrative"] = False

    with pytest.raises(ValueError, match="marked illustrative"):
        validate_rubrics(data)


def test_real_looking_evidence_id_in_example_is_rejected():
    data = load_rubrics()
    data["dimensions"]["risk"]["worked_examples"][2]["required_evidence"] = [
        "RESEARCH-004"
    ]

    with pytest.raises(ValueError, match="required evidence"):
        validate_rubrics(data)


def test_decimal_and_zero_example_scores_are_valid():
    data = load_rubrics()
    data["dimensions"]["risk"]["worked_examples"].append(
        {**data["dimensions"]["risk"]["worked_examples"][3], "score": 3.5}
    )
    validate_rubrics(data)


def test_old_dimension_names_are_rejected():
    data = load_rubrics()
    data["dimensions"]["learning_value"] = data["dimensions"].pop("learning")

    with pytest.raises(ValueError, match="dimensions mismatch"):
        validate_rubrics(data)


def test_input_rubric_is_not_mutated():
    data = load_rubrics()
    original = deepcopy(data)

    validate_rubrics(data)

    assert data == original


@pytest.mark.parametrize("invalid_scale", [None, [], "invalid"])
def test_invalid_scale_type_is_rejected(invalid_scale):
    data = load_rubrics()
    data["scale"] = invalid_scale

    with pytest.raises(ValueError, match="scale must be an object"):
        validate_rubrics(data)


@pytest.mark.parametrize("invalid_rules", [[], [""], ["   "], [None]])
def test_invalid_rubric_rules_are_rejected(invalid_rules):
    data = load_rubrics()
    data["rules"] = invalid_rules

    with pytest.raises(ValueError, match="rules must be a non-empty list"):
        validate_rubrics(data)
