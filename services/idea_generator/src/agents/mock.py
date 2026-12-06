"""Deterministic, rule-based stand-ins for the three agents.

THESE ARE NOT AI AND DO NOT DO RESEARCH. They recombine the text of the research bundle
with fixed templates so the debate pipeline, API and tests can run with no model and no
network. Every result produced with them is flagged `mock_agents: true`.
"""
from __future__ import annotations

import re

from ..models import (
    Claim,
    GapAnalystInput,
    GapFinding,
    GapRecord,
    Idea,
    IdeatorInput,
    Objection,
    RefineTask,
    SkepticAssessment,
    SkepticInput,
)
from ..text import short, tokens

_COMPLAINT = re.compile(
    r"\b(wish|frustrat\w*|annoying|tedious|painful|struggl\w*|slow|missing|no way to|hate|"
    r"too expensive|pain point|manual\w*)\b", re.IGNORECASE)
_NICHE_ORDER = {"rising": 0, None: 1, "flat": 1, "saturated": 2}
_FEATURE_TEMPLATES = [
    "Capture and track: {s}", "Guided workflow addressing: {s}", "Shareable summary export",
    "Progress dashboard", "Reminders and notifications", "Collaboration view",
]


def _idea_tokens(i: Idea) -> frozenset[str]:
    return tokens(" ".join([i.title, i.summary, *i.core_features]))


