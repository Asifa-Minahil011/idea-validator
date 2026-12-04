import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import budget, drift, eval_harness, registry, replay, stats, store
from src.main import app


@pytest.fixture(autouse=True)
def dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.setenv("DRIFT_DIR", str(tmp_path / "drift"))
    monkeypatch.setenv("REGISTRY_DIRS", str(tmp_path / "rubrics"))
    monkeypatch.delenv("BUDGETS_PATH", raising=False)
    store.reset_for_tests()
    return tmp_path


client = TestClient(app)


def rec(run="run_1", **kw):
    base = {"run_id": run, "agent": "orchestrator", "kind": "tool_call", "tool": "search_kb"}
    base.update(kw)
    return base


# ---------- traces
def test_trace_roundtrip_assigns_step_ids():
    assert client.post("/trace", json=rec(output={"n": 3})).json()["step_id"] == 1
    assert client.post("/trace", json=rec(tool="fetch")).json()["step_id"] == 2
    r = client.get("/runs/run_1/trace").json()
    assert r["count"] == 2
    assert [x["step_id"] for x in r["records"]] == [1, 2]


def test_trace_rejects_bad_kind_and_missing_run_is_404():
    assert client.post("/trace", json=rec(kind="nonsense")).status_code == 422
    assert client.get("/runs/unknown/trace").status_code == 404


def test_run_id_cannot_escape_trace_dir(dirs):
    client.post("/trace", json=rec(run="../../evil"))
    assert not (dirs / "evil.jsonl").exists()
    assert len(list((dirs / "traces").glob("*.jsonl"))) == 1


def test_half_written_line_does_not_break_reads():
    client.post("/trace", json=rec())
    with store._path("run_1").open("a") as f:
        f.write('{"broken": ')
    assert len(store.read("run_1")) == 1


# ---------- budgets
def test_budget_ok_then_stop():
    client.post("/trace", json=rec(cost_usd=0.06, tokens_in=1000, tokens_out=200))
    ok = client.post("/budget/check", json={"run_id": "run_1", "cost_usd": 0.02}).json()
    assert ok["ok"] and ok["action"] == "continue"
    over = client.post("/budget/check", json={"run_id": "run_1", "cost_usd": 0.05}).json()
    assert not over["ok"] and over["exceeded"] == ["cost_usd"] and over["action"] == "stop_and_ask_user"


def test_budget_counts_pages_and_steps(tmp_path, monkeypatch):
    f = tmp_path / "b.json"
    f.write_text(json.dumps({"max_pages": 2, "max_steps": 5}))
    monkeypatch.setenv("BUDGETS_PATH", str(f))
    for _ in range(2):
        client.post("/trace", json=rec(tool="fetch"))
    assert budget.usage("run_1")["pages"] == 2
    res = budget.check("run_1", pages=1)
    assert "pages" in res["exceeded"]


# ---------- replay
def test_replay_default_walks_all_recorded_tool_calls():
    client.post("/trace", json=rec(tool="search_kb", output=["a"]))
    client.post("/trace", json=rec(tool="fetch", output="page"))
    client.post("/trace", json=rec(kind="llm_call", tool=None, cost_usd=0.001))
    out = replay.replay("run_1")
    assert out["tool_calls_recorded"] == 2 and out["tool_calls_replayed"] == 2
    assert out["network_calls_made"] == 0


def test_replay_entry_gets_recorded_results_in_order():
    client.post("/trace", json=rec(tool="search_kb", output=["card_1"]))
    client.post("/trace", json=rec(tool="fetch", output="html"))

    def entry(tools, _records):
        return [tools.call("search_kb"), tools.call("fetch")]

    assert replay.replay("run_1", entry)["entry_result"] == [["card_1"], "html"]


def test_replay_detects_changed_behaviour():
    client.post("/trace", json=rec(tool="search_kb"))

    def entry(tools, _records):
        tools.call("search_kb")
        tools.call("fetch")  # never recorded

    with pytest.raises(replay.ReplayMismatch):
        replay.replay("run_1", entry)


