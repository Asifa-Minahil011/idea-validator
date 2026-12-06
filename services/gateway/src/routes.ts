import { Router } from "express";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import { z } from "zod";
import { config } from "./config";
import { authLimiter, requireAuth, requireInternal, runLimiter, validate } from "./middleware";
import { ideasRepo } from "./repositories/ideas";
import { profilesRepo, usersRepo } from "./repositories/users";
import * as runs from "./services/runService";
import { challenge, compare, whatIf } from "./services/ideaService";

export const router = Router();

const credsSchema = z.object({ email: z.string().email().max(200), password: z.string().min(8).max(200) });
const profileSchema = z.object({
  skills: z.array(z.string().min(1).max(50)).max(30),
  hours_per_week: z.number().int().min(1).max(100),
  weeks_available: z.number().int().min(1).max(104),
  team_size: z.number().int().min(1).max(20),
  compute: z.enum(["laptop", "free_gpu", "paid"]),
  goal: z.enum(["startup", "portfolio", "course_project"]),
  interests: z.array(z.string().min(1).max(50)).max(30),
});
const ideaSchema = z.object({ idea: z.string().min(10).max(4000) });
const discoverSchema = z.object({ niche: z.string().max(100).optional() });

const sign = (id: string) => jwt.sign({ sub: id }, config.jwtSecret, { expiresIn: "12h" });

// ---- auth
router.post("/auth/register", authLimiter, validate(credsSchema), async (req, res) => {
  try {
    const u = await usersRepo.create(req.body.email.toLowerCase(), await bcrypt.hash(req.body.password, 10));
    res.status(201).json({ token: sign(u.id), user: u });
  } catch (e) {
    if ((e as { code?: string }).code === "23505") return res.status(409).json({ error: "email already registered" });
    throw e;
  }
});

router.post("/auth/login", authLimiter, validate(credsSchema), async (req, res) => {
  const u = await usersRepo.byEmail(req.body.email.toLowerCase());
  if (!u || !(await bcrypt.compare(req.body.password, u.hash))) return res.status(401).json({ error: "bad credentials" });
  res.json({ token: sign(u.id), user: { id: u.id, email: u.email } });
});

// ---- profile
router.get("/profile", requireAuth, async (req, res) => {
  res.json(await profilesRepo.get(req.userId!));
});
router.put("/profile", requireAuth, validate(profileSchema), async (req, res) => {
  res.json(await profilesRepo.update(req.userId!, req.body));
});

// ---- runs
router.post("/discover", requireAuth, runLimiter, validate(discoverSchema), async (req, res) => {
  const profile = (await profilesRepo.get(req.userId!))!;
  const run = await runs.startRun({ userId: req.userId!, kind: "discover", profile, niche: req.body.niche });
  res.status(202).json({ run_id: run.id });
});

router.post("/validate", requireAuth, runLimiter, validate(ideaSchema), async (req, res) => {
  const profile = (await profilesRepo.get(req.userId!))!;
  const run = await runs.startRun({ userId: req.userId!, kind: "validate", profile, idea: req.body.idea });
  res.status(202).json({ run_id: run.id, idea_id: run.ideaId, cache_hit: !!run.cacheHit });
});

async function ownRun(req: { userId?: string; params: Record<string, string> }) {
  const run = await runs.getRun(req.params.id);
  return run && run.userId === req.userId ? run : undefined;
}

router.get("/runs/:id", requireAuth, async (req, res) => {
  const run = await ownRun(req);
  if (!run) return res.status(404).json({ error: "run not found" });
  res.json({ id: run.id, kind: run.kind, status: run.status, idea_id: run.ideaId, cache_hit: !!run.cacheHit, result: run.result });
});

// Live progress via Server-Sent Events. EventSource cannot set headers, so ?token= is accepted.
router.get("/runs/:id/events", requireAuth, async (req, res) => {
  const run = await ownRun(req);
  if (!run) return res.status(404).json({ error: "run not found" });
  res.set({ "content-type": "text/event-stream", "cache-control": "no-cache", connection: "keep-alive", "x-accel-buffering": "no" });
  res.flushHeaders();
  await runs.stream(run.id, res);
});

router.post("/runs/:id/answer", requireAuth, async (req, res) => {
  if (!(await ownRun(req))) return res.status(404).json({ error: "run not found" });
  res.json({ ok: await runs.answer(req.params.id, req.body) });
});
router.post("/runs/:id/approve", requireAuth, validate(z.object({ decision: z.enum(["approve", "decline"]) })), async (req, res) => {
  if (!(await ownRun(req))) return res.status(404).json({ error: "run not found" });
  res.json({ ok: await runs.decide(req.params.id, req.body.decision) });
});

// ---- ideas
router.get("/ideas", requireAuth, async (req, res) => res.json(await ideasRepo.list(req.userId!)));
router.get("/ideas/:id/versions", requireAuth, async (req, res) => res.json(await ideasRepo.versions(req.userId!, req.params.id)));
router.get("/compare", requireAuth, async (req, res) => {
  const a = String(req.query.a ?? "");
  const b = String(req.query.b ?? "");
  if (!a || !b) return res.status(400).json({ error: "a and b required" });
  res.json(await compare(req.userId!, a, b));
});
router.post(
  "/ideas/:id/challenge",
  requireAuth,
  validate(z.object({ claim_id: z.string().max(100), dimension: z.string().max(50) })),
  async (req, res) => res.json(await challenge(req.userId!, req.params.id, req.body.claim_id, req.body.dimension)),
);
router.post(
  "/ideas/:id/whatif",
  requireAuth,
  validate(z.object({ change: z.string().min(3).max(500), dimension: z.string().max(50).optional() })),
  async (req, res) => res.json(await whatIf(req.userId!, req.params.id, req.body.change, req.body.dimension)),
);

// ---- internal: orchestrator (B) pushes progress and results here
router.post("/internal/runs/:id/events", requireInternal, async (req, res) => {
  await runs.emit(req.params.id, req.body);
  res.json({ ok: true });
});
router.post("/internal/runs/:id/result", requireInternal, async (req, res) => {
  await runs.complete(req.params.id, req.body);
  res.json({ ok: true });
});
