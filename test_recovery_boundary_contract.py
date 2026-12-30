"""V59.7.9j: offline candidate boundary contract; no actual publication or AI.
Historical V55 limits, independent previous-edition eligibility/provenance.
Trusted receipt fixtures simulate an external verification step, not authentication.
"""
import copy
import hashlib
import json
import unittest
from datetime import date

VERSION = "59.7.9j"
FLAGS = dict(synthetic=True, model_calls=0, source_requests=0,
             publication_authorized=False, production_changed=False)
def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()

def manual_admission(state, *, provider_ready, budget_ready, unresolved):
    """Admission only, not a scheduler, lock or persistent reservation."""
    if not isinstance(state, dict):
        return "invalid_state"
    cycle, auto, manual = (state.get(k) for k in ("cycle", "automatic_cycles", "manual_cycles"))
    if type(cycle) is not int or type(auto) is not int:
        return "invalid_state"
    # Old checkpoints may lack manual_cycles. Derive only from consistent cycle/auto.
    if "manual_cycles" not in state:
        manual = cycle - auto
    if (type(manual) is not int or not 1 <= auto <= 4 or manual < 0 or
            cycle != auto + manual or (manual and auto != 4)):
        return "invalid_state"
    if state.get("status") not in ("recovering", "exhausted", "complete", "blocked"):
        return "invalid_state"
    if state["status"] != "exhausted" or auto != 4:
        return "not_exhausted"
    if manual >= 1:
        return "manual_limit_reached"
    if unresolved is not False:
        return "unresolved_attempt_or_usage"
    if provider_ready is not True:
        return "provider_not_confirmed"
    if budget_ready is not True:
        return "budget_not_confirmed"
    return "eligible_one_manual_cycle"

def valid_identity(edition):
    if not isinstance(edition, dict):
        return False
    try:
        day = edition["date"]
        return (type(day) is str and date.fromisoformat(day).isoformat() == day and
                type(edition["id"]) is str and bool(edition["id"].strip()) and
                type(edition["revision"]) is int and edition["revision"] >= 1 and
                type(edition["synthetic"]) is bool)
    except (KeyError, ValueError, TypeError):
        return False

def previous_eligibility(current, previous, receipts):
    """Only exact independently verified prior content may be retained.
    receipts must be supplied by a trusted verifier; never taken from candidate content.
    Return eligibility only; no live display/publish permission.
    """
    if previous is None:
        return "no_previous"
    if not valid_identity(current) or not valid_identity(previous):
        return "invalid_identity"
    if current["synthetic"] != previous["synthetic"]:
        return "domain_mismatch"
    if current["id"] == previous["id"]:
        return "same_identity"
    if previous["date"] > current["date"]:
        return "newer_edition"
    if previous["date"] == current["date"] and previous["revision"] >= current["revision"]:
        return "not_prior_revision"
    if previous.get("schema_version") != 2 or type(previous.get("schema_version")) is not int:
        return "invalid_content"
    stories = previous.get("stories")
    if not isinstance(stories, list) or not stories or any(
        not isinstance(x, dict) or not isinstance(x.get("title"), str) or not x["title"].strip()
        for x in stories
    ):
        return "invalid_content"
    pub = previous.get("publication", {})
    if not isinstance(pub, dict):
        return "invalid_status"
    if "status" in pub and pub["status"] != "complete":
        return "not_complete"
    expected = "explicit_complete" if "status" in pub else "legacy_complete_reviewed"
    if not isinstance(receipts, dict):
        return "unverified_provenance"
    receipt = receipts.get(previous["id"])
    if receipt != dict(digest=digest(previous), kind=expected, synthetic=previous["synthetic"]):
        return "unverified_provenance"
    return "eligible_previous"

def edition(id, day, revision=1, status="complete", synthetic=True):
    p = {} if status is None else dict(status=status)
    return dict(id=id, date=day, revision=revision, synthetic=synthetic,
                schema_version=2, stories=[dict(title="Fictional fixture only")], publication=p)
def receipt(p, kind="explicit_complete"):
    return {p["id"]: dict(digest=digest(p), kind=kind, synthetic=p["synthetic"])}
def state(cycle=4, auto=4, manual=0, status="exhausted"):
    return dict(cycle=cycle, automatic_cycles=auto, manual_cycles=manual, status=status)

