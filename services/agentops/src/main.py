"""M13 AgenticOps: traces, budgets, registry, drift reports and the dashboard."""
import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, ConfigDict

from . import budget, drift, registry, stats, store

app = FastAPI(title="agentops", version="0.1.0")

TRACES = Counter("agentops_trace_records_total", "Trace records written", ["kind", "agent"])
COST = Counter("agentops_cost_usd_total", "Cost recorded in traces")
LATENCY = Histogram("agentops_latency_ms", "Latency per agent", ["agent"], buckets=[50, 100, 300, 1000, 3000, 10000, 30000])
CACHE = Counter("agentops_cache_total", "Cache lookups seen in traces", ["result"])
FALLBACKS = Counter("agentops_fallbacks_total", "Fallbacks to the hosted model")
APPROVALS = Counter("agentops_approvals_total", "Approval requests seen")
INJECTIONS = Counter("agentops_blocked_injections_total", "Blocked prompt-injection attempts")
BUDGET_DENIED = Counter("agentops_budget_denied_total", "Budget checks that said stop")
DRIFT_FLAGS = Gauge("agentops_drift_flags", "Number of active drift flags")


class TraceRecord(BaseModel):
    model_config = ConfigDict(extra="allow")
    run_id: str
    step_id: int | None = None
    parent_step: int | None = None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: Any = None
    output: Any = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    retries: int | None = None
    model: str | None = None
    cache_hit: bool | None = None
    fallback: bool | None = None
    error: str | None = None
    ts: str | None = None


class BudgetRequest(BaseModel):
    run_id: str
    tokens: int = 0
    pages: int = 0
    steps: int = 0
    cost_usd: float = 0.0


class IngestionStats(BaseModel):
    model_config = ConfigDict(extra="allow")
    run_id: str
    source: str
    added: int = 0
    dropped: int = 0
    total_cards: int | None = None
    newest_card_date: str | None = None
    niche_counts: dict[str, int] = {}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, Any]:
    try:
        store.trace_dir()
        drift.drift_dir()
    except OSError as e:
        raise HTTPException(503, f"storage not writable: {e}")
    return {"storage": True}


@app.get("/metrics")
def metrics() -> Response:
    DRIFT_FLAGS.set(len(drift.report()["flags"]))
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/trace", status_code=201)
def post_trace(rec: TraceRecord) -> dict[str, Any]:
    d = rec.model_dump()
    saved = store.append(d)
    TRACES.labels(kind=rec.kind, agent=rec.agent).inc()
    if rec.cost_usd:
        COST.inc(rec.cost_usd)
    if rec.latency_ms is not None:
        LATENCY.labels(agent=rec.agent).observe(rec.latency_ms)
    if rec.cache_hit is not None:
        CACHE.labels(result="hit" if rec.cache_hit else "miss").inc()
    if rec.fallback:
        FALLBACKS.inc()
    if isinstance(rec.input, dict) and rec.input.get("type") == "approval_request":
        APPROVALS.inc()
    if rec.tool == "injection_blocked":
        INJECTIONS.inc()
    return {"run_id": rec.run_id, "step_id": saved["step_id"]}


@app.get("/runs/{run_id}/trace")
def get_trace(run_id: str) -> dict[str, Any]:
    recs = store.read(run_id)
    if not recs:
        raise HTTPException(404, "no trace for this run")
    return {"run_id": run_id, "count": len(recs), "usage": budget.usage(run_id), "records": recs}


@app.get("/budget/limits")
def budget_limits() -> dict[str, float]:
    return budget.limits()


@app.post("/budget/check")
def budget_check(req: BudgetRequest) -> dict[str, Any]:
    out = budget.check(req.run_id, req.tokens, req.pages, req.steps, req.cost_usd)
    if not out["ok"]:
        BUDGET_DENIED.inc()
    return out


@app.get("/registry")
def get_registry() -> dict[str, Any]:
    return {"version": registry.combined_version(), "items": registry.scan()}


@app.post("/drift/ingestion", status_code=201)
def post_ingestion(s: IngestionStats) -> dict[str, Any]:
    drift.record_ingestion(s.model_dump())
    return drift.report()


@app.get("/drift/report")
def drift_report() -> dict[str, Any]:
    return drift.report()


