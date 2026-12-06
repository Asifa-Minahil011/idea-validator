"""Cross-service contract checks for Person B (M8, M9, M11).

Every service uses a top-level package called `src`, so they cannot be imported into one
process. Each check therefore runs a short script inside the service folder (a subprocess)
and compares the JSON it prints. Run from the repo root:  python -m pytest tests/contract -q
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SIX = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]


def run_in(service: str, code: str, stdin: str | None = None):
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT / "services" / service,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"{service} script failed:\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_all_services_share_the_same_six_dimensions():
    m9 = run_in("validation", "import json,typing;from src.scorers import DIMENSIONS;"
                "from src.models import Dimension;print(json.dumps([DIMENSIONS,list(typing.get_args(Dimension))]))")
    m11 = run_in("verdict", "import json;from src.models import DIMENSIONS;print(json.dumps(list(DIMENSIONS)))")
    assert m9 == [SIX, SIX]
    assert m11 == SIX


def test_m8_goals_match_m11_goal_presets_and_m9_rubric_dimensions():
    m8 = run_in("idea_generator", "import json,typing;from src.models import Goal;"
                "print(json.dumps(sorted(typing.get_args(Goal))))")
    m11 = run_in("verdict", "import json;from src.config import load_config;"
                 "print(json.dumps(sorted(load_config().goal_presets)))")
    assert m8 == m11
    rubric = json.loads((ROOT / "rubrics" / "validation_rubrics.json").read_text())
    assert list(rubric["dimensions"]) == SIX


def test_m11_score_ranges_match_m9_score_ranges():
    m9 = run_in("validation", "import json;from src.models import ScoreResult;"
                "p=ScoreResult.model_json_schema()['properties'];"
                "print(json.dumps({k:[[x for x in v.get('anyOf',[v]) if 'minimum' in x][0]['minimum'],"
                "[x for x in v.get('anyOf',[v]) if 'maximum' in x][0]['maximum']] for k,v in p.items() if k in ('score','confidence')}))")
    m11 = run_in("verdict", "import json;from src.models import ScoreInput;"
                 "p=ScoreInput.model_json_schema()['properties'];"
                 "print(json.dumps({k:[p[k]['minimum'],p[k]['maximum']] for k in ('score','confidence')}))")
    assert m9 == m11 == {"score": [0, 5], "confidence": [0, 1]}


M9_PROJECTION = """
import json
from src.models import ScoreResult
from src.projection import to_m11_scores
def sc(d, s, ids=("card_1#c0",)):
    return ScoreResult(dimension=d, score=s, confidence=0.8, evidence_ids=list(ids), reasoning="x")
results = [sc("demand_pain", 3.5), sc("competition", 0), sc("differentiation", 3),
           sc("feasibility", 4.25), ScoreResult(dimension="risk", confidence=0.0,
           reasoning="no evidence", abstained=True), sc("learning", 5)]
print(json.dumps(to_m11_scores(results)))
"""

M11_ACCEPTS = """
import json, sys
from src.config import load_config
from src.engine import evaluate
from src.models import VerdictRequest
scores = json.load(sys.stdin)
req = VerdictRequest.model_validate({
    "goal": "portfolio", "scores": scores,
    "evidence": {"n_sources": 5, "n_platforms": 2, "evidence_ids": ["card_1#c0"]},
    "feasibility": {"estimated_hours": 10, "available_hours": 100},
    "risk_blockers": [], "duplicates": []})
r = evaluate(req, load_config())
print(json.dumps({"verdict": r.verdict,
                  "scores": {s.dimension: [s.status, s.score] for s in r.scores}}))
"""


def test_m9_projection_is_accepted_by_m11_without_changes():
    projection = run_in("validation", M9_PROJECTION)
    assert set(projection) == set(SIX)
    assert projection["risk"] is None
    assert projection["competition"]["score"] == 0.0  # 0 is a score, not an abstention
    out = run_in("verdict", M11_ACCEPTS, stdin=json.dumps(projection))
    assert out["scores"]["competition"] == ["scored", 0.0]
    assert out["scores"]["feasibility"] == ["scored", 4.25]
    assert out["scores"]["risk"] == ["missing", None]
    assert out["verdict"] == "INSUFFICIENT_EVIDENCE"  # abstained risk is never treated as 0