class Tests(unittest.TestCase):
    def setUp(self):
        self.current=edition("SIM-current", "2026-12-30", 2, "partial")
        self.prior=edition("SIM-prior", "2026-12-29")
    def m(self, s, **overrides):
        args=dict(provider_ready=True, budget_ready=True, unresolved=False); args.update(overrides)
        return manual_admission(s, **args)
    def p(self, p, r=None):
        return previous_eligibility(self.current, p, receipt(p) if r is None else r)
    def test_first_manual(self): self.assertEqual(self.m(state()), "eligible_one_manual_cycle")
    def test_second_manual_blocked(self): self.assertEqual(self.m(state(5,4,1)), "manual_limit_reached")
    def test_legacy_counter_inferred(self):
        for c,expected in [(4,"eligible_one_manual_cycle"),(5,"manual_limit_reached"),(6,"manual_limit_reached")]:
            s=state(c,4); del s["manual_cycles"]; self.assertEqual(self.m(s),expected)
    def test_corrupt_counter(self):
        for s in [state(5,4,0),state(4,4,-1),state(4,4,False),state(4,"4",0),state(3,2,1),state(4,5,0),state(4,4,None)]:
            self.assertEqual(self.m(s),"invalid_state")
    def test_not_exhausted(self):
        for s in [state(3,3,0),state(status="recovering"),state(status="complete"),state(status="blocked")]:
            self.assertEqual(self.m(s),"not_exhausted")
    def test_provider_and_budget_and_uncertainty(self):
        for k,v,expected in [("provider_ready",False,"provider_not_confirmed"),("provider_ready",None,"provider_not_confirmed"),("budget_ready",False,"budget_not_confirmed"),("unresolved",True,"unresolved_attempt_or_usage"),("unresolved",None,"unresolved_attempt_or_usage")]:
            self.assertEqual(self.m(state(),**{k:v}),expected)
    def test_prior_complete(self): self.assertEqual(self.p(self.prior),"eligible_previous")
    def test_no_prior(self): self.assertEqual(previous_eligibility(self.current,None,{}),"no_previous")
    def test_unverified(self): self.assertEqual(self.p(self.prior,{}),"unverified_provenance")
    def test_changed_content(self):
        r=receipt(self.prior); self.prior["stories"][0]["title"]="Altered"
        self.assertEqual(self.p(self.prior,r),"unverified_provenance")
    def test_same_day_distinct_revision(self):
        p=edition("SIM-prior",self.current["date"],1)
        self.assertEqual(self.p(p),"eligible_previous")
        p["revision"]=2; self.assertEqual(self.p(p),"not_prior_revision")
        p["revision"]=3; self.assertEqual(self.p(p),"not_prior_revision")
    def test_same_identity(self):
        self.prior["id"]=self.current["id"]; self.assertEqual(self.p(self.prior),"same_identity")
    def test_newer_date(self):
        self.prior["date"]="2026-12-31"; self.assertEqual(self.p(self.prior),"newer_edition")
    def test_domain_mismatch(self):
        self.prior["synthetic"]=False; self.assertEqual(self.p(self.prior),"domain_mismatch")
    def test_status_blocked_even_with_receipt(self):
        for status in ["partial","recovering","unavailable","unknown","",False,None]:
            p=copy.deepcopy(self.prior); p["publication"]["status"]=status
            self.assertEqual(self.p(p),"not_complete")
    def test_legacy_missing_status(self):
        p=edition("SIM-legacy","2026-12-29",status=None)
        self.assertEqual(self.p(p),"unverified_provenance")
        self.assertEqual(self.p(p,receipt(p,"legacy_complete_reviewed")),"eligible_previous")
    def test_tampered_legacy(self):
        p=edition("SIM-legacy","2026-12-29",status=None); r=receipt(p,"legacy_complete_reviewed")
        p["stories"].append({"title":"Altered"})
        self.assertEqual(self.p(p,r),"unverified_provenance")
    def test_empty_or_malformed(self):
        for stories in [[],[{}],[{"title":" "}],"bad"]:
            p=copy.deepcopy(self.prior); p["stories"]=stories
            self.assertEqual(self.p(p),"invalid_content")
    def test_invalid_date(self):
        self.prior["date"]="2026-02-30"; self.assertEqual(self.p(self.prior),"invalid_identity")
    def test_candidate_self_assertion_is_not_receipt(self):
        self.prior["verification"]=receipt(self.prior)
        self.assertEqual(self.p(self.prior,{}),"unverified_provenance")

class IntegrationTests(unittest.TestCase):
    """Replay prior pinned shadow evidence; all previous-edition receipts fictional."""
    def test_actual_unavailable_stays_unavailable(self):
        import test_recovery_edition_integration_shadow as shadow
        from pathlib import Path
        d=shadow.inputs(Path(__file__).resolve().parent)
        p=shadow.project(d,"actual_unavailable")
        self.assertEqual(p["status"],"unavailable")
        self.assertIsNone(p["previous_edition"])
        current=edition("actual-observation",p["current_edition"],status="unavailable",synthetic=False)
        self.assertEqual(previous_eligibility(current,None,{}),"no_previous")
        fictional=edition("SIM-prior","2026-12-29")
        self.assertEqual(previous_eligibility(current,fictional,receipt(fictional)),"domain_mismatch")
        self.assertFalse(p["previous_link_authorized"])
        self.assertEqual(p["actual_reader_eligible"],0)

    def test_synthetic_checkpoint_prior_and_review_gate(self):
        import test_recovery_edition_integration_shadow as shadow
        from pathlib import Path
        d=shadow.inputs(Path(__file__).resolve().parent)
        a=shadow.project(d,"synthetic_before")
        b=shadow.project(d,"synthetic_resumed")
        c=shadow.project(d,"synthetic_interrupted")
        current=edition(b["current_edition"],b["current_edition"].removeprefix("SIM-"),status="partial")
        old=b["previous_edition"]
        previous=edition(old["edition"],old["edition"].removeprefix("SIM-"))
        # Simulated migration receipt, not a verification of actual edition data.
        r=receipt(previous)
        self.assertEqual(previous_eligibility(current,previous,r),"eligible_previous")
        for p in (a,b,c):
            self.assertEqual(p["status"],"partial")
            self.assertEqual(p["current_items"],a["current_items"])
            self.assertEqual(p["previous_edition"],old)
            self.assertFalse(p["previous_link_authorized"])
        self.assertEqual(manual_admission(state(),provider_ready=True,budget_ready=True,unresolved=True),
                         "unresolved_attempt_or_usage")

if __name__=="__main__":
    unittest.main()
