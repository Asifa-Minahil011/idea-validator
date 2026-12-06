"""Each agent is tested alone, with no orchestrator."""
from src.agents import MockGapAnalyst, MockIdeator, MockSkeptic
from src.agents.base import GapAnalyst, Ideator, Skeptic
from src.checks import effort_model, usable_hours
from src.config import DebateConfig
from src.models import (
    EvidenceItem,
    GapAnalystInput,
    GapRecord,
    IdeatorInput,
    NicheInfo,
    Objection,
    RefineTask,
    SkepticInput,
)

from .helpers import idea, profile, research

CFG = DebateConfig()


def ideator_input(prof=None, res=None, gaps=None, **kw):
    prof, res = prof or profile(), res or research()
    gaps = gaps if gaps is not None else [
        GapRecord(gap_id=g.gap_id, niche=g.niche, description=g.description,
                  evidence_ids=g.evidence_ids, origin="research") for g in res.gaps]
    d = {"round_number": 1, "profile": prof, "research": res, "gaps": gaps, "want_new": 5,
             "usable_hours": usable_hours(prof, CFG), "effort": effort_model(CFG)}
    d.update(kw)
    return IdeatorInput(**d)


def test_protocols_satisfied():
    assert isinstance(MockIdeator(), Ideator) and isinstance(MockGapAnalyst(), GapAnalyst)
    assert isinstance(MockSkeptic(), Skeptic)
    assert MockIdeator.is_mock and MockGapAnalyst.is_mock and MockSkeptic.is_mock


# ---------------- Ideator
def test_ideator_generates_from_gaps_and_is_deterministic():
    a = MockIdeator().generate(ideator_input())
    b = MockIdeator().generate(ideator_input())
    assert a == b and len(a) == 1
    i = a[0]
    assert i.gap_ids == ["g1"] and i.evidence_ids == ["e1#c0", "e2#c0"]
    assert i.generated_by.startswith("mock-")
    assert all(c.evidence_ids for c in i.claims)


def test_ideator_respects_capacity_when_sizing():
    small = ideator_input(prof=profile(hours_per_week=3, weeks_available=10))  # 24 usable
    i = MockIdeator().generate(small)[0]
    assert len(i.core_features) == 1  # cannot shrink below 1; checks will then flag it


def test_ideator_no_gaps_returns_nothing_instead_of_inventing():
    assert MockIdeator().generate(ideator_input(gaps=[])) == []


def test_ideator_niche_filter():
    assert MockIdeator().generate(ideator_input(niche="healthcare")) == []
    assert len(MockIdeator().generate(ideator_input(niche="education"))) == 1


def test_ideator_orders_saturated_niches_last():
    res = research(niches=[NicheInfo(name="a", label="saturated"), NicheInfo(name="b", label="rising")])
    gaps = [GapRecord(gap_id="ga", niche="a", description="gap a", evidence_ids=["e1#c0"], origin="research"),
            GapRecord(gap_id="gb", niche="b", description="gap b", evidence_ids=["e2#c0"], origin="research")]
    out = MockIdeator().generate(ideator_input(res=res, gaps=gaps))
    assert out[0].gap_ids == ["gb"]


def test_ideator_refines_scope_down_for_feasibility():
    prof = profile(hours_per_week=6, weeks_available=10)  # 48 usable
    big = idea(core_features=list("abcd"), estimated_hours=68)
    obj = Objection(category="feasibility", text="too big", source="system", supported=True)
    inp = ideator_input(prof=prof, round_number=2, want_new=0, tasks=[RefineTask(idea=big, objections=[obj])])
    out = MockIdeator().generate(inp)[0]
    assert out.id == big.id and len(out.core_features) == 2  # 20 + 2*12 = 44 <= 48
    assert out.estimated_hours == 44


def test_ideator_refinement_adds_differentiator():
    weak = idea(differentiators=[])
    obj = Objection(category="weak_differentiation", text="none", source="system", supported=True)
    out = MockIdeator().generate(ideator_input(round_number=2, want_new=0,
                                               tasks=[RefineTask(idea=weak, objections=[obj])]))[0]
    assert len(out.differentiators) == 1


# ---------------- Gap analyst
def gap_input(ideas, res=None):
    return GapAnalystInput(round_number=1, profile=profile(), research=res or research(),
                           ideas=ideas, known_gaps=[])


def test_gap_analyst_only_cites_known_evidence():
    res = research()
    known = {e.evidence_id for e in res.evidence}
    out = MockGapAnalyst().analyse(gap_input([idea()], res))
    assert out, "expected findings from matching evidence"
    assert all(set(f.evidence_ids) <= known for f in out)


def test_gap_analyst_empty_research_finds_nothing():
    res = research(evidence=[], gaps=[])
    assert MockGapAnalyst().analyse(gap_input([idea()], res)) == []


def test_gap_analyst_reports_unmet_complaint_without_idea():
    res = research(evidence=[EvidenceItem(evidence_id="x#c0", source="devto",
                                          quote="deploying is painful and slow")])
    out = MockGapAnalyst().analyse(gap_input([], res))
    assert len(out) == 1 and out[0].evidence_ids == ["x#c0"] and out[0].idea_ids == []


# ---------------- Skeptic
def skeptic_input(ideas, hard=None):
    return SkepticInput(round_number=1, is_final_round=False, profile=profile(), research=research(),
                        ideas=ideas, gaps=[], hard_issues=hard or {})


def sys_issue(cat, **details):
    return Objection(category=cat, text=cat, source="system", supported=True, details=details)


def test_skeptic_accepts_clean_idea():
    assert MockSkeptic().assess(skeptic_input([idea()]))[0].verdict == "accept"


def test_skeptic_refines_on_blocking_issue():
    a = MockSkeptic().assess(skeptic_input([idea()], {"idea_1": [sys_issue("feasibility", ratio=1.2)]}))[0]
    assert a.verdict == "refine"


def test_skeptic_rejects_hopeless_cases():
    dup = MockSkeptic().assess(skeptic_input([idea()], {"idea_1": [sys_issue("duplication", similarity=0.95)]}))[0]
    big = MockSkeptic().assess(skeptic_input([idea()], {"idea_1": [sys_issue("feasibility", ratio=3.0)]}))[0]
    assert dup.verdict == big.verdict == "reject"


def test_skeptic_flags_single_platform_with_evidence():
    res = research(evidence=[EvidenceItem(evidence_id="h1#c0", source="hackernews", quote="a"),
                             EvidenceItem(evidence_id="h2#c0", source="hackernews", quote="b")])
    one_platform = idea(evidence_ids=["h1#c0", "h2#c0"])
    inp = SkepticInput(round_number=1, is_final_round=False, profile=profile(), research=res,
                       ideas=[one_platform], gaps=[], hard_issues={})
    obj = MockSkeptic().assess(inp)[0].objections
    assert len(obj) == 1 and obj[0].severity == "minor" and obj[0].evidence_ids == ["h1#c0", "h2#c0"]


def test_skeptic_silent_when_two_platforms():
    a = MockSkeptic().assess(skeptic_input([idea(evidence_ids=["e1#c0", "e2#c0"])]))[0]
    assert a.objections == []
