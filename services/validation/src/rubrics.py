# ruff: noqa: TRY004
import json
import os
from math import isfinite
from pathlib import Path
from typing import Any

from .scorers import DIMENSIONS

# Find the repository root in local development. In Docker, the repository
# root is not included, so fall back to /app where the rubric is mounted.
_SOURCE_PATH = Path(__file__).resolve()
_REPO_ROOT = next(
    (
        parent
        for parent in _SOURCE_PATH.parents
        if (parent / "rubrics" / "validation_rubrics.json").is_file()
    ),
    Path("/app"),
)

DEFAULT_RUBRIC_PATH = (
    _REPO_ROOT / "rubrics" / "validation_rubrics.json"
)


def default_rubric_path() -> Path:
    """VALIDATION_RUBRICS env var (container/ConfigMap mount), else the repo's rubrics file."""
    env = os.environ.get("VALIDATION_RUBRICS")
    return Path(env) if env else DEFAULT_RUBRIC_PATH


def validate_rubrics(data: dict[str, Any]) -> dict[str, Any]:
    """Validate the rubric structure before it is used by scoring code."""
    if not isinstance(data, dict):
        raise ValueError("Rubric document must be a JSON object")

    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Rubric version is required")

    scale = data.get("scale")
    if not isinstance(scale, dict):
        raise ValueError("Rubric scale must be an object")

    if scale.get("minimum") != 0 or scale.get("maximum") != 5:
        raise ValueError("Rubric scale must define minimum 0 and maximum 5")

    dimensions = data.get("dimensions")
    if not isinstance(dimensions, dict):
        raise ValueError("Rubric dimensions must be an object")

    if set(dimensions) != set(DIMENSIONS):
        missing = sorted(set(DIMENSIONS) - set(dimensions))
        extra = sorted(set(dimensions) - set(DIMENSIONS))
        raise ValueError(
            f"Rubric dimensions mismatch; missing={missing}, extra={extra}"
        )

    expected_anchors = {"0", "1", "2", "3", "4", "5"}
    placeholder_prefix = "ILLUSTRATIVE-"

    for name in DIMENSIONS:
        rubric = dimensions[name]

        if not isinstance(rubric, dict):
            raise ValueError(f"{name}: rubric must be an object")

        if not isinstance(rubric.get("description"), str) or not rubric[
            "description"
        ].strip():
            raise ValueError(f"{name}: description is required")

        anchors = rubric.get("anchors")
        if not isinstance(anchors, dict) or set(anchors) != expected_anchors:
            raise ValueError(f"{name}: anchors must cover scores 0 through 5")

        if any(
            not isinstance(value, str) or not value.strip()
            for value in anchors.values()
        ):
            raise ValueError(f"{name}: every scoring anchor must contain text")

        examples = rubric.get("worked_examples")
        if not isinstance(examples, list) or not examples:
            raise ValueError(f"{name}: worked examples are required")

        levels: set[int] = set()

        for example in examples:
            if not isinstance(example, dict):
                raise ValueError(f"{name}: each worked example must be an object")

            if example.get("illustrative") is not True:
                raise ValueError(
                    f"{name}: worked examples must be marked illustrative"
                )

            if not isinstance(example.get("scenario"), str) or not example[
                "scenario"
            ].strip():
                raise ValueError(f"{name}: worked example scenario is required")

            score = example.get("score")
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not isfinite(score)
                or not 0 <= score <= 5
            ):
                raise ValueError(
                    f"{name}: illustrative score must be a number from 0 to 5"
                )

            if float(score).is_integer():
                levels.add(int(score))

            if not isinstance(example.get("reason"), str) or not example[
                "reason"
            ].strip():
                raise ValueError(f"{name}: worked example reason is required")

            required = example.get("required_evidence")
            if (
                not isinstance(required, list)
                or not required
                or any(
                    not isinstance(item, str)
                    or not item.startswith(placeholder_prefix)
                    for item in required
                )
            ):
                raise ValueError(
                    f"{name}: required evidence must be a non-empty list of "
                    f"{placeholder_prefix}* placeholders"
                )

        missing_levels = sorted(set(range(6)) - levels)
        if missing_levels:
            raise ValueError(
                f"{name}: worked examples missing for score levels {missing_levels}"
            )

    rules = data.get("rules")
    if (
        not isinstance(rules, list)
        or not rules
        or any(not isinstance(rule, str) or not rule.strip() for rule in rules)
    ):
        raise ValueError("Rubric rules must be a non-empty list of text entries")

    return data


def load_rubrics(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the project's scoring rubrics."""
    rubric_path = Path(path) if path is not None else default_rubric_path()

    with rubric_path.open(encoding="utf-8") as file:
        data = json.load(file)

    return validate_rubrics(data)
