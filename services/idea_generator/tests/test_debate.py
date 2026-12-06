import pytest
from src.agents import build_mock_agents
from src.debate import AgentFailure, DebateOrchestrator
from src.models import Claim, ExistingProduct, GapFinding, Objection, SkepticAssessment

from .helpers import (
    Boom,
    ScriptedGapAnalyst,
    ScriptedIdeator,
    ScriptedSkeptic,
    idea,
    profile,
    request,
    research,
)


def run(ideator, gap=None, skeptic=None, **req):
    return DebateOrchestrator(ideator, gap or ScriptedGapAnalyst(), skeptic or ScriptedSkeptic()).run(request(**req))


# ------------------------------------------------------------- normal flow
def test_normal_generation_with_mock_agents_is_flagged_mock():
    res = DebateOrchestrator(*build_mock_agents()).run(request())
    assert res.status == "ok" and res.mock_agents is True
    assert any("Mock agents" in w for w in res.warnings)
    s = res.survivors[0]
    assert s.evidence and all(e.evidence_id in {"e1#c0", "e2#c0", "e3#c0"} for e in s.evidence)
    assert s.hours.fits and "Survived round 1" in s.explanation
    assert res.termination_reason == "all_resolved" and res.rounds_run == 1


def test_clean_scripted_idea_survives_and_agents_flag_real():
    res = run(ScriptedIdeator([idea()]))
    assert [s.idea.id for s in res.survivors] == ["idea_1"] and res.mock_agents is False
    assert res.dropped == []


def test_agents_are_called_in_order_each_round():
    ideator, gap, sk = ScriptedIdeator([idea()]), ScriptedGapAnalyst(), ScriptedSkeptic()
    run(ideator, gap, sk)
    assert len(ideator.calls) == len(gap.calls) == len(sk.calls) == 1


# ------------------------------------------------------------- empty / invalid
def test_empty_research_runs_no_agents_and_returns_nothing():
    ideator = ScriptedIdeator([idea()])
    res = run(ideator, research=research(evidence=[], gaps=[]))
    assert res.status == "empty" and res.termination_reason == "no_research"
    assert res.survivors == [] and ideator.calls == []
    assert "No research" in res.message


def test_ideator_returns_nothing():
    res = run(ScriptedIdeator([]))
    assert res.termination_reason == "no_candidates" and res.status == "empty"


def test_invalid_agent_output_is_discarded_not_crashed():
    bad = {"id": "x", "title": "t"}  # missing required fields
    res = run(ScriptedIdeator([bad, idea()]))
    assert [s.idea.id for s in res.survivors] == ["idea_1"]
    assert any("Discarded invalid idea" in w for w in res.warnings)


def test_agent_exception_aborts_run():
    with pytest.raises(AgentFailure) as e:
        run(Boom())
    assert e.value.round_number == 1


# ------------------------------------------------------------- evidence
def test_idea_without_evidence_ids_is_dropped():
    res = run(ScriptedIdeator([idea(evidence_ids=[], gap_ids=[])]))
    assert res.survivors == [] and res.dropped[0].category == "unresolved"
    assert "evidence" in res.dropped[0].reason.lower() or "gap" in res.dropped[0].reason.lower()


def test_fabricated_evidence_ids_are_stripped_and_reported():
    res = run(ScriptedIdeator([idea(evidence_ids=["e1#c0", "e2#c0", "FAKE#c9"])]))
    s = res.survivors[0]
    assert "FAKE#c9" not in s.idea.evidence_ids
    assert any("FAKE#c9" in c.text for c in s.caveats)


def test_idea_citing_only_fabricated_ids_cannot_survive():
    res = run(ScriptedIdeator([idea(evidence_ids=["FAKE#c1", "FAKE#c2"], gap_ids=["nope"])]))
    assert res.survivors == [] and len(res.dropped) == 1