# ---------- stats and dashboard
def test_cost_per_verdict_and_counters():
    client.post("/trace", json=rec(run="a", cost_usd=0.02, latency_ms=100, cache_hit=False))
    client.post("/trace", json=rec(run="a", kind="decision", tool="verdict", output={"verdict": "GO"}))
    client.post("/trace", json=rec(run="b", cost_usd=0.04, latency_ms=300, cache_hit=True, fallback=True))
    client.post("/trace", json=rec(run="b", kind="decision", tool="verdict", output={"verdict": "NO-GO"}))
    client.post("/trace", json=rec(run="b", kind="decision", tool="injection_blocked"))
    client.post("/trace", json=rec(run="b", kind="decision", tool=None, input={"type": "approval_request"}))
    s = stats.compute()
    assert s["cost_per_verdict_usd"] == 0.03
    assert s["cache_hit_rate"] == 0.5 and s["fallbacks"] == 1
    assert s["blocked_injections"] == 1 and s["approvals"] == 1
    assert s["verdicts"] == {"GO": 1, "NO-GO": 1}
    assert s["latency_ms_per_agent"]["orchestrator"]["avg"] == 200.0


def test_dashboard_and_metrics_are_served():
    assert "AgenticOps dashboard" in client.get("/dashboard").text
    assert "agentops_trace_records_total" in client.get("/metrics").text


# ---------- drift
def test_drift_flags_stale_source_and_thin_niche():
    old = (date.today() - timedelta(days=30)).isoformat()
    client.post(
        "/drift/ingestion",
        json={"run_id": "i1", "source": "hn", "added": 10, "newest_card_date": old, "total_cards": 100, "niche_counts": {"devtools": 80, "pets": 3}},
    )
    r = client.get("/drift/report").json()
    assert r["status"] == "drift"
    assert any("hn is stale" in f for f in r["flags"])
    assert r["niche_coverage"]["thin_niches"] == ["pets"]


def test_drift_ok_when_fresh_and_covered():
    client.post(
        "/drift/ingestion",
        json={"run_id": "i1", "source": "hn", "newest_card_date": date.today().isoformat(), "total_cards": 100, "niche_counts": {"devtools": 80}},
    )
    assert client.get("/drift/report").json()["status"] == "ok"


def test_verdict_distribution_shift_detected():
    for i in range(4):
        client.post("/trace", json=rec(run=f"g{i}", kind="decision", tool="verdict", output={"verdict": "GO"}))
    client.post("/drift/baseline")
    for i in range(8):
        client.post("/trace", json=rec(run=f"n{i}", kind="decision", tool="verdict", output={"verdict": "NO-GO"}))
    r = client.get("/drift/report").json()
    assert r["verdict_distribution"]["shift_total_variation"] > 0.2
    assert any("verdict distribution shifted" in f for f in r["flags"])


def test_total_variation_bounds():
    same = drift.distribution({"GO": 2, "NO-GO": 2})
    assert drift.total_variation(same, same) == 0
    assert drift.total_variation(drift.distribution({"GO": 1}), drift.distribution({"NO-GO": 1})) == 1


# ---------- registry
def test_registry_version_changes_when_a_rubric_changes(dirs):
    d = dirs / "rubrics"
    d.mkdir()
    f = d / "demand_pain.yaml"
    f.write_text("dimension: demand_pain\nversion: 3\n")
    v1 = registry.combined_version()
    assert registry.scan()[0]["declared_version"] == "3"
    f.write_text("dimension: demand_pain\nversion: 4\n")
    assert registry.combined_version() != v1


# ---------- eval harness maths
def test_confusion_and_false_go_reporting():
    pairs = [("GO", "GO"), ("NO-GO", "GO"), ("NO-GO", "NO-GO"), ("GO", "PIVOT"), ("PIVOT", "GO")]
    s = eval_harness.summarise(pairs)
    assert s["n"] == 5 and s["agreement"] == 0.4
    assert s["false_go"] == 2 and s["false_go_on_human_nogo"] == 1 and s["missed_go"] == 1
    assert s["confusion"]["NO-GO"]["GO"] == 1


def test_sample_labelled_set_is_loadable():
    here = Path(__file__).resolve().parent.parent
    rows = eval_harness.load_set(str(here / "eval" / "labelled.sample.jsonl"))
    assert len(rows) >= 5 and {r["human_verdict"] for r in rows} <= set(eval_harness.LABELS)
