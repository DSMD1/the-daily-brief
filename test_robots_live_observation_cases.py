import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError
import test_robots_live_observation as p
NOW=dt.datetime(2026,12,30,9,tzinfo=dt.timezone.utc)
A=b"User-agent: *\nDisallow: /f%C3%B6r\n# irrelevant comment\nSitemap: https://example.test/sitemap.xml\n"
B=b"User-agent: *\nDisallow: /retail/\n"
def run(mapping):
    calls=[]
    def get(u):
        calls.append(u);r=mapping[u]
        if isinstance(r,Exception):raise r
        return r
    s,e=p.observe(get,lambda:NOW,"1","head")
    return s,e,calls
class Cases(unittest.TestCase):
    def test_same_response_and_scope(self):
        s,e,calls=run({p.ROUTES[0][1]:A,p.ROUTES[1][1]:B})
        self.assertEqual(calls,[r[1] for r in p.ROUTES]);self.assertEqual(s["requests"],2)
        self.assertEqual(s["compared"],2);self.assertEqual(s["shadow_transitions"],{"held -> allowed":1,"disallowed -> disallowed":1})
        self.assertEqual(e[0]["response_sha256"],p.digest(A));self.assertEqual(e[0]["applicable_rule_census"]["percent_patterns"],1)
        self.assertTrue(e[0]["replay_equal"]);self.assertNotIn("irrelevant comment",str(e[0]["records"]));self.assertNotIn("Sitemap",str(e[0]["records"]))
        for k,v in p.FLAGS.items():self.assertEqual(s[k],v)
    def test_prior_denial_preserved(self):
        s,e,_=run({p.ROUTES[0][1]:b"User-agent: *\nDisallow: /fashion\n",p.ROUTES[1][1]:B})
        self.assertEqual(s["shadow_transitions"],{"disallowed -> disallowed":2})
    def test_403_no_comparison(self):
        s,e,calls=run({p.ROUTES[0][1]:HTTPError(p.ROUTES[0][1],403,"",{},None),p.ROUTES[1][1]:B})
        self.assertEqual(s["compared"],1);self.assertEqual(s["routes"][0]["http_status"],403)
        self.assertNotIn("dispositions",e[0]);self.assertEqual(len(calls),2)
    def test_404_not_a_rule_comparison(self):
        s,_,_=run({p.ROUTES[0][1]:HTTPError(p.ROUTES[0][1],404,"",{},None),p.ROUTES[1][1]:B})
        self.assertEqual(s["compared"],1);self.assertIn("no_comparison",s["routes"][0]["reason"])
    def test_header_hold(self):
        s,_,_=run({p.ROUTES[0][1]:p.legacy.Hold("header_directive"),p.ROUTES[1][1]:B})
        self.assertEqual(s["routes"][0]["reason"],"header_directive")
    def test_network_failure(self):
        s,_,_=run({p.ROUTES[0][1]:URLError("test"),p.ROUTES[1][1]:B})
        self.assertEqual(s["routes"][0]["reason"],"network_failure")
    def test_directive_not_reproduced(self):
        d=p.compare(b"User-agent: *\nAllow: /\n# noai\n",p.ROUTES[0][2])
        self.assertEqual(d["dispositions"]["shadow"]["status"],"held")
        self.assertEqual(d["projection_status"],"publisher_directive_present");self.assertIsNone(d["records"])
    def test_nonrobots_not_archived(self):
        d=p.compare(b"<html>not robots</html>",p.ROUTES[0][2]);self.assertIsNone(d["records"])
        self.assertEqual(d["projection_status"],"non_robots_response")
    def test_omitted_comment_changes_budget(self):
        d=p.compare(A+b"# ***\n",p.ROUTES[0][2])
        self.assertEqual(d["projection_status"],"replay_differs");self.assertFalse(d["replay_equal"])
        self.assertEqual(d["dispositions"]["shadow"]["status"],"held")
    def test_projection_budget(self):
        d=p.compare(b"User-agent: *\n"+b"Disallow: /a\n"*513,p.ROUTES[0][2]);self.assertEqual(d["projection_status"],"projection_budget")
        self.assertIsNone(d["records"])
    def test_manifest_roundtrip_and_tamper(self):
        s,e,_=run({p.ROUTES[0][1]:A,p.ROUTES[1][1]:B})
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"out";p.write(path,s,e);self.assertEqual(p.verify(path),s)
            (path/"private-policy-evidence.json").write_text("[]")
            with self.assertRaises(p.legacy.Hold):p.verify(path)
    def test_replay_binding(self):
        s,e,_=run({p.ROUTES[0][1]:A,p.ROUTES[1][1]:B})
        e[0]["records"]=["User-agent: *","Disallow: /"]
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"out";p.write(path,s,e)
            with self.assertRaises(p.legacy.Hold):p.verify(path)
if __name__=="__main__":unittest.main()
