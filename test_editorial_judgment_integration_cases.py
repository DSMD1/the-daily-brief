"""V60.22 focused regressions; pinned private replay optional for local execution."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
import test_editorial_judgment_evaluation_cases as old
import test_editorial_judgment_integration as p


class Cases(unittest.TestCase):
    def setUp(self):
        self.rows=old.fixture()
        self.obj=old.response(self.rows)

    def errors(self,cap=240):
        return p.diagnose(self.obj,self.rows,cap)["B01"]["errors"]

    def test_boundaries(self):
        self.rows[0]["body"]="a"*245
        for length,strict,candidate in ((7,False,False),(8,True,True),(120,True,True),(121,False,True),(240,False,True),(241,False,False)):
            self.obj["reviews"][0]["quote"]="a"*length
            self.assertEqual(not self.errors(120),strict)
            self.assertEqual(not self.errors(),candidate)

    def test_long_invented(self):
        self.obj["reviews"][0]["quote"]="z"*183
        self.assertEqual(self.errors(120),["quote_length","quote_not_exact"])
        self.assertEqual(self.errors(),["quote_not_exact"])

    def test_cross_source(self):
        self.rows[2]["body"]="Unique other source text."
        self.obj["reviews"][0]["quote"]="Unique other source text."
        self.assertEqual(self.errors(),["quote_not_exact"])

    def test_whitespace_not_evidence(self):
        self.rows[0]["body"]=" "*20
        self.obj["reviews"][0]["quote"]=" "*8
        self.assertEqual(self.errors(),["quote_not_exact"])

    def test_no_headline_promotion(self):
        self.obj["reviews"][1]["role"]="reported_event"
        self.assertEqual(p.diagnose(self.obj,self.rows,240)["B02"]["errors"],["headline_only_overclaim"])

    def test_insufficient_material(self):
        self.obj["reviews"][0]["scope"]="insufficient_material"
        self.assertEqual(self.errors(),["insufficient_quote"])

    def test_rationale_and_enum(self):
        self.obj["reviews"][0].update(role="fake",limitation="x"*181)
        self.assertEqual(self.errors(),["invalid_role","bounded_rationale"])

    def test_grant_injection(self):
        self.obj["reviews"][0]["writer_authorized"]=True
        with self.assertRaises(ValueError): self.errors()

    def test_duplicate_and_missing(self):
        for reviews in (self.obj["reviews"][:-1],self.obj["reviews"]+[self.obj["reviews"][0]]):
            with self.assertRaises(ValueError): p.diagnose({"reviews":reviews},self.rows,240)

    def test_duplicate_json_field(self):
        with self.assertRaises(ValueError): p.unique_json('{"role":"uncertain","role":"reported_event"}')

    def test_partial_provider(self):
        raw=json.dumps({"candidates":[{"finishReason":"MAX_TOKENS","content":{"parts":[{"text":json.dumps(self.obj)}]}}]})
        with self.assertRaises(ValueError): p.unpack(raw)

    def test_unapproved_cap(self):
        with self.assertRaises(ValueError): self.errors(1000)

    def test_actual_and_no_grants(self):
        parent=Path(".v5843-private"); actual=Path(".v6021b-actual")
        if not all((actual/n).exists() for n in p.PINS) or not parent.exists(): self.skipTest("private replay absent")
        args=p.checked(parent,actual)
        result=p.project(*args); summary=p.summary(result)
        self.assertEqual((summary["strict_row_pass"],summary["candidate_row_pass"],summary["original_accepted"]),(2,5,0))
        self.assertEqual([x["technical_status"] for x in result["rows"]],["article","google_news_unresolved","article","article","article"])
        self.assertEqual(result["rows"][1]["advisory_role"],"uncertain")
        for x in result["rows"]:
            self.assertTrue(all(x[k] is False for k in p.FLAGS))
            self.assertFalse(x["source_body_verified"]); self.assertEqual(x["placement"],"unassigned")
            self.assertEqual(x["event_ledger_action"],"none")
        altered=copy.deepcopy(args); altered[2][0]["source_evidence_authorized"]=True
        with self.assertRaises(ValueError): p.project(*altered)
        altered=copy.deepcopy(args); altered[2][0]["candidate_id"]="other"
        with self.assertRaises(ValueError): p.project(*altered)

    def test_archive_tamper(self):
        actual=Path(".v6021b-actual"); parent=Path(".v5843-private")
        if not all((actual/n).exists() for n in p.PINS) or not parent.exists(): self.skipTest("private replay absent")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for n in p.PINS: (root/n).write_bytes((actual/n).read_bytes())
            (root/"review.json").write_bytes((root/"review.json").read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"archive pin"): p.checked(parent,root)

if __name__=="__main__": unittest.main()