def test_unsupported_claims_are_removed():
    claims = [Claim(text="Everyone hates X", evidence_ids=[]),
              Claim(text="Export is slow", evidence_ids=["e1#c0"]),
              Claim(text="Made up stat", evidence_ids=["FAKE#c1"])]
    res = run(ScriptedIdeator([idea(claims=claims)]))
    s = res.survivors[0]
    assert [c.text for c in s.idea.claims] == ["Export is slow"]
    assert any("2 claim" in c.text for c in s.caveats)


def test_gap_finding_without_valid_evidence_is_discarded():
    f = GapFinding(description="invented opportunity", evidence_ids=["FAKE#c1"], idea_ids=["idea_1"])
    res = run(ScriptedIdeator([idea(gap_ids=[], evidence_ids=["e1#c0"])]), gap=ScriptedGapAnalyst([f]))
    assert res.gaps and all(g.description != "invented opportunity" for g in res.gaps)
    assert any("Gap finding discarded" in w for w in res.warnings)
    assert res.survivors == []  # still no gap, only 1 evidence


def test_valid_gap_finding_grounds_an_idea():
    f = GapFinding(description="new need", evidence_ids=["e1#c0", "e3#c0"], idea_ids=["idea_1"])
    res = run(ScriptedIdeator([idea(gap_ids=[], evidence_ids=["e1#c0"])]), gap=ScriptedGapAnalyst([f]))
    s = res.survivors[0]
    assert s.gaps[0].origin == "gap_analyst" and len(s.evidence) == 2


def test_research_gap_with_unknown_evidence_is_discarded():
    res = run(ScriptedIdeator([]), research=research(gaps=[
        {"description": "ghost", "evidence_ids": ["FAKE#c1"]}]))
    assert res.gaps == [] and any("Research gap discarded" in w for w in res.warnings)


# ------------------------------------------------------------- capacity
def test_hours_violation_is_never_recommended():
    big = idea(estimated_hours=400)
    res = run(ScriptedIdeator([big]))  # scripted ideator never shrinks it
    assert res.survivors == []
    d = res.dropped[0]
    assert d.category == "unresolved" and "over by 320 h" in d.reason
    assert res.rounds_run == 3  # given every chance to shrink, then dropped


def test_hours_violation_fixed_by_refinement_survives_as_v2():
    def shrink(task, inp):
        return task.idea.model_copy(update={"core_features": ["a", "b"], "estimated_hours": 44})
    res = run(ScriptedIdeator([idea(estimated_hours=120, core_features=list("abcdefgh"))], refine=shrink))
    s = res.survivors[0]
    assert s.refined and s.idea.version == 2 and s.rounds_to_survive == 2
    assert res.rounds_run == 2 and res.termination_reason == "all_resolved"


def test_solo_student_vs_team_same_idea_different_outcome():
    i = idea(estimated_hours=150, core_features=["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"])
    solo = run(ScriptedIdeator([i]), profile=profile(hours_per_week=2))
    team = run(ScriptedIdeator([i]), profile=profile(hours_per_week=20, team_size=2))
    assert solo.survivors == [] and len(team.survivors) == 1


def test_compute_requirement_blocks():
    res = run(ScriptedIdeator([idea(compute_needed="paid")]))
    assert res.survivors == []


# ------------------------------------------------------------- duplicates
PRODUCT = ExistingProduct(name="SlideTrack", summary="Track which lecture slides were reviewed",
                          core_features=["slide checklist", "review reminders", "progress chart"],
                          target_user="university students")


def test_renamed_copy_of_existing_product_is_dropped():
    copy = idea(title="SlideTrack")
    res = run(ScriptedIdeator([copy]), research=research(existing_products=[PRODUCT]))
    assert res.survivors == []
    d = res.dropped[0]
    assert d.idea_id == "idea_1" and d.category == "unresolved"
    assert "SlideTrack" in d.reason and any(o.category == "duplication" for o in d.objections)


def test_duplicate_candidates_keep_only_first():
    a, b = idea("idea_1"), idea("idea_2")
    res = run(ScriptedIdeator([a, b]))
    assert [s.idea.id for s in res.survivors] == ["idea_1"]
    assert res.dropped[0].idea_id == "idea_2" and res.dropped[0].category == "duplicate_candidate"


