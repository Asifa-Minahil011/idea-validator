import copy

import pytest
import yaml

from src.config import ConfigError, default_config_path, load_config, parse_config


@pytest.fixture
def raw():
    return yaml.safe_load(default_config_path().read_text())


def test_repo_config_loads_with_course_starting_values(cfg):
    assert (cfg.thresholds.t_go, cfg.thresholds.t_no) == (70, 50)
    assert cfg.floors["demand_pain"] == 1.5 and cfg.floors["learning"] is None
    assert cfg.goal_presets["portfolio"]["feasibility"] == 25
    assert cfg.confidence.dimension_weight == 0.7 and cfg.confidence.min_confidence == 0.5
    assert cfg.sensitivity.weight_delta == 0.2 and cfg.status == "provisional"


def mutate(raw, fn):
    d = copy.deepcopy(raw)
    fn(d)
    return d


@pytest.mark.parametrize(
    "fn",
    [
        lambda d: d["goal_presets"]["startup"].update(risk=99),
        lambda d: d["goal_presets"]["startup"].pop("risk"),
        lambda d: d["thresholds"].update(t_no=80),
        lambda d: d["thresholds"].update(t_go=120),
        lambda d: d["floors"].update(nope=1),
        lambda d: d["floors"].update(risk=7),
        lambda d: d["confidence"].update(source_weight=0.5),
        lambda d: d["confidence"].update(min_confidence=2),
        lambda d: d["sensitivity"].update(weight_delta=1.5),
        lambda d: d["sensitivity"].update(score_target="random"),
        lambda d: d["what_if"].update(max_changed_dimensions=9),
        lambda d: d.update(surprise=1),
        lambda d: d.pop("thresholds"),
    ],
)
def test_invalid_config_rejected(raw, fn):
    with pytest.raises(ConfigError):
        parse_config(mutate(raw, fn))


def test_missing_and_malformed_files(tmp_path):
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "nope.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: [1,")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(bad)
    bad.write_text("- 1\n- 2\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(bad)
