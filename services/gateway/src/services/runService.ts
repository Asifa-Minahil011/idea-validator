import { randomUUID } from "crypto";
import type { Response } from "express";
import { config } from "../config";
import { cacheGet, cacheSet, verdictKey } from "../cache";
import { approvalsTotal, runCostUsd, runsTotal, verdictsTotal } from "../metrics";
import { mockVerdict } from "../mock";
import { ideasRepo } from "../repositories/ideas";
import { db } from "../db";
import { runStore } from "../runStore";
import { emitTrace } from "../traceClient";
import { ProgressEvent, Profile, Run, Verdict } from "../types";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export const getRun = (id: string) => runStore.get(id);

export async function emit(runId: string, ev: ProgressEvent): Promise<void> {
  const full = { ...ev, ts: ev.ts ?? new Date().toISOString() };
  if (full.cost_usd) runCostUsd.inc(full.cost_usd);
  if (full.type === "approval_request") await runStore.update(runId, { status: "waiting" });
  emitTrace({
    run_id: runId,
    agent: full.agent ?? "gateway",
    kind: full.type === "llm_call" ? "llm_call" : full.type === "tool_call" ? "tool_call" : "decision",
    tool: full.tool,
    input: { type: full.type },
    output: full.detail,
    tokens_in: full.tokens,
    cost_usd: full.cost_usd,
    latency_ms: full.latency_ms,
    cache_hit: full.cache_hit,
  });
  await runStore.pushEvent(runId, full);
}

/**
 * Stream a run to one SSE client. State lives in Redis, so any replica can serve it, and a reconnecting
 * client gets every past event first. Writes are serialised so events are never sent twice or out of order.
 */
export async function stream(runId: string, res: Response): Promise<void> {
  let next = 0;
  let closed = false;
  let chain: Promise<void> = Promise.resolve();
  let unsub: () => void = () => undefined;

  const finish = () => {
    if (closed) return;
    closed = true;
    unsub();
    res.write(`event: end\ndata: {}\n\n`);
    res.end();
  };

  const flush = () => {
    chain = chain.then(async () => {
      if (closed) return;
      const evs = await runStore.events(runId, next);
      for (const e of evs) {
        res.write(`data: ${JSON.stringify(e)}\n\n`);
        next += 1;
      }
      const meta = await runStore.get(runId);
      if (meta && (meta.status === "done" || meta.status === "error")) {
        // make sure the final events written just before the status change were sent
        const rest = await runStore.events(runId, next);
        for (const e of rest) {
          res.write(`data: ${JSON.stringify(e)}\n\n`);
          next += 1;
        }
        finish();
      }
    });
  };

  res.on("close", () => {
    closed = true;
    unsub();
  });
  unsub = await runStore.subscribe(runId, flush);
  flush();
}

export async function complete(runId: string, result: unknown): Promise<void> {
  const run = await runStore.get(runId);
  if (!run) return;
  try {
    if (run.kind === "validate" && run.versionId) {
      const v = result as Verdict;
      v.run_id = runId;
      v.idea_id = run.ideaId;
      await ideasRepo.saveVerdict(run.versionId, runId, v);
      verdictsTotal.inc({ verdict: v.verdict });
      emitTrace({ run_id: runId, agent: "verdict_engine", kind: "decision", tool: "verdict", output: { verdict: v.verdict, score: v.score, confidence: v.confidence } });
    } else if (run.kind === "discover") {
      const items = ((result as { ideas?: { title: string; reason: string; verdict: Verdict }[] }).ideas) ?? [];
      for (const it of items) {
        const id = await ideasRepo.create(run.userId, it.title, "generated");
        const ver = await ideasRepo.addVersion(id, `${it.title}: ${it.reason}`);
        it.verdict.idea_id = id;
        await ideasRepo.saveVerdict(ver.id, runId, it.verdict);
        verdictsTotal.inc({ verdict: it.verdict.verdict });
        emitTrace({ run_id: runId, agent: "verdict_engine", kind: "decision", tool: "verdict", output: { verdict: it.verdict.verdict, score: it.verdict.score } });
      }
    }
    await db().query("UPDATE traces_index SET status='done' WHERE run_id=$1", [runId]);
  } catch (e) {
    await emit(runId, { type: "error", detail: `persist failed: ${(e as Error).message}` });
  }
  await emit(runId, { type: "done", detail: "run complete" });
  // result and status last: a client that sees "done" can read the result straight away
  await runStore.update(runId, { result, status: "done" });
  await runStore.signalEnd(runId);
}

