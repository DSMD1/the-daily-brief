import copy,unittest,json
from pathlib import Path
import test_editorial_generalisation as g
from test_editorial_identity_recovery_cases import fixture,markup
def anchor(s):
    t=g.re.findall(r"\w+",s.casefold());return dict(words=len(t),sha256=g.p.digest(" ".join(t).encode()))
def sample():
    c=fixture("E7");c.update(id="H02",anchors={"a":anchor("reported product announcement"),"b":anchor("additional context and limits")});return c
class Cases(unittest.TestCase):
    def test_new_id_same_route(self):
        c=sample();f=dict(c,id="E7")
        r=g.inspect(c,markup(f))
        self.assertTrue(r["candidate_header_scope_used"])
        self.assertEqual(r["anchor_status"],"both_observed")
        self.assertEqual(r["anchor_positions"],{"a":[1],"b":[2]})
    def test_other_header_held(self):
        c=sample();r=g.inspect(c,markup(dict(c,id="E7"),header="other"))
        self.assertEqual(r["candidate_status"],"held");self.assertNotIn("anchor_positions",r)
    def test_no_cross_paragraph(self):
        self.assertEqual(g.anchor_positions(["foo bar","baz quux"],{"a":anchor("bar baz")}),{"a":[]})
    def test_no_unmatched_anchor_promotion(self):
        c=sample();c["anchors"]["a"]=anchor("not present")
        r=g.inspect(c,markup(dict(c,id="E7")))
        self.assertEqual(r["anchor_status"],"partial_or_missing")
        self.assertTrue(all(r[k] is False for k in g.p.FLAGS))
    def test_budget_and_validation(self):
        cases=json.loads(Path(".v6026-input/holdout-plan.json").read_text())["cases"];calls=[]
        def get(u):calls.append(u);return b"User-agent: *\nDisallow: /\n"
        r=g.observe(cases,get,"fake","fake");self.assertEqual(len(calls),4);self.assertEqual(r["page_requests"],0)
        for f,v in [("writer_authorized",True),("target_sha256","wrong"),("anchor_status","both_observed")]:
            bad=copy.deepcopy(r);bad["cases"][0][f]=v
            with self.assertRaises(g.p.net.Hold):g.validate(bad,cases)
    def test_full_candidate_validation(self):
        cases=json.loads(Path(".v6026-input/holdout-plan.json").read_text())["cases"]
        # Construct artificial valid rows through actual inspect, using the holdout IDs.
        by={c["url"]:c for c in cases}
        def get(u):
            if u.endswith("/robots.txt"):return b"User-agent: *\nAllow: /\n"
            c=by[u];f=dict(c,id="E7" if c["route"]=="hypebeast_fashion" else "B02")
            # Keep fake metadata independent of desk data; mismatch must hold.
            return markup(f)
        result=g.observe(cases,get,"fake","fake");self.assertEqual(result["page_requests"],4)
        self.assertEqual(len(result["cases"]),4)
if __name__=="__main__":unittest.main()