@app.post("/drift/baseline")
def drift_baseline() -> dict[str, Any]:
    """Freeze the current verdict distribution as the reference for later shift checks."""
    return drift.save_baseline()


@app.get("/stats")
def get_stats() -> dict[str, Any]:
    return stats.compute()


DASHBOARD = """<!doctype html><html><head><meta charset="utf-8"><title>AgenticOps dashboard</title>
<style>body{font-family:system-ui,sans-serif;background:#f6f7f9;color:#1b1f24;margin:0;padding:16px}
h1{margin:0 0 12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.tile{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px}.tile b{display:block;font-size:24px}
.tile span{color:#6b7280;font-size:13px}.card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:12px 16px;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:5px;border-bottom:1px solid #e5e7eb}
.bar{background:#dbeafe;height:14px;border-radius:3px}.ok{color:#15803d}.bad{color:#b91c1c}</style></head><body>
<h1>AgenticOps dashboard</h1><div class="grid" id="tiles"></div>
<div class="card"><h3>Latency per agent (ms)</h3><table id="lat"></table></div>
<div class="card"><h3>Verdict distribution</h3><table id="ver"></table></div>
<div class="card"><h3>Drift report</h3><div id="drift"></div></div>
<script>
const fmt=(v,d=4)=>v===null||v===undefined?'n/a':(typeof v==='number'?+v.toFixed(d):v);
async function load(){
 const [s,d]=await Promise.all([fetch('stats').then(r=>r.json()),fetch('drift/report').then(r=>r.json())]);
 const t=[['Runs traced',s.runs],['Cost per verdict (USD)',fmt(s.cost_per_verdict_usd)],['Total cost (USD)',fmt(s.total_cost_usd)],
  ['Cache hit rate',s.cache_hit_rate===null?'n/a':Math.round(s.cache_hit_rate*100)+'%'],['Fallbacks',s.fallbacks],
  ['Approvals',s.approvals],['Blocked injections',s.blocked_injections]];
 document.getElementById('tiles').innerHTML=t.map(x=>`<div class="tile"><b>${x[1]}</b><span>${x[0]}</span></div>`).join('');
 const la=Object.entries(s.latency_ms_per_agent);
 document.getElementById('lat').innerHTML='<tr><th>Agent</th><th>avg</th><th>p95</th><th>n</th></tr>'+(la.length?la.map(([a,v])=>`<tr><td>${a}</td><td>${v.avg}</td><td>${v.p95}</td><td>${v.n}</td></tr>`).join(''):'<tr><td colspan=4>no data yet</td></tr>');
 const ve=Object.entries(s.verdicts),tot=ve.reduce((a,[,n])=>a+n,0)||1;
 document.getElementById('ver').innerHTML=ve.length?ve.map(([k,n])=>`<tr><td>${k}</td><td>${n}</td><td style="width:50%"><div class="bar" style="width:${100*n/tot}%"></div></td></tr>`).join(''):'<tr><td>no verdicts yet</td></tr>';
 document.getElementById('drift').innerHTML=`<p>Status: <b class="${d.status==='ok'?'ok':'bad'}">${d.status}</b> &middot; cards: ${fmt(d.total_cards,0)} &middot; ingestions: ${d.ingestions_recorded}</p>`+
  (d.flags.length?'<ul>'+d.flags.map(f=>`<li class="bad">${f}</li>`).join('')+'</ul>':'<p>No drift flags.</p>')+
  '<table><tr><th>Source</th><th>Newest card</th><th>Age (days)</th><th>Added</th><th>Dropped</th></tr>'+
  Object.entries(d.freshness).map(([k,v])=>`<tr><td>${k}</td><td>${fmt(v.newest_card_date)}</td><td class="${v.stale?'bad':''}">${fmt(v.age_days,0)}</td><td>${fmt(v.added,0)}</td><td>${fmt(v.dropped,0)}</td></tr>`).join('')+'</table>'+
  `<p>Verdict shift vs baseline: ${fmt(d.verdict_distribution.shift_total_variation)} (threshold ${d.verdict_distribution.threshold})</p>`;
}
load();setInterval(load,5000);
</script></body></html>"""


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> str:
    return DASHBOARD


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "agentops", "dashboard": "dashboard", "env_trace_dir": os.getenv("TRACE_DIR", "traces")}
