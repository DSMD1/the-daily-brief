import copy, json, tempfile, unittest
from pathlib import Path
import test_source_qualification as q

class Qualification(unittest.TestCase):
    def make(self,collection="parsed_nonempty",fresh=0,context=0):
        return {"collection":collection,"dates":{"fresh_candidate":fresh,"context_candidate":context,"unknown":0,"outside_window":0}}
    def test_hold_not_promoted(self):self.assertEqual(q.action(self.make("held",1)),"park_until_new_evidence")
    def test_empty_not_blocked(self):self.assertEqual(q.action(self.make("parsed_empty")),"monitor_only")
    def test_fresh_candidate_review(self):self.assertEqual(q.action(self.make(fresh=1)),"candidate_editorial_review")
    def test_context_candidate_review(self):self.assertEqual(q.action(self.make(context=1)),"candidate_editorial_review")
    def test_unknown_metadata_only(self):self.assertEqual(q.action(self.make()),"candidate_metadata_only")
    def test_display_time_not_fresh(self):
        d=q.lanes_for("60.11",{"retained":11,"counts":{"precision_zoned_display_time":10,"precision_calendar_label_only":1}})
        self.assertEqual(d,{"fresh_candidate":0,"context_candidate":1,"unknown":10,"outside_window":0})
    def test_older_not_context(self):
        d=q.lanes_for("60.6",{"retained":15,"counts":{"recent_calendar_7d":3,"older_calendar_label":12}})
        self.assertEqual(d["outside_window"],12);self.assertEqual(d["context_candidate"],3)
    def test_cap_does_not_inflate(self):
        d=q.lanes_for("60.12",{"retained":30,"counts":{"all_unconfirmed":173}})
        self.assertEqual(d["unknown"],30)
    def test_bad_census(self):
        with self.assertRaises(ValueError):q.lanes_for("60.6",{"retained":3,"counts":{"recent_calendar_7d":4}})
    def test_access_hold_not_disallow(self):
        r={"route_id":"a","retained":0,"status":"held","listing_requests":0,"role_hint":"newsroom","reason":"robots_pattern_unconfirmed","phase":"robots"}
        o=q.observation("60.4",{"run_id":"1"},r)
        self.assertEqual(o["access"],"not_admitted");self.assertFalse(o["source_ready"])
    def test_allowed_parser_failure_separate(self):
        r={"route_id":"a","retained":0,"status":"held","listing_requests":1,"role_hint":"newsroom","robots_status":"allowed","reason":"layout_unconfirmed","phase":"listing"}
        o=q.observation("60.8",{"run_id":"1"},r)
        self.assertEqual(o["access"],"allowed_at_observation");self.assertEqual(o["collection"],"held")
    def test_held_cannot_have_rows(self):
        with self.assertRaises(ValueError):q.observation("60.4",{"run_id":"1"},{"route_id":"a","retained":1,"status":"held","role_hint":"x"})
    def test_pinned_summary_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"summary.json").write_text("{}");(p/"manifest.json").write_text("{}")
            with self.assertRaises(ValueError):q.checked(p,"summary.json","1","0"*40,"0"*40)
    def test_endpoint_distinction(self):
        self.assertNotEqual(q.ROUTES["60.4"]["stereogum"],q.ROUTES["60.5"]["stereogum_all"])
        self.assertEqual(q.ROUTES["60.5"]["stereogum_all"],q.ROUTES["60.6"]["stereogum_all"])
        self.assertEqual(q.ROUTES["60.8"]["hypebeast_fashion"],q.ROUTES["60.11"]["hypebeast_fashion"])
if __name__=="__main__":unittest.main()
