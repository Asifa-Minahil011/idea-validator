# M11 Verdict Engine

Deterministic, LLM-free. Same input + same config = same output. Business logic is in `src/engine.py`; `src/main.py` is a thin FastAPI wrapper. Config: `config/verdict.yaml` (path via `VERDICT_CONFIG`, mounted from a ConfigMap in k8s). Schemas: `schemas/verdict.schema.json` (regenerate: `python -m src.export_schema`).

## Run / test
```bash
cd services/verdict
pip install -r requirements-dev.txt
pytest -q                      # or: pytest services/verdict -q  from repo root
ruff check . && mypy src
uvicorn src.main:app --port 8000
```
Run this service's tests separately from `services/tools` (both use a top-level `src` package).

## How a verdict is calculated
1. **Gates, in order** (all four are reported; the first one that is not `pass` decides):
   evidence (>=3 sources on >=2 platforms, ids cited) -> `INSUFFICIENT_EVIDENCE`;
   feasibility (estimated hours <= available hours x ratio) -> `NO-GO` with hours gap;
   risk (no legal/safety blocker) -> `NO-GO`, blocker named;
   duplicate (same-feature product exists and Differentiation < 3) -> `NO-GO`, product named.
   A gate whose input is missing is `unknown` and gives `INSUFFICIENT_EVIDENCE` (never a silent pass).
2. **Weighted score** = sum(weight x score) / 5 -> 0..100. Weights come from the goal preset or a request override; both must name the six dimensions and sum to 100.
3. **Confidence** = 0.7 x mean dimension confidence + 0.3 x min(1, sources/5). Below 0.5 -> `INSUFFICIENT_EVIDENCE`. It measures input reliability, not idea quality.
4. **Verdict**: score >= T_go and no floor breach -> `GO`; score >= T_no -> `PIVOT` (weakest dimension named; floor breach also lands here); else `NO-GO`. The score is rounded to `score_decimals` before comparing.
5. **Missing scores**: an absent/`null` score, or a score with no evidence ids, is an abstention -> `INSUFFICIENT_EVIDENCE`. It is never treated as 0. Out-of-range, non-numeric, NaN or bool scores are rejected (HTTP 422).
6. **Sensitivity**: re-runs the whole decision (gates included) with each weight x1.2 / x0.8 (rest rescaled pro rata) and the weakest score +/-1 (14 runs). Any flip -> `BORDERLINE`, else `STABLE`. Only run when all six scores are usable.
7. **What-if / what would make GO**: searches score increases (grid `what_if.step`, <= `max_changed_dimensions` dims, max 5) in order of total increase (ties: fewer dims, then includes the weakest dimension). Every candidate is fully re-evaluated, so gates, floors, weights and T_go are respected. If GO is unreachable with every score at 5 (failed evidence/feasibility/risk gate, missing score, low confidence) it returns `achievable: false` with the blockers. If the baseline is already GO but BORDERLINE, the target is a *stable* GO.

## API
`POST /verdict` (also `GET /health`, `GET /ready`)
```json
{"idea_id":"idea_5","version":1,"run_id":"run_90","goal":"portfolio",
 "scores":{"demand_pain":{"score":3.5,"confidence":0.8,"evidence_ids":["card_8f21#c2"]},
           "competition":{"score":2.0,"confidence":0.8,"evidence_ids":["card_77a1#c0"]},
           "differentiation":{"score":3.0,"confidence":0.8,"evidence_ids":["card_77a1#c1"]},
           "feasibility":{"score":4.0,"confidence":0.8,"evidence_ids":["card_1#c0"]},
           "risk":{"score":3.5,"confidence":0.8,"evidence_ids":["card_2#c0"]},
           "learning":{"score":4.5,"confidence":0.8,"evidence_ids":["card_3#c0"]}},
 "evidence":{"n_sources":5,"n_platforms":2,"evidence_ids":["card_8f21#c2","card_77a1#c0"]},
 "feasibility":{"estimated_hours":80,"available_hours":120},
 "risk_blockers":[], "duplicates":[], "include_suggestions":false}
```
Response (abridged): `verdict`, `weighted_score`, `scores[6]`, `gates[4]` (+ `gate_summary`, `decisive_gate`), `confidence{value,factors,explanation}`, `stability`, `sensitivity{runs,flipped,results,explanation}`, `evidence_references`, `weights`, `weights_source`, `thresholds`, `config_version`, `engine_version`, `reasons`, `explanation`, `what_would_make_go`. Optional `weights` (custom, sum 100) replaces the preset.

