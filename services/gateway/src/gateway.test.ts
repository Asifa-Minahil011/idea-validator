import { describe, expect, it } from "vitest";
import request from "supertest";
import "./patchAsync";
import { createApp } from "./app";
import { verdictKey } from "./cache";
import { mockVerdict, weightedScore, PRESETS } from "./mock";

describe("cache key", () => {
  it("changes when profile version or rubric version changes", () => {
    const a = verdictKey("my idea", 1, "r1", "u1");
    expect(verdictKey("my idea", 2, "r1", "u1")).not.toBe(a);
    expect(verdictKey("my idea", 1, "r2", "u1")).not.toBe(a);
    expect(verdictKey("  MY IDEA ", 1, "r1", "u1")).toBe(a);
  });
});

describe("weighted score (worked example from the brief)", () => {
  it("gives 70.5 for the portfolio example", () => {
    const s = { demand_pain: 3.5, competition: 2.0, differentiation: 3.0, feasibility: 4.0, risk: 3.5, learning: 4.5 };
    expect(weightedScore(s, PRESETS.portfolio)).toBe(70.5);
  });
});

describe("mock verdict", () => {
  it("is deterministic", () => {
    const p = { user_id: "u", skills: [], hours_per_week: 10, weeks_available: 8, team_size: 1, compute: "laptop", goal: "portfolio", interests: [], version: 1 } as const;
    expect(mockVerdict("same idea", p as never, "r1").score).toBe(mockVerdict("same idea", p as never, "r1").score);
  });
});

describe("mock INSUFFICIENT EVIDENCE trigger", () => {
  it("returns an abstaining verdict with a failed evidence gate for [thin] ideas", () => {
    const p = { user_id: "u", skills: [], hours_per_week: 10, weeks_available: 8, team_size: 1, compute: "laptop", goal: "portfolio", interests: [], version: 1 } as const;
    const v = mockVerdict("an obscure idea [thin]", p as never, "r1");
    expect(v.verdict).toBe("INSUFFICIENT_EVIDENCE");
    expect(v.gates.evidence).toMatch(/^fail/);
    expect(v.scores.every((s) => s.evidence_ids.length === 0)).toBe(true);
  });
});

describe("http", () => {
  const app = createApp();
  it("/health is ok", async () => {
    const r = await request(app).get("/health");
    expect(r.status).toBe(200);
  });
  it("/metrics is served", async () => {
    const r = await request(app).get("/metrics");
    expect(r.status).toBe(200);
    expect(r.text).toContain("cache_hits_total");
  });
  it("rejects protected routes without token", async () => {
    expect((await request(app).get("/profile")).status).toBe(401);
  });
  it("validates register input", async () => {
    const r = await request(app).post("/auth/register").send({ email: "nope", password: "x" });
    expect(r.status).toBe(400);
  });
  it("blocks internal endpoints without the internal token", async () => {
    expect((await request(app).post("/internal/runs/x/events").send({})).status).toBe(403);
  });
});
