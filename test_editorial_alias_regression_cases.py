import unittest,json,copy
from pathlib import Path
import test_editorial_alias_regression as r
from test_editorial_identity_recovery_cases import fixture,markup
from test_editorial_generalisation_cases import anchor

def tech():
    c=fixture("B02");c.update(id="H03",route="techcrunch",url="https://techcrunch.com/example",anchors={"a":anchor("reported product announcement"),"b":anchor("additional context and limits")})
    return c
def raw(c,pub,ogname="TechCrunch",extra="",og=None):
    x=markup(dict(c,id="B02"),brand="TechCrunch",og=og,extra=('<meta property="og:site_name" content="'+ogname+'">')+extra if ogname is not None else extra)
    return x.replace(b'"publisher": {"name": "TechCrunch"}',('"publisher": '+json.dumps(pub)).encode())
class Cases(unittest.TestCase):
    def test_null_reference_and_empty(self):
        c=tech()
        for pub in (None,{},{"@id":"https://techcrunch.com/#organization"},{"name":None},{"name":""},[None,{"@id":"#org"}]):
            with self.subTest(pub=pub):
                x=r.inspect(c,raw(c,pub))
                self.assertEqual(x["current"]["prior_status"],"evidence_review_candidate")
                self.assertEqual(x["current"]["candidate_status"],"held")
                self.assertEqual(x["candidate"]["candidate_status"],"evidence_review_candidate")
                self.assertEqual(x["candidate"]["anchor_status"],"both_observed")
    def test_valid_unchanged(self):
        c=tech();x=r.inspect(c,raw(c,{"name":"TechCrunch"}))
        self.assertEqual(x["current"]["candidate_status"],x["candidate"]["candidate_status"])
        self.assertEqual(x["candidate"]["candidate_status"],"evidence_review_candidate")
    def test_real_conflict_or_invalid(self):
        c=tech()
        for pub in ({"name":"Other"},[{"name":"Other"},None],{"name":123},123,{"name":"\u200b"},{"@id":"https://other.example/#org"},{"url":"Other publisher"},{"alternateName":"Other"}):
            with self.subTest(pub=pub):
                x=r.inspect(c,raw(c,pub))
                self.assertEqual(x["candidate"]["candidate_status"],"held")
    def test_no_alias_no_suffix_permission(self):
        c=tech();x=r.inspect(c,raw(c,{"@id":"#org"},ogname=None))
        self.assertEqual(x["candidate"]["candidate_status"],"held")
    def test_other_gates(self):
        c=tech()
        for b in (raw(c,{},og="Different | TechCrunch"),raw(c,{},extra='<meta name="robots" content="noai">'),raw(c,{}).replace(b'<article>',b'<article class="paywall">')):
            self.assertEqual(r.inspect(c,b)["candidate"]["candidate_status"],"held")
        c["declared_calendar_date"]="2026-12-18"
        self.assertEqual(r.inspect(c,raw(c,{}))["candidate"]["candidate_status"],"identity_candidate")
    def test_defector_and_hypebeast_regression(self):
        for cid in ("B02","E7"):
            c=fixture(cid);c["anchors"]={"a":anchor("reported product announcement"),"b":anchor("additional context and limits")}
            x=r.inspect(c,markup(c))
            self.assertEqual(x["current"]["candidate_status"],"evidence_review_candidate")
            self.assertEqual(x["candidate"]["candidate_status"],"evidence_review_candidate")
            self.assertEqual(x["current"]["body_sha256"],x["candidate"]["body_sha256"])
    def test_full_observation(self):
        c=tech();calls=[]
        def get(u):
            calls.append(u);return b"User-agent: *\nAllow: /\n" if u.endswith("robots.txt") else raw(c,{"@id":"#org"})
        x=r.observe(c,get,"fake","fake")
        self.assertEqual(len(calls),2);self.assertEqual(x["candidate"]["candidate_status"],"evidence_review_candidate")
        self.assertTrue(all(x["candidate"][k] is False for k in r.FLAGS))
        bad=copy.deepcopy(x);bad["candidate"]["writer_authorized"]=True
        with self.assertRaises(r.p.net.Hold):r.validate(bad,c)
    def test_robots_denial(self):
        c=tech();calls=[]
        def get(u):calls.append(u);return b"User-agent: *\nDisallow: /\n"
        x=r.observe(c,get,"fake","fake");self.assertEqual(len(calls),1);self.assertEqual(x["page_requests"],0)
if __name__=="__main__":unittest.main()
