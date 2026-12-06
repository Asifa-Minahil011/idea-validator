"""Debate orchestration: Ideator -> Gap Analyst -> Skeptic, at most 3 rounds.

Per round (only ideas still "active" take part):
  1. Ideator proposes (round 1) or refines (later rounds).
  2. Code strips invalid evidence ids and unsupported claims.
  3. Gap Analyst links evidence-backed gaps to ideas (findings without valid ids are discarded).
  4. Code checks grounding, hours, compute, differentiation and duplicates.
  5. Skeptic assesses; objections not backed by evidence or by a code-verified fact are discarded.
  6. Decision:
       supported blocking objection + Skeptic "reject"  -> dropped
       supported blocking objection otherwise           -> refine next round (dropped after the last)
       none                                             -> survives
An idea never survives with an unresolved blocking issue; defeated ideas go to `dropped`.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from pydantic import ValidationError

from .agents.base import GapAnalyst, Ideator, Skeptic
from .checks import (
    candidate_similarity,
    effort_model,
    hard_issues,
    split_valid_ids,
    usable_hours,
)
from .config import DebateConfig
from .models import (
    DroppedIdea,
    DuplicateCheck,
    EvidenceItem,
    GapAnalystInput,
    GapFinding,
    GapRecord,
    GenerationRequest,
    GenerationResult,
    HoursReport,
    Idea,
    IdeatorInput,
    Objection,
    RefineTask,
    RoundSummary,
    SkepticAssessment,
    SkepticInput,
    SurvivingIdea,
    TraceEvent,
    make_gap_id,
)
from .text import short

_NICHE_ORDER = {"rising": 0, "flat": 1, "saturated": 2}


class AgentFailure(RuntimeError):
    """An agent raised. The run is aborted rather than returning a half-trusted result."""

    def __init__(self, agent: str, round_number: int, cause: Exception):
        super().__init__(f"{agent} failed in round {round_number}: {cause!r}")
        self.agent, self.round_number, self.cause = agent, round_number, cause


@dataclass
class _State:
    idea: Idea
    status: str = "active"                      # active | surviving | dropped
    refined: bool = False
    blockers: list[Objection] = field(default_factory=list)
    caveats: list[Objection] = field(default_factory=list)
    hours: HoursReport | None = None
    dup: DuplicateCheck | None = None
    survived_round: int = 0
    drop: DroppedIdea | None = None


class DebateOrchestrator:
    def __init__(self, ideator: Ideator, gap_analyst: GapAnalyst, skeptic: Skeptic,
                 config: DebateConfig | None = None):
        self.ideator, self.gap_analyst, self.skeptic = ideator, gap_analyst, skeptic
        self.cfg = config or DebateConfig()

    # ------------------------------------------------------------------ helpers
    def _call(self, agent, method: str, inp, round_number: int):
        try:
            return getattr(agent, method)(inp)
        except Exception as exc:
            raise AgentFailure(getattr(agent, "name", type(agent).__name__), round_number, exc) from exc

    def _coerce(self, raw, model, label: str, warnings: list[str]):
        out = []
        for item in raw or []:
            try:
                out.append(item if isinstance(item, model) else model.model_validate(item))
            except (ValidationError, TypeError) as exc:
                warnings.append(f"Discarded invalid {label} from agent: {short(str(exc), 120)}")
        return out

    # ------------------------------------------------------------------ run
    def run(self, req: GenerationRequest) -> GenerationResult:
        cfg = self.cfg.model_copy(update={"max_rounds": req.max_rounds, "max_ideas": req.max_ideas})
        run_id = req.run_id or f"m8_{uuid.uuid4().hex[:10]}"
        profile, research = req.profile, req.research
        warnings: list[str] = []
        trace: list[TraceEvent] = []
        agents_meta = {"ideator": self.ideator.name, "gap_analyst": self.gap_analyst.name,
                       "skeptic": self.skeptic.name}
        mock = any(getattr(a, "is_mock", False) for a in (self.ideator, self.gap_analyst, self.skeptic))
        if mock:
            warnings.append("Mock agents were used: ideas are deterministic template output "
                            "built from the research text, not AI-generated research.")

        def tr(rnd: int, agent: str, kind: str, summary: str, **data):
            trace.append(TraceEvent(step_id=len(trace) + 1, round=rnd, agent=agent, kind=kind,
                                    summary=summary, data=data))

        def result(status_reason: str, message: str, survivors, dropped, gaps, rounds, rounds_run):
            return GenerationResult(
                run_id=run_id, status="ok" if survivors else "empty", termination_reason=status_reason,
                message=message, rounds_run=rounds_run, max_rounds=cfg.max_rounds, mock_agents=mock,
                agents=agents_meta, survivors=survivors, dropped=dropped, gaps=list(gaps.values()),
                rounds=rounds, warnings=warnings, trace=trace)

        # ---- evidence index (exact ids) ----
        evidence: dict[str, EvidenceItem] = {}
        for e in research.evidence:
            if e.evidence_id in evidence:
                continue
            evidence[e.evidence_id] = e
        if len(evidence) < len(research.evidence):
            warnings.append(f"{len(research.evidence) - len(evidence)} duplicate evidence id(s) ignored.")
        if not evidence:
            tr(0, "orchestrator", "decision", "No evidence supplied; agents not run.")
            return result("no_research",
                          "No research evidence was supplied, so no idea can be justified. "
                          "Nothing was generated.", [], [], {}, [], 0)
        if not research.existing_products:
            warnings.append("No existing_products supplied: duplicate detection only compares ideas "
                            "with each other, not with real products.")

        # ---- validated research gaps ----
        gaps: dict[str, GapRecord] = {}
        for g in research.gaps:
            valid, invalid = split_valid_ids(g.evidence_ids, evidence)
            if not valid:
                warnings.append(f"Research gap discarded (no valid evidence ids): {short(g.description, 60)}")
                continue
            if invalid:
                warnings.append(f"Research gap kept with {len(invalid)} unknown evidence id(s) removed.")
            gid = g.gap_id or make_gap_id(g.description, valid)
            if gid in gaps:
                continue
            gaps[gid] = GapRecord(gap_id=gid, niche=g.niche, description=g.description,
                                  evidence_ids=valid, origin="research")

        states: dict[str, _State] = {}
        rounds: list[RoundSummary] = []
        effort = effort_model(cfg)
        usable = usable_hours(profile, cfg)

        for rnd in range(1, cfg.max_rounds + 1):
            active_ids = [i for i, s in states.items() if s.status == "active"]
            # ---------------- 1. Ideator
            if rnd == 1:
                inp = IdeatorInput(round_number=1, profile=profile, research=research,
                                   gaps=list(gaps.values()), niche=req.niche, focus=req.focus,
                                   want_new=cfg.max_ideas, usable_hours=usable, effort=effort)
                raw = self._call(self.ideator, "generate", inp, rnd)
                cands = self._coerce(raw, Idea, "idea", warnings)
                seen: set[str] = set()
                for idea in cands:
                    if idea.id in seen:
                        warnings.append(f"Duplicate idea id '{idea.id}' from Ideator discarded.")
                        continue
                    seen.add(idea.id)
                    if len(states) >= cfg.max_ideas:
                        warnings.append(f"Ideator returned more than max_ideas={cfg.max_ideas}; extras ignored.")
                        break
                    states[idea.id] = _State(idea=idea)
                tr(rnd, self.ideator.name, "agent_call", f"proposed {len(states)} idea(s)",
                   ids=list(states))
                if not states:
                    tr(rnd, "orchestrator", "decision", "Ideator produced no valid candidates.")
                    return result("no_candidates",
                                  "No candidate ideas could be generated from the available research "
                                  "for this request.", [], [], gaps, rounds, rnd)
            else:
                tasks = [RefineTask(idea=states[i].idea, objections=states[i].blockers + states[i].caveats)
                         for i in active_ids]
                inp = IdeatorInput(round_number=rnd, profile=profile, research=research,
                                   gaps=list(gaps.values()), niche=req.niche, focus=req.focus,
                                   want_new=0, tasks=tasks, usable_hours=usable, effort=effort)
                raw = self._call(self.ideator, "generate", inp, rnd)
                refined = {i.id: i for i in self._coerce(raw, Idea, "refined idea", warnings)}
                for i in active_ids:
                    st = states[i]
                    if i in refined:
                        st.idea = refined[i].model_copy(update={"id": i, "version": st.idea.version + 1})
                        st.refined = True
                    else:
                        warnings.append(f"Ideator did not refine '{i}' in round {rnd}.")
                for i in set(refined) - set(active_ids):
                    warnings.append(f"Ideator returned unknown/inactive idea '{i}'; ignored (no new ideas after round 1).")
                tr(rnd, self.ideator.name, "agent_call", f"refined {len(refined)} idea(s)", ids=list(refined))

            active_ids = [i for i, s in states.items() if s.status == "active"]
            evaluated = list(active_ids)

            # ---------------- 2. strip invalid evidence ids / unsupported claims
            sanitation: dict[str, list[Objection]] = {}
            for i in active_ids:
                st = states[i]
                notes: list[Objection] = []
                valid, invalid = split_valid_ids(st.idea.evidence_ids, evidence)
                kept_claims = []
                removed = 0
                for c in st.idea.claims:
                    cv, _ = split_valid_ids(c.evidence_ids, evidence)
                    if cv:
                        kept_claims.append(c.model_copy(update={"evidence_ids": cv}))
                    else:
                        removed += 1
                if invalid:
                    notes.append(Objection(
                        category="evidence", severity="minor", source="system", supported=True,
                        text=f"Removed {len(invalid)} evidence id(s) not present in the research: "
                             f"{', '.join(invalid[:5])}.",
                        suggestion="Cite only ids returned by the knowledge base."))
                if removed:
                    notes.append(Objection(
                        category="unsupported_assumption", severity="minor", source="system",
                        supported=True,
                        text=f"Removed {removed} claim(s) with no valid evidence id.",
                        suggestion="Back every market claim with an evidence id or leave it out."))
                st.idea = st.idea.model_copy(update={"evidence_ids": valid, "claims": kept_claims})
                sanitation[i] = notes

            # ---------------- 3. Gap Analyst
            new_gaps = 0
            links: dict[str, list[str]] = {i: [] for i in active_ids}
            inp_g = GapAnalystInput(round_number=rnd, profile=profile, research=research,
                                    ideas=[states[i].idea for i in active_ids],
                                    known_gaps=list(gaps.values()))
            findings = self._coerce(self._call(self.gap_analyst, "analyse", inp_g, rnd),
                                    GapFinding, "gap finding", warnings)
            for f in findings:
                valid, _ = split_valid_ids(f.evidence_ids, evidence)
                if not valid:
                    warnings.append(f"Gap finding discarded (no valid evidence ids): {short(f.description, 60)}")
                    continue
                gid = f.gap_id if f.gap_id and f.gap_id not in gaps else make_gap_id(f.description, valid)
                if gid not in gaps:
                    gaps[gid] = GapRecord(gap_id=gid, niche=f.niche, description=f.description,
                                          evidence_ids=valid, origin="gap_analyst")
                    new_gaps += 1
                for iid in f.idea_ids:
                    if iid in links and gid not in links[iid]:
                        links[iid].append(gid)
            tr(rnd, self.gap_analyst.name, "agent_call",
               f"{len(findings)} finding(s), {new_gaps} new gap(s) kept", gaps=len(gaps))

            # ---------------- 4. code checks
            hard: dict[str, list[Objection]] = {}
            dropped_now: list[str] = []
            for i in active_ids:
                st = states[i]
                idea = st.idea
                gap_ids = [g for g in idea.gap_ids if g in gaps]
                unknown = [g for g in idea.gap_ids if g not in gaps]
                gap_ids += [g for g in links[i] if g not in gap_ids]
                if unknown:
                    sanitation[i].append(Objection(
                        category="evidence", severity="minor", source="system", supported=True,
                        text=f"Removed unknown gap id(s): {', '.join(unknown[:5])}.",
                        suggestion="Reference gap ids from the research or Gap Analyst."))
                grounding = list(dict.fromkeys(
                    idea.evidence_ids + [e for g in gap_ids for e in gaps[g].evidence_ids]))
                platforms = len({evidence[e].source for e in grounding})
                st.idea = idea = idea.model_copy(update={"gap_ids": gap_ids})

                # duplicate of a surviving / earlier candidate -> drop immediately
                twin = next((o for o in states.values()
                             if o.idea.id != i and o.status in ("surviving", "active")
                             and (o.status == "surviving" or list(states).index(o.idea.id) < list(states).index(i))
                             and candidate_similarity(idea, o.idea) >= cfg.candidate_dup), None)
                if twin is not None:
                    sim = candidate_similarity(idea, twin.idea)
                    obj = Objection(category="duplication", severity="blocking", source="system",
                                    supported=True, details={"similarity": sim, "other": twin.idea.id},
                                    text=f"Near-identical to candidate '{twin.idea.id}' "
                                         f"({twin.idea.title}), similarity {sim}.",
                                    suggestion="Keep one of the two ideas.")
                    self._drop(st, rnd, "duplicate_candidate", obj.text, [obj])
                    dropped_now.append(i)
                    tr(rnd, "orchestrator", "decision", f"dropped {i}: duplicate of {twin.idea.id}")
                    continue

                issues, st.hours, st.dup = hard_issues(
                    idea, profile, cfg, grounding_evidence=grounding, grounding_platforms=platforms,
                    gap_ids=gap_ids, products=research.existing_products)
                hard[i] = issues + sanitation[i]
                tr(rnd, "orchestrator", "check", f"{i}: {sum(o.severity == 'blocking' for o in issues)} blocking issue(s)",
                   idea=i, hours=st.hours.effective, usable=st.hours.usable, duplicate=st.dup.verdict)

            to_assess = [i for i in active_ids if i not in dropped_now]

            # ---------------- 5. Skeptic
            assessments: dict[str, SkepticAssessment] = {}
            if to_assess:
                inp_s = SkepticInput(round_number=rnd, is_final_round=rnd == cfg.max_rounds,
                                     profile=profile, research=research,
                                     ideas=[states[i].idea for i in to_assess],
                                     gaps=list(gaps.values()), hard_issues=hard)
                for a in self._coerce(self._call(self.skeptic, "assess", inp_s, rnd),
                                      SkepticAssessment, "skeptic assessment", warnings):
                    if a.idea_id in to_assess and a.idea_id not in assessments:
                        assessments[a.idea_id] = a
                tr(rnd, self.skeptic.name, "agent_call", f"assessed {len(assessments)} idea(s)",
                   verdicts={k: v.verdict for k, v in assessments.items()})

            # ---------------- 6. decide
            accepted: list[str] = []
            refine: list[str] = []
            discarded = 0
            for i in to_assess:
                st = states[i]
                a = assessments.get(i)
                sys_objs = hard[i]
                sk_objs: list[Objection] = []
                if a is None:
                    sk_objs.append(Objection(category="other", severity="blocking", source="system",
                                             supported=True, text="Skeptic produced no assessment for this idea.",
                                             suggestion="Re-run the evaluation."))
                else:
                    for o in a.objections:
                        valid, _ = split_valid_ids(o.evidence_ids, evidence)
                        verified = any(s.category == o.category and s.severity == "blocking" for s in sys_objs)
                        if valid or verified:
                            sk_objs.append(o.model_copy(update={"evidence_ids": valid, "supported": True,
                                                                "source": "skeptic"}))
                        else:
                            discarded += 1
                            warnings.append(f"Skeptic objection on '{i}' discarded as unsupported: "
                                            f"{short(o.text, 70)}")
                allobjs = sys_objs + sk_objs
                blockers = [o for o in allobjs if o.severity == "blocking" and o.supported]
                verdict = a.verdict if a else "refine"
                if verdict == "reject" and blockers:
                    self._drop(st, rnd, "rejected_by_skeptic",
                               f"Rejected by Skeptic: {blockers[0].text}", allobjs)
                    tr(rnd, "orchestrator", "decision", f"dropped {i}: skeptic rejection", idea=i)
                elif blockers:
                    st.blockers = blockers
                    st.caveats = [o for o in allobjs if o.severity == "minor" and o.supported]
                    refine.append(i)
                    tr(rnd, "orchestrator", "decision", f"{i}: needs refinement", idea=i,
                       blockers=[o.category for o in blockers])
                else:
                    if verdict == "reject":
                        warnings.append(f"Skeptic rejection of '{i}' ignored: no supported blocking objection.")
                    st.status, st.survived_round = "surviving", rnd
                    st.blockers = []
                    st.caveats = [o for o in allobjs if o.severity == "minor" and o.supported]
                    accepted.append(i)
                    tr(rnd, "orchestrator", "decision", f"{i}: accepted", idea=i)

            rounds.append(RoundSummary(
                round=rnd, evaluated=evaluated, accepted=accepted, needs_refinement=refine,
                dropped=[i for i in evaluated if states[i].status == "dropped"],
                new_gaps=new_gaps, discarded_objections=discarded))
            if not refine:
                break

        # ---- anything still unresolved after the last round is defeated
        leftover = [s for s in states.values() if s.status == "active"]
        for st in leftover:
            top = st.blockers[0].text if st.blockers else "unresolved objections"
            self._drop(st, rounds[-1].round, "unresolved",
                       f"Not resolved within {cfg.max_rounds} round(s): {top}", st.blockers)
            rounds[-1].dropped.append(st.idea.id)
            rounds[-1].needs_refinement = []
        reason = "max_rounds_reached" if leftover else "all_resolved"

        survivors = [self._survivor(s, evidence, gaps) for s in states.values() if s.status == "surviving"]
        dropped = [s.drop for s in states.values() if s.drop]
        msg = (f"{len(survivors)} idea(s) survived {len(rounds)} round(s); {len(dropped)} dropped."
               if survivors else
               f"No idea survived the debate ({len(dropped)} dropped). See `dropped` for reasons.")
        return result(reason, msg, survivors, dropped, gaps, rounds, len(rounds))

    # ------------------------------------------------------------------ outputs
    @staticmethod
    def _drop(st: _State, rnd: int, category: str, reason: str, objs: list[Objection]) -> None:
        st.status = "dropped"
        st.drop = DroppedIdea(idea_id=st.idea.id, title=st.idea.title, last_version=st.idea.version,
                              round_dropped=rnd, category=category, reason=reason, objections=objs)

    def _survivor(self, st: _State, evidence: dict[str, EvidenceItem],
                  gaps: dict[str, GapRecord]) -> SurvivingIdea:
        idea = st.idea
        used_gaps = [gaps[g] for g in idea.gap_ids if g in gaps]
        ev_ids = list(dict.fromkeys(idea.evidence_ids + [e for g in used_gaps for e in g.evidence_ids]))
        ev = [evidence[e] for e in ev_ids]
        platforms = sorted({e.source for e in ev})
        h, d = st.hours, st.dup
        assert h is not None and d is not None
        warnings = [o.text for o in st.caveats]
        if h.missing_skills:
            warnings.append(f"Requires skills the student does not list: {', '.join(h.missing_skills)} "
                            f"(learning time included in the estimate).")
        if d.verdict == "no_reference_products":
            warnings.append("Not compared with any existing product (none supplied).")
        expl = (f"Survived round {st.survived_round}"
                f"{f' after refinement (v{idea.version})' if st.refined else ''}. "
                f"Grounded in {len(ev)} evidence item(s) from {len(platforms)} platform(s) "
                f"({', '.join(platforms)}) and {len(used_gaps)} gap(s). "
                f"Needs about {h.effective:g} h of {h.usable:g} usable h "
                f"({h.capacity_total:g} h total). "
                + (f"Closest existing product: {d.closest_product} (similarity {d.similarity}, "
                   f"{d.verdict.replace('_', ' ')})." if d.closest_product else
                   "No existing products to compare with."))
        return SurvivingIdea(idea=idea, explanation=expl, evidence=ev, gaps=used_gaps, hours=h,
                             duplicate_check=d, caveats=st.caveats, warnings=warnings,
                             rounds_to_survive=st.survived_round, refined=st.refined)