`POST /whatif`: `{"verdict_input": <same as /verdict>, "changes": {"competition": {"score": 3.0}}, "require_stable": null}` -> `original_verdict`, `modified_scores`, `modified_weighted_score`, `modified_gates`, `new_verdict`, `new_stability`, `reaches_go`, `explanation`, and a full `modified` verdict. A change may carry `confidence`/`evidence_ids`; required only for a dimension that had no score. With empty `changes` it returns a `suggestion` (smallest change to GO).

Errors: 422 for schema violations (FastAPI format) and for engine input errors (`{"error":"invalid_input","message":...}`, e.g. unknown goal). A bad config stops the service at startup.

## Config fields (`config/verdict.yaml`)
`goal_presets`, `thresholds{t_go,t_no}`, `floors` (per dimension, `null` = none), `evidence_gate`, `feasibility_gate.hours_fit_ratio`, `duplicate_gate.min_differentiation_to_override`, `confidence{dimension_weight,source_weight,sources_for_full_credit,min_confidence}`, `sensitivity{weight_delta,score_delta,score_target,max_flips_for_stable}`, `what_if{step,max_changed_dimensions,max_options}`, `score_decimals`, `config_version`. Validated on load (presets sum to 100, `t_no < t_go`, confidence weights sum to 1, floors in 0..5, no unknown keys).

## Provisional assumptions
Numbers marked `[course]` in the YAML are the *starting values* from the course description (5.2/5.3), not team-approved finals; tune them (Guide Sec. 10). Not in any document and therefore provisional: `hours_fit_ratio` 1.0, `score_target: weakest`, `what_if.*`, `score_decimals` 2, the "evidence ids required" rule scope, and the YES/NO shape of gate inputs (`risk_blockers`, `duplicates` are lists produced by M9).

## Ambiguities
- Task brief lists Learning and Portfolio Value separately and merges Competition/Differentiation; the project docs (weights, worked example, Guide JSON) use six dims `demand_pain, competition, differentiation, feasibility, risk, learning` (learning = "learning and portfolio value"). The docs are followed; Differentiation must be separate for the duplicate gate.
- Docs say sensitivity moves the "least confident" score; the brief says "weakest". Default is lowest score (matches the Guide's 14 runs); switch with `score_target`.
- Verdict wire value is `INSUFFICIENT_EVIDENCE` (Guide Sec. 2.3).
- Worked example (Sec. 5.4) read as: 70.5 GO -> feasibility weight -20% gives 69.87 (PIVOT, so the card says GO, BORDERLINE) -> Competition 2.0 -> 3.0 gives 73.5 (73.07 under the same weight change) = stable GO. With the +/-1 weakest-score run the baseline is BORDERLINE for further reasons (4 of 14 runs flip). Tested in `test_worked_example_70_5_to_69_9_to_73_5`.
- Gate inputs (hours, blockers, duplicates) are not specified in the docs; they are explicit request fields. Hours: `available_hours` = `hours_per_week x weeks_available x team_size` (`hours_per_week` is per person, as in M8's `HoursReport.capacity_total`). M11 applies its own `hours_fit_ratio` (default 1.0); M8's `usable` already includes M8's 0.8 margin, so pass `capacity_total` to avoid applying a margin twice. Unconfirmed with M3.
- Floor breach with a score below T_no is `NO-GO` (follows Figure 4); the text alone could read as PIVOT.

## Integration (Person C)
Call `POST /verdict` with M9's six scores plus the evidence/gate inputs and the profile goal; store `config_version` and `engine_version` and include them in cache keys. `INSUFFICIENT_EVIDENCE` carries `reasons` for U10. Pass `include_suggestions: true` for U7, then re-run scorers and call `/verdict` again for version 2. Dockerfile expects the ConfigMap at `/app/config/verdict.yaml` (not built or run here). Challenge penalties (-0.5 / -0.1 confidence) belong to M12/M3 and are not in M11.