export async function startRun(opts: {
  userId: string;
  kind: "discover" | "validate";
  profile: Profile;
  idea?: string;
  niche?: string;
}): Promise<Run> {
  const run: Run = { id: `run_${randomUUID().slice(0, 8)}`, userId: opts.userId, kind: opts.kind, status: "running" };
  runsTotal.inc({ kind: opts.kind });
  await db().query("INSERT INTO traces_index(run_id) VALUES ($1)", [run.id]).catch(() => undefined);

  let key: string | undefined;
  let cached: Verdict | null = null;
  if (opts.kind === "validate" && opts.idea) {
    run.ideaId = await ideasRepo.create(opts.userId, opts.idea.slice(0, 80), "own");
    const ver = await ideasRepo.addVersion(run.ideaId, opts.idea);
    run.versionId = ver.id;
    // Cache key includes profile version and rubric version.
    key = verdictKey(opts.idea, opts.profile.version, config.rubricVersion, opts.userId);
    cached = await cacheGet<Verdict>(key);
    if (cached) run.cacheHit = true;
    emitTrace({ run_id: run.id, agent: "gateway", kind: "decision", tool: "cache_lookup", cache_hit: !!cached });
  }
  await runStore.create(run);

  if (cached) {
    await emit(run.id, { type: "message", agent: "gateway", detail: `cache hit (${key})`, cache_hit: true });
    void complete(run.id, { ...cached, cache_hit: true });
  } else {
    void dispatch(run, opts, key);
  }
  return run;
}

async function dispatch(run: Run, opts: { profile: Profile; idea?: string; niche?: string }, cacheKey?: string) {
  try {
    if (config.orchestratorUrl) {
      const r = await fetch(`${config.orchestratorUrl}/runs`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ run_id: run.id, kind: run.kind, profile: opts.profile, idea: opts.idea, niche: opts.niche }),
      });
      if (!r.ok) throw new Error(`orchestrator ${r.status}`);
      // B pushes events and the result back via /internal/runs/:id/*
      return;
    }
    await mockRun(run, opts, cacheKey);
  } catch (e) {
    await runStore.update(run.id, { status: "error" });
    await emit(run.id, { type: "error", detail: (e as Error).message });
    await runStore.signalEnd(run.id);
  }
}

async function mockRun(run: Run, opts: { profile: Profile; idea?: string; niche?: string }, cacheKey?: string) {
  const budget = config.budgetUsd;
  let spent = 0;
  const step = async (agent: string, type: string, detail: string, tool?: string, cost = 0.002) => {
    const t0 = Date.now();
    await sleep(500);
    spent += cost;
    await emit(run.id, { type, agent, tool, detail, cost_usd: cost, spent_usd: Math.round(spent * 1e4) / 1e4, budget_usd: budget, tokens: 600, latency_ms: Date.now() - t0 });
  };
  if (run.kind === "validate") {
    const text = opts.idea ?? "";
    await step("orchestrator", "agent_start", "Validate workflow started");
    await step("evidence", "tool_call", "retrieved 12 cards from 3 sources", "search_kb");
    if (text.includes("[deep]")) {
      const waiting = runStore.waitDecision(run.id);
      await emit(run.id, {
        type: "approval_request",
        agent: "orchestrator",
        detail: "Deep search would exceed the budget",
        approval: { approval_id: "ap_1", action: "deep_search", est_cost_usd: 0.05 },
        spent_usd: spent,
        budget_usd: budget,
      });
      const decision = await waiting;
      await runStore.update(run.id, { status: "running" });
      await db().query("INSERT INTO approvals(run_id, action, decision) VALUES ($1,'deep_search',$2)", [run.id, decision]).catch(() => undefined);
      await emit(run.id, { type: "message", agent: "orchestrator", detail: `deep search ${decision}d` });
    }
    await Promise.all(
      ["demand_scorer", "competition_scorer", "feasibility_scorer", "risk_scorer"].map((a) => step(a, "llm_call", `${a} scored`, undefined, 0.001)),
    );
    await step("verdict_engine", "tool_call", "gates, weighted score, sensitivity", "verdict");
    const v = mockVerdict(text, opts.profile, run.id);
    if (cacheKey) await cacheSet(cacheKey, v);
    await complete(run.id, v);
  } else {
    await step("orchestrator", "agent_start", "Discover workflow started");
    await step("niche_analyst", "tool_call", "picked rising niches", "niches");
    await step("ideator", "llm_call", "proposed 3 ideas citing gap evidence");
    await step("skeptic", "llm_call", "argued against each idea; none defeated");
    const titles = ["Study-plan generator for exams", "Local-language code explainer", "Receipt-to-budget tracker"];
    const ideas = titles.map((t) => ({ title: t, reason: "MOCK gap: users complain existing tools are slow", verdict: mockVerdict(t, opts.profile, run.id) }));
    ideas.sort((a, b) => b.verdict.score - a.verdict.score);
    await complete(run.id, { ideas });
  }
}

export async function decide(runId: string, decision: "approve" | "decline"): Promise<boolean> {
  approvalsTotal.inc({ decision });
  // Works whichever replica runs the mock: the waiting run listens on a Redis channel.
  if (await runStore.sendDecision(runId, decision)) return true;
  if (config.orchestratorUrl) {
    const r = await fetch(`${config.orchestratorUrl}/runs/${runId}/approve`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ approval_id: "ap_1", decision }),
    });
    return r.ok;
  }
  return false;
}

export async function answer(runId: string, body: unknown): Promise<boolean> {
  if (!config.orchestratorUrl) return true;
  const r = await fetch(`${config.orchestratorUrl}/runs/${runId}/answer`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return r.ok;
}
