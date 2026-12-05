import copy

import pytest

from src.config import VerdictConfig, load_config
from src.models import VerdictRequest

DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
WORKED = dict(zip(DIMS, [3.5, 2.0, 3.0, 4.0, 3.5, 4.5], strict=True))


def make_request(scores=None, conf=0.8, **over):
    """Valid request; defaults to the worked example (portfolio, all gates pass)."""
    vals = scores or WORKED
    body = {
        "idea_id": "idea_5",
        "goal": "portfolio",
        "scores": {
            d: {"score": v, "confidence": conf, "evidence_ids": [f"card_{d}#c0"]}
            for d, v in vals.items()
            if v is not None
        },
        "evidence": {"n_sources": 5, "n_platforms": 2, "evidence_ids": ["card_a#c0", "card_b#c1"]},
        "feasibility": {"estimated_hours": 80, "available_hours": 100},
        "risk_blockers": [],
        "duplicates": [],
    }
    body.update(copy.deepcopy(over))
    return body


@pytest.fixture(scope="session")
def cfg() -> VerdictConfig:
    return load_config()


def req(**kw) -> VerdictRequest:
    return VerdictRequest.model_validate(make_request(**kw))
