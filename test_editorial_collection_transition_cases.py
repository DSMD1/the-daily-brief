import copy,unittest
from pathlib import Path
import test_editorial_collection_transition as t
ARGS=tuple(map(Path,(".v6024-input/evidence-plan.json",".v6024-input/offline-routing.json",".v6024-actual",".v6025-actual",".v6026-input/holdout-plan.json",".v6026-actual",".v6027-actual",".v6025-actual/b01-scope-desk.json")))
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs=t.load_inputs(*ARGS)
        cls.r=t.project(*cls.inputs)
        cls.by={x["id"]:x for x in cls.r["cases"]}
    def test_census_and_actions(self):
        s=t.summary(self.r)
        self.assertEqual(s["technical_states"],{"evidence_review_candidate":6,"held":2})
        self.assertEqual(s["evidence_actions"],{"rebind_original_body_and_review_scope":6,"park_source_hold_no_automatic_retry":2})
        self.assertEqual(s["available_writer_bodies"],0)
        self.assertEqual(s["model_calls"],0)
    def test_preserve_regression_history(self):
        x=self.by["H03"]
        self.assertEqual([o["status"] for o in x["history"]],["held","evidence_review_candidate"])
        self.assertEqual([o["version"] for o in x["history"]],["60.26","60.27"])
    def test_preserve_original_batch_hold(self):
        for i in ("B01","B02"):
            x=self.by[i];self.assertEqual(x["prior_routing"]["original_contract"],"held_batch")
            self.assertIn("original_model_batch_hold_preserved",x["blockers"])
        self.assertEqual(self.by["B02"]["prior_routing"]["role"],"uncertain")
        self.assertEqual(self.by["B02"]["desk_role"],"review_or_roundup")
    def test_held_not_pilot(self):
        for i in ("E5","H04"):
            self.assertEqual(self.by[i]["latest_technical_state"],"held")
            self.assertFalse(self.by[i]["proposed_for_pilot"])
            self.assertEqual(self.by[i]["evidence_level"],"no_runner_body")
    def test_role_not_ranking_or_event(self):
        for x in self.r["cases"]:
            self.assertEqual(x["importance"],"unassessed")
            self.assertEqual(x["reader_value"],"unassessed")
            self.assertEqual(x["event_ledger_action"],"none")
            self.assertEqual(x["placement"],"unassigned")
            self.assertTrue(all(x[k] is False for k in t.FLAGS))
    def test_distinct_requirements(self):
        self.assertIn("recording_vs_official_release",self.by["H01"]["role_scope_requirements"])
        self.assertIn("planned_dates_and_venue",self.by["H02"]["role_scope_requirements"])
        self.assertIn("speaker_and_statement_attribution",self.by["H03"]["role_scope_requirements"])
        self.assertIn("feature_plan_platform_beta_boundaries",self.by["B01"]["role_scope_requirements"])
        self.assertEqual(len(self.by["B01"]["desk_scope_record"]["checks"]),4)
        self.assertFalse(self.r["pilot_authorized"])
        self.assertEqual(self.r["proposed_pilot"],["B01","H01","H02","H03"])
    def test_anchor_not_original_body(self):
        for i in ("H01","H02","H03"):
            x=self.by[i];self.assertEqual(x["history"][-1]["anchor_status"],"both_observed")
            self.assertFalse(x["body_available_to_writer"])
            self.assertFalse(x["semantic_scope_verified"])
    def test_tamper_projection(self):
        for key,value in (("writer_authorized",True),("importance","high"),("body_available_to_writer",True),("event_ledger_action","create")):
            x=copy.deepcopy(self.r);x["cases"][0][key]=value
            with self.assertRaises(t.p.net.Hold):t.validate(x,*self.inputs)
    def test_wrong_lineage_and_parent_grant(self):
        for key,value in (("target_sha256","wrong"),("writer_authorized",True)):
            args=copy.deepcopy(self.inputs);args[1]["B01"][0][2][key]=value
            with self.assertRaises(t.p.net.Hold):t.project(*args)
    def test_plan_pilot_not_authorized(self):
        x=copy.deepcopy(self.r);x["pilot_authorized"]=True
        with self.assertRaises(t.p.net.Hold):t.validate(x,*self.inputs)
if __name__=="__main__":unittest.main()