class MockIdeator:
    name = "mock-ideator@v0"
    is_mock = True

    # -------------------------------------------------------------- round 1
    def generate(self, inp: IdeatorInput) -> list[Idea]:
        if inp.tasks:
            return [self._refine(t, inp) for t in inp.tasks]
        gaps = list(inp.gaps)
        if inp.niche:
            gaps = [g for g in gaps if inp.niche.lower() in g.niche.lower()]
        label = {n.name.lower(): n.label for n in inp.research.niches}
        gaps.sort(key=lambda g: _NICHE_ORDER.get(label.get(g.niche.lower()), 1))
        ideas = []
        for n, g in enumerate(gaps[: inp.want_new], start=1):
            ideas.append(self._from_gap(f"idea_{n}", g, inp))
        return ideas

    def _n_features(self, inp: IdeatorInput, n_missing: int) -> int:
        e = inp.effort
        room = inp.usable_hours - e.base_hours - e.hours_per_missing_skill * n_missing
        return max(1, min(4, int(room // e.hours_per_feature)))

    def _from_gap(self, idea_id: str, g: GapRecord, inp: IdeatorInput) -> Idea:
        s = short(g.description, 60)
        niche = g.niche or (inp.profile.interests[0] if inp.profile.interests else "general")
        skills = inp.profile.skills[:2]
        nf = self._n_features(inp, 0)
        feats = [t.format(s=s) for t in _FEATURE_TEMPLATES[:nf]]
        quote_claims = []
        for eid in g.evidence_ids[:1]:
            ev = next((e for e in inp.research.evidence if e.evidence_id == eid), None)
            if ev and ev.quote:
                quote_claims.append(Claim(text=f"{eid} reports: {short(ev.quote, 120)}",
                                          evidence_ids=[eid]))
        return Idea(
            id=idea_id, title=f"{niche.title()} gap-closer: {short(g.description, 40)}",
            summary=f"Addresses an unmet need found in the research: {g.description}",
            target_user=f"People working in {niche}", core_features=feats,
            differentiators=[f"Built around the documented gap: {short(g.description, 80)}"],
            gap_ids=[g.gap_id], evidence_ids=list(g.evidence_ids), claims=quote_claims,
            required_skills=skills, compute_needed="laptop",
            estimated_hours=inp.effort.estimate(len(feats), 0),
            rationale=f"Template idea scoped for a {inp.profile.goal} project with "
                      f"{inp.usable_hours:g} usable hours (mock agent).",
            generated_by=self.name)

    # -------------------------------------------------------------- refinement
    def _refine(self, task: RefineTask, inp: IdeatorInput) -> Idea:
        idea = task.idea
        cats = {o.category for o in task.objections if o.severity == "blocking"}
        upd: dict = {}
        feats = list(idea.core_features)
        missing = [s for s in idea.required_skills if s not in inp.profile.skills]

        if "feasibility" in cats:
            while len(feats) > 1 and inp.effort.estimate(len(feats), len(missing)) > inp.usable_hours:
                feats.pop()
        if cats & {"weak_differentiation", "duplication"}:
            gap = next((g for g in inp.gaps if g.gap_id in idea.gap_ids), None)
            focus = short(gap.description, 80) if gap else idea.title
            upd["differentiators"] = [*idea.differentiators,
                                      f"Narrowed to the specific gap: {focus} (round {inp.round_number})"]
            if "duplication" in cats:
                niche = (gap.niche if gap and gap.niche else "niche")
                feats = [f"{niche} specific: {f}" for f in feats]
        if "evidence" in cats:
            it = _idea_tokens(idea)
            extra = [e.evidence_id for e in inp.research.evidence
                     if e.evidence_id not in idea.evidence_ids
                     and len(it & tokens(f"{e.name or ''} {e.quote}")) >= 2][:3]
            upd["evidence_ids"] = [*idea.evidence_ids, *extra]
            known = [g.gap_id for g in inp.gaps if set(g.evidence_ids) & set(upd["evidence_ids"])]
            upd["gap_ids"] = list(dict.fromkeys([*idea.gap_ids, *known[:1]]))

        upd["core_features"] = feats
        upd["estimated_hours"] = inp.effort.estimate(len(feats), len(missing))
        upd["generated_by"] = self.name
        return idea.model_copy(update=upd)


class MockGapAnalyst:
    name = "mock-gap-analyst@v0"
    is_mock = True

    def analyse(self, inp: GapAnalystInput) -> list[GapFinding]:
        findings: list[GapFinding] = []
        for idea in inp.ideas:
            it = _idea_tokens(idea)
            scored = []
            for ev in inp.research.evidence:
                et = tokens(f"{ev.name or ''} {ev.quote}")
                overlap = len(it & et)
                complaint = bool(_COMPLAINT.search(ev.quote))
                if overlap >= 2 or (overlap >= 1 and complaint):
                    scored.append((overlap + (1 if complaint else 0), ev))
            scored.sort(key=lambda x: -x[0])
            top = [ev for _, ev in scored[:3]]
            if top:
                findings.append(GapFinding(
                    niche="", idea_ids=[idea.id], evidence_ids=[e.evidence_id for e in top],
                    description="Related evidence items describe a need or complaint: "
                                + " | ".join(short(e.quote or e.name or "", 70) for e in top)))
        # unmet needs not yet covered by any known gap or finding
        covered = {i for g in inp.known_gaps for i in g.evidence_ids}
        covered |= {i for f in findings for i in f.evidence_ids}
        extra = [e for e in inp.research.evidence
                 if e.evidence_id not in covered and _COMPLAINT.search(e.quote)][:3]
        for e in extra:
            findings.append(GapFinding(description=f"Unaddressed complaint: {short(e.quote, 120)}",
                                       evidence_ids=[e.evidence_id]))
        return findings


class MockSkeptic:
    name = "mock-skeptic@v0"
    is_mock = True

    def assess(self, inp: SkepticInput) -> list[SkepticAssessment]:
        out = []
        for idea in inp.ideas:
            issues = inp.hard_issues.get(idea.id, [])
            blocking = [o for o in issues if o.severity == "blocking"]
            own: list[Objection] = []

            ev = {e.evidence_id: e for e in inp.research.evidence}
            platforms = {ev[i].source for i in idea.evidence_ids if i in ev}
            if len(platforms) == 1 and len(idea.evidence_ids) >= 2:
                own.append(Objection(
                    category="unsupported_assumption", severity="minor",
                    text=f"All cited evidence comes from one platform ({next(iter(platforms))}); "
                         "the demand may be specific to that community.",
                    suggestion="Look for the same problem on a second platform.",
                    evidence_ids=list(idea.evidence_ids[:3])))

            reject = any(
                (o.category == "duplication" and float(o.details.get("similarity") or 0) >= 0.85)
                or (o.category == "feasibility" and float(o.details.get("ratio") or 0) >= 2.0)
                for o in blocking)
            if reject:
                verdict, why = "reject", "Cannot be justified or scoped for this student as proposed."
            elif blocking:
                verdict, why = "refine", "Blocking issues can be fixed by refinement."
            else:
                verdict, why = "accept", "No blocking weakness found by the rule set."
            out.append(SkepticAssessment(idea_id=idea.id, verdict=verdict, objections=own, summary=why))
        return out


def build_mock_agents() -> tuple[MockIdeator, MockGapAnalyst, MockSkeptic]:
    return MockIdeator(), MockGapAnalyst(), MockSkeptic()