def test_missing_existing_products_is_disclosed():
    res = run(ScriptedIdeator([idea()]))
    assert any("existing_products" in w for w in res.warnings)
    assert res.survivors[0].duplicate_check.verdict == "no_reference_products"


# ------------------------------------------------------------- skeptic
def test_skeptic_rejection_backed_by_evidence_drops_idea():
    def sk(inp):
        return [SkepticAssessment(idea_id=i.id, verdict="reject", objections=[
            Objection(category="unsupported_assumption", text="demand is a single complaint",
                      evidence_ids=["e1#c0"])]) for i in inp.ideas]
    res = run(ScriptedIdeator([idea()]), skeptic=ScriptedSkeptic(sk))
    assert res.survivors == [] and res.dropped[0].category == "rejected_by_skeptic"
    assert res.rounds_run == 1  # rejected outright, no refinement rounds wasted


def test_skeptic_rejection_without_support_is_ignored():
    def sk(inp):
        return [SkepticAssessment(idea_id=i.id, verdict="reject", objections=[
            Objection(category="other", text="I just don't like it")]) for i in inp.ideas]
    res = run(ScriptedIdeator([idea()]), skeptic=ScriptedSkeptic(sk))
    assert len(res.survivors) == 1
    assert any("discarded as unsupported" in w for w in res.warnings)
    assert any("rejection" in w and "ignored" in w for w in res.warnings)
    assert res.rounds[0].discarded_objections == 1


def test_skeptic_objection_with_fabricated_evidence_is_discarded():
    def sk(inp):
        return [SkepticAssessment(idea_id=i.id, verdict="refine", objections=[
            Objection(category="evidence", text="contradicted by research", evidence_ids=["FAKE#c1"])])
            for i in inp.ideas]
    res = run(ScriptedIdeator([idea()]), skeptic=ScriptedSkeptic(sk))
    assert len(res.survivors) == 1


def test_skeptic_objection_verified_by_code_is_accepted():
    # skeptic says "too big" with no evidence ids; code independently found the same problem
    def sk(inp):
        return [SkepticAssessment(idea_id=i.id, verdict="reject", objections=[
            Objection(category="feasibility", text="far too big")]) for i in inp.ideas]
    res = run(ScriptedIdeator([idea(estimated_hours=900)]), skeptic=ScriptedSkeptic(sk))
    assert res.dropped[0].category == "rejected_by_skeptic" and res.rounds_run == 1


def test_skeptic_accept_cannot_override_code_checks():
    res = run(ScriptedIdeator([idea(estimated_hours=900)]))  # scripted skeptic accepts everything
    assert res.survivors == []


def test_skeptic_skipping_an_idea_blocks_it():
    res = run(ScriptedIdeator([idea()]), skeptic=ScriptedSkeptic(lambda inp: []))
    assert res.survivors == []


def test_mixed_outcome_survivor_and_dropped():
    def sk(inp):
        return [SkepticAssessment(idea_id=i.id, verdict="reject" if i.id == "idea_2" else "accept",
                                  objections=[Objection(category="evidence", text="weak",
                                                        evidence_ids=["e3#c0"])] if i.id == "idea_2" else [])
                for i in inp.ideas]
    other = idea("idea_2", title="Voice quiz coach", summary="Practise answers aloud",
                 core_features=["speech input", "scoring", "feedback"], target_user="language learners")
    res = run(ScriptedIdeator([idea(), other]), skeptic=ScriptedSkeptic(sk))
    assert [s.idea.id for s in res.survivors] == ["idea_1"] and [d.idea_id for d in res.dropped] == ["idea_2"]


