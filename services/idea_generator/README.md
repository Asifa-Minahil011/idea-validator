# M8 Idea Generator

Three agents debate candidate project ideas for a student profile, for **at most 3 rounds**.
Only ideas that survive are returned, each with its evidence and an explanation. Defeated ideas
are listed separately in `dropped`, with the reason. M8 is **stateless** (M3 stores results) and does
**not** decide GO / NO-GO: survivors are passed to Validate (M9 to M11).

> **Status: the agents are deterministic mocks.** No LLM is wired in yet. Mock agents recombine the
> text of the research bundle with fixed templates. They are not AI research, and every response
> says so (`mock_agents: true` plus a warning). The debate, validation and API are real and tested.

## Run

```bash
cd services/idea_generator
pip install -r requirements-dev.txt
python -m pytest -q                      # 99 tests, no network, no API keys
uvicorn src.main:app --port 8000         # then POST /generate
curl -s -X POST localhost:8000/generate -H 'content-type: application/json' -d @examples/request.json
```
Run tests from this folder: every service uses the package name `src`, so do not run two services'
tests in one pytest call. Env: `M8_AGENT_MODE` (default and only value: `mock`).

## Workflow

```
request (profile + research)           research empty? -> stop, nothing generated ("no_research")
  Round r = 1..max_rounds (max 3), only "active" ideas take part:
   1 Ideator      round 1: propose candidates. Later rounds: refine each active idea (no new ideas)
   2 code         strip evidence ids that do not exist, remove claims without valid evidence
   3 Gap Analyst  evidence-backed gaps linked to ideas; findings with no valid evidence id discarded
   4 code         grounding, hours, compute, differentiation, duplicates (vs products and vs candidates)
   5 Skeptic      accept / refine / reject, with objections
   6 decide       supported blocking objection + reject  -> DROPPED
                  supported blocking objection otherwise -> refine next round
                  none                                   -> SURVIVES (not re-argued later)
  after the last round, anything still unresolved is DROPPED ("unresolved")
```
What the Skeptic can and cannot do:
* An objection counts only if it cites **valid evidence ids** or repeats a problem **the code
  independently found** (same category). Otherwise it is discarded and logged (M12 philosophy).
* A rejection needs at least one supported blocking objection, else it is ignored (with a warning).
* The Skeptic cannot accept an idea the code has blocked. Code checks always win.

Hard rules enforced in code (`src/checks.py`), whatever an agent says:

