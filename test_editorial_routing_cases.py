"""Independent synthetic route contrasts plus pinned historical replay."""
import copy
import itertools
import unittest
from pathlib import Path
import test_editorial_routing as p


def fixture(**kw):
    return dict(id="X01",origin="synthetic_control",role="reported_event",time="reported_development",
                evidence="archived_extraction_unverified",technical="article",scope="body_supports_narrow_attribution",
                importance="medium",original_contract="synthetic_only",candidate_contract="not_applicable",
                prior_review="none",source_ref="synthetic")|kw


class Cases(unittest.TestCase):
    def test_role_contrast(self):
        expected={"reported_event":"event_evidence_review","analysis":"feature_evidence_review",
                  "reported_trend":"feature_evidence_review","profile":"profile_evidence_review",
                  "artist_profile":"profile_evidence_review","obituary":"obituary_evidence_review",
                  "product_update":"release_evidence_review","product_release":"release_evidence_review",
                  "review_or_roundup":"review_or_roundup_evidence_review","uncertain":"role_clarification"}
        for role,route in expected.items():
            with self.subTest(role=role):
                r=p.route(fixture(role=role));self.assertEqual(r["editorial_review_intent"],route)
                self.assertEqual(r["proposed_next_review"],"validate_original_body")
                self.assertEqual(r["event_ledger_action"],"none")

    def test_importance_invariance_matrix(self):
        # Independent controlled contrast; not a sample of real model judgments.
        for role,evidence,technical in itertools.product(
            ("reported_event","analysis","profile","obituary","product_update","review_or_roundup","uncertain"),
            ("headline_only","desk_body_unbound","archived_extraction_unverified"),
            ("held","article","google_news_unresolved")):
            baseline=p.route(fixture(role=role,evidence=evidence,technical=technical,importance="low"))
            for imp in ("high","medium","uncertain","unassessed"):
                r=p.route(fixture(role=role,evidence=evidence,technical=technical,importance=imp))
                self.assertEqual({k:v for k,v in r.items() if k!="input"},{k:v for k,v in baseline.items() if k!="input"})

    def test_no_body_even_high(self):
        r=p.route(fixture(evidence="headline_only",technical="google_news_unresolved",importance="high"))
        self.assertEqual(r["proposed_next_review"],"obtain_original_body")
        self.assertEqual(r["disposition"],"advisory_hold")
        self.assertFalse(r["source_ready"])

    def test_insufficient_material(self):
        r=p.route(fixture(scope="insufficient_material"))
        self.assertEqual(r["proposed_next_review"],"resolve_insufficient_material")

    def test_known_sensitive_sticky(self):
        r=p.route(fixture(role="analysis",technical="held",evidence="desk_body_unbound",prior_review="sensitive_claim_evidence_review"))
        self.assertEqual(r["editorial_review_intent"],"sensitive_claim_evidence_review")
        self.assertIn("sensitive_claim_review_required",r["blockers"])
        self.assertIn("technical_hold",r["blockers"])

    def test_manual_future_preserved(self):
        r=p.route(fixture(role="product_release",time="announced_future_release"))
        self.assertEqual(r["input"]["time"],"announced_future_release")
        self.assertEqual(r["event_ledger_action"],"none")

    def test_original_hold_sticky(self):
        r=p.route(fixture(original_contract="held_batch",candidate_contract="offline_structural_candidate"))
        self.assertIn("original_contract_held",r["blockers"])
        self.assertFalse(r["auto_dispatch_authorized"])
        self.assertFalse(r["writer_authorized"])

    def test_unknown_fail_closed(self):
        for kw in ({"technical":"new_state"},{"evidence":"new_type"},{"technical":"new_state","evidence":"listing_only"}):
            r=p.route(fixture(**kw))
            self.assertEqual(r["proposed_next_review"],"clarify_source_state")
            self.assertFalse(r["auto_dispatch_authorized"])
        self.assertEqual(p.route(fixture(role="new_role"))["editorial_review_intent"],"role_clarification")

    def test_contract_and_sensitivity_do_not_imply_source_ready(self):
        r=p.route(fixture(original_contract="held_batch",candidate_contract="held",prior_review="sensitive_claim_evidence_review"))
        self.assertIn("candidate_contract_held",r["blockers"])
        self.assertTrue(all(r[k] is False for k in p.NO_GRANTS))

    def test_fields(self):
        for kw in ({"writer_authorized":True},{"event_id":"invented"},{"importance":"top_10"},{"source_ref":""}):
            with self.assertRaises(ValueError):p.route(fixture(**kw))

    def test_duplicate_and_tamper(self):
        x=[fixture()]
        with self.assertRaises(ValueError):p.project(x+x)
        result=p.project(x)
        for k,v in (("source_ready",True),("writer_authorized",True),("placement","essential"),("auto_dispatch_authorized",True),("event_ledger_action","create"),("proposed_next_review","write"),("blockers",[])):
            changed=copy.deepcopy(result);changed["cases"][0][k]=v
            with self.assertRaises(ValueError):p.validate(changed,x)

    def test_pinned_actual(self):
        roots=list(map(Path,(".v6020-input",".v6015-actual",".v6016-actual",".v6017-actual",".v5843-private",".v6021b-actual")))
        if not all(x.exists() for x in roots):self.skipTest("private archive absent")
        x=p.checked(*roots);r=p.project(x);p.validate(r,x)
        by={row["input"]["id"]:row for row in r["cases"]}
        self.assertEqual(len(by),10)
        expected={
          "E2":("event_evidence_review","bind_original_body"),
          "E4":("feature_evidence_review","revalidate_and_bind_context"),
          "E5":("profile_evidence_review","obtain_original_body"),
          "E6":("sensitive_claim_evidence_review","bind_original_body"),
          "E7":("release_evidence_review","bind_original_body"),
          "B01":("release_evidence_review","validate_original_body"),
          "B02":("role_clarification","obtain_original_body"),
          "B03":("event_evidence_review","validate_original_body"),
          "B04":("feature_evidence_review","validate_original_body"),
          "B05":("obituary_evidence_review","validate_original_body"),
        }
        for i,(role,next_review) in expected.items():
            row=by[i]
            self.assertEqual((row["editorial_review_intent"],row["proposed_next_review"]),(role,next_review))
            self.assertTrue(all(row[k] is False for k in p.NO_GRANTS))
        self.assertEqual(p.summary(r)["original_contract_holds"],5)
        self.assertEqual(p.summary(r)["technical_gates"]["technical_hold"],3)
        self.assertEqual(p.summary(r)["auto_dispatch_grants"],0)
        self.assertNotIn("source_ref",str(p.summary(r)))

if __name__=="__main__":unittest.main()