# ------------------------------------------------------------- rounds
def test_never_more_than_three_rounds_and_unresolved_ideas_are_dropped():
    ideator, gap, sk = ScriptedIdeator([idea(estimated_hours=300)]), ScriptedGapAnalyst(), ScriptedSkeptic()
    res = DebateOrchestrator(ideator, gap, sk).run(request())
    assert res.rounds_run == 3 and len(ideator.calls) == 3 and len(sk.calls) == 3
    assert res.termination_reason == "max_rounds_reached"
    assert res.survivors == [] and res.dropped[0].category == "unresolved"
    assert "3 round" in res.dropped[0].reason
    assert res.rounds[-1].needs_refinement == []


def test_round_limit_from_request_is_honoured():
    ideator = ScriptedIdeator([idea(estimated_hours=300)])
    res = DebateOrchestrator(ideator, ScriptedGapAnalyst(), ScriptedSkeptic()).run(request(max_rounds=1))
    assert res.rounds_run == 1 and len(ideator.calls) == 1 and res.dropped


def test_stops_early_when_everything_resolved():
    ideator = ScriptedIdeator([idea()])
    res = DebateOrchestrator(ideator, ScriptedGapAnalyst(), ScriptedSkeptic()).run(request())
    assert res.rounds_run == 1 and len(ideator.calls) == 1


def test_only_active_ideas_continue_to_later_rounds():
    fine = idea("idea_1")
    big = idea("idea_2", title="Quiz coach", summary="Voice practice", target_user="learners",
               core_features=["speech", "scoring"], estimated_hours=300)
    ideator = ScriptedIdeator([fine, big], refine=lambda t, inp: t.idea.model_copy(update={"estimated_hours": 40}))
    sk = ScriptedSkeptic()
    res = DebateOrchestrator(ideator, ScriptedGapAnalyst(), sk).run(request())
    assert [s.idea.id for s in res.survivors] == ["idea_1", "idea_2"]
    assert [i.id for i in sk.calls[1].ideas] == ["idea_2"]  # survivor not re-argued
    assert [t.idea.id for t in ideator.calls[1].tasks] == ["idea_2"]


def test_new_ideas_after_round_one_are_ignored():
    sneaky = idea("sneaky")
    ideator = ScriptedIdeator([idea(estimated_hours=300)],
                              refine=lambda t, inp: sneaky)
    res = run(ideator)
    assert all(s.idea.id != "sneaky" for s in res.survivors)
    assert any("unknown/inactive" in w for w in res.warnings)


def test_max_ideas_cap():
    many = [idea(f"idea_{n}", title=f"Different thing {n} {'zq'*n}", summary=f"unique summary {n} {'wx'*n}",
                 core_features=[f"feature {n} alpha", f"feature {n} beta", f"feature {n} gamma"]) for n in range(1, 5)]
    res = run(ScriptedIdeator(many), max_ideas=2)
    assert len(res.survivors) + len(res.dropped) == 2
    assert any("max_ideas" in w for w in res.warnings)


def test_empty_survivor_list_has_reasons():
    res = run(ScriptedIdeator([idea(estimated_hours=900)]))
    assert res.status == "empty" and res.survivors == []
    assert res.dropped and "No idea survived" in res.message


def test_trace_records_every_agent_call():
    res = run(ScriptedIdeator([idea()]))
    agents = {t.agent for t in res.trace}
    assert {"scripted-ideator", "scripted-gap-analyst", "scripted-skeptic", "orchestrator"} <= agents
    assert [t.step_id for t in res.trace] == list(range(1, len(res.trace) + 1))


# ------------------------------------------------------------- mock end-to-end refinement
def test_mock_agents_refine_over_capacity_idea_when_scope_can_shrink():
    # mock ideator sizes to capacity, so force a too-big start via a scripted first round
    from src.agents import MockGapAnalyst, MockIdeator, MockSkeptic

    class BigFirst(MockIdeator):
        def generate(self, inp):
            out = super().generate(inp)
            if not inp.tasks:
                return [i.model_copy(update={"core_features": list("abcdefgh"), "estimated_hours": 116})
                        for i in out]
            return out

    res = DebateOrchestrator(BigFirst(), MockGapAnalyst(), MockSkeptic()).run(request())
    s = res.survivors[0]
    assert s.refined and s.idea.version == 2 and s.hours.fits