| Rule | Blocking? |
|---|---|
| Idea tied to at least 1 gap, and at least `min_evidence_per_idea` (2) valid evidence ids (own + gap's) | yes |
| Fewer than 3 items / 2 platforms (M11's evidence gate would fail) | warning only |
| Effective hours <= `hours_per_week x weeks x team_size x 0.8`. Effective = max(agent estimate, `20 + 12 x features + 15 x missing skills`) | yes |
| `compute_needed` not above the student's compute (`laptop < free_gpu < paid`) | yes |
| At least one differentiator | yes |
| Duplicate of an existing product (text similarity, feature overlap, same user) | yes |
| Differentiator can rescue a moderate overlap, only if features are not copied and a gap backs it | reported as a caveat |
| Near-identical to another candidate | drop immediately (first one kept) |
| Invalid evidence id / claim without evidence | stripped and reported (caveat) |

Thresholds live in `src/config.py` (`DebateConfig`); justify any change in a decision record.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health`, `GET /ready` | liveness / readiness (`503` if the agent mode is unavailable) |
| `POST /generate` | run the debate. `422` bad input, `502` an agent failed, `503` agents unavailable |

Request (`examples/request.json`, abbreviated):
```json
{ "profile": {"skills": ["python","react","sql"], "hours_per_week": 8, "weeks_available": 10,
              "team_size": 1, "compute": "laptop", "goal": "portfolio", "interests": ["education"]},
  "research": {"evidence": [{"evidence_id": "demo_c3#c0", "source": "github", "quote": "..."}],
               "gaps": [{"niche": "devtools", "description": "...", "evidence_ids": ["demo_c3#c0"]}],
               "existing_products": [{"name": "NoteCards", "summary": "...", "core_features": ["..."]}]},
  "niche": null, "max_ideas": 3, "max_rounds": 3 }
```
Response (`examples/response.json`, real output, abbreviated). The sample data is **fictional**:
```json
{ "status": "ok", "termination_reason": "all_resolved", "rounds_run": 1, "max_rounds": 3,
  "mock_agents": true,
  "message": "2 idea(s) survived 1 round(s); 0 dropped.",
  "survivors": [{
    "idea": {"id": "idea_1", "version": 1, "gap_ids": ["gap_799755b1","gap_685495b3"],
             "evidence_ids": ["demo_c3#c0","demo_c4#c0"], "estimated_hours": 56.0, "...": "..."},
    "explanation": "Survived round 1. Grounded in 3 evidence item(s) from 3 platform(s) (devto, github, hackernews) and 2 gap(s). Needs about 56 h of 64 usable h (80 h total). Closest existing product: NoteCards (similarity 0.0, clear).",
    "hours": {"effective": 56.0, "usable": 64.0, "fits": true, "shortfall": 0.0},
    "duplicate_check": {"verdict": "clear", "closest_product": "NoteCards"},
    "evidence": ["... full EvidenceItem objects with quote, source, url ..."],
    "caveats": [], "warnings": [] }],
  "dropped": [],
  "warnings": ["Mock agents were used: ...",
               "Research gap discarded (no valid evidence ids): A made-up gap citing evidence that does not exist"] }
```
A defeated idea looks like this (400 h idea, 80 usable h, never shrunk by the Ideator):
```json
{ "idea_id": "idea_1", "category": "unresolved", "round_dropped": 3,
  "reason": "Not resolved within 3 round(s): Needs about 400 h but only 80 usable h are available (100 h total, 80% margin): over by 320 h." }
```
Empty outcomes are normal results (`status: "empty"`): `no_research` (agents are not even called),
`no_candidates`, or all ideas dropped (`termination_reason` plus `dropped[].reason` explain why).
Survivors are **not ranked**; ranking is a Validate / M11 concern.

## Agent interfaces (`src/agents/base.py`)

`Ideator.generate(IdeatorInput) -> list[Idea]`, `GapAnalyst.analyse(GapAnalystInput) -> list[GapFinding]`,
`Skeptic.assess(SkepticInput) -> list[SkepticAssessment]`. Synchronous, stateless, pydantic in and out.
The orchestrator re-validates everything an agent returns (invalid items are discarded with a
warning; an exception aborts the run). To add an LLM agent, implement one protocol, treat research
text as data not instructions, and cite only provided evidence ids. Each agent is tested alone
(`tests/test_mock_agents.py`); the orchestrator is tested with scripted agents (`tests/helpers.py`).

## Integration requirements

**Person A (M6 / M7 / ingestion):**
* Send `research.evidence` = items from M6 `POST /search` (`evidence_id`, `source`, `quote`; extra fields ignored).
  `evidence_id` is matched **exactly**; M8 cannot cite anything not in this list.
* Send `research.gaps` from M7. An M7 `gaps` row (`niche, card_id, snippet`) maps with
  `GapInput.from_m7_row(niche, card_id, snippet)` (-> evidence id `card_id#c0`; confirm that chunk exists in M6).
* Send `research.existing_products` (name, summary, ideally `core_features` and `target_user`) built from KB cards.
  Without it, duplicate detection against real products is skipped (disclosed in `warnings`).
* Optional `research.niches` (M7 label rising/flat/saturated) orders gaps.

**Person C (profile / platform / gateway):**
* Send the guide 2.1 profile. `hours_per_week` is **per person**; `team_size` multiplies it.
* Call `POST /generate` from the orchestrator (M3), never from the browser. Add a Deployment, Service, `/health` and `/ready`
  probes; image listens on 8000. Set requests/limits from `kubectl top`. Needs no Redis, DB, or internet,
  so it must **not** get egress (NetworkPolicy default deny).
* Forward `trace` events to M13 `POST /trace` (shape is close to guide 2.3 but not identical; adapt in M3).
* Show `mock_agents` and `warnings` in the UI until real agents exist.

**M11 owner (no coupling, nothing imported):** survivors go to Validate as ideas, not verdicts. M8 emits no
GO/NO-GO and has no import of M11. Align on: capacity formula and margin (feasibility gate), and evidence
gate (M8 only warns below 3 items / 2 platforms).

## Assumptions to confirm
* `hours_per_week` per person; 20% safety margin; effort heuristic constants (20 h base, 12 h per feature,
  15 h per missing skill) are starting values, not measured.
* Unsupported claims and unknown evidence ids are **stripped**, not fatal, if the idea is still grounded.
* No new ideas are accepted after round 1 (refinement only).

## Known limitations
* Agents are mocks; idea quality is template-level. The mock Gap Analyst matches by word overlap and can
  attach loosely related evidence (e.g. from another niche).
* Duplicate detection is lexical (word overlap). It catches renamed copies, not clever paraphrases;
  embedding similarity from M6 would be better.
* The effort estimate is a heuristic floor, not a measurement.
* Differentiators are accepted as text; only the code checks and the Skeptic judge whether they are real.
* No timeouts or retries around agents yet (M3's job; an agent exception aborts the run with `502`).
* Not covered by CI yet (no workflow exists in the repo); no Docker build was run in the authoring environment.
