"""Synthetic positives and guard failures; zero actual HTTP in unit tests."""
import copy
import unittest
from pathlib import Path
from urllib.error import HTTPError
import test_editorial_evidence_action as p

def cases():
    return p.load_plan(Path(".v6024-input/evidence-plan.json"),Path(".v6024-input/offline-routing.json"))

def spec():
    return dict(id="B01",route="techcrunch",title="Example update",url="https://techcrunch.com/example/",declared_calendar_date="2026-12-17",scope_groups={"plans":["free","pro"]})

def page(c,extra="",canonical=None,title=None,body=True):
    t=title or c["title"]
    u=canonical or c["url"]
    prose="<p>"+("A product has a limited Free and Pro availability statement. "*3)+"</p><p>"+("The reported update is described with explicit limits rather than speculation. "*3)+"</p>" if body else ""
    return (f'<html><head><link rel="canonical" href="{u}"><meta property="og:title" content="{t}"><meta property="article:published_time" content="2026-12-17">{extra}</head><body><article><h1>{t}</h1>{prose}</article></body></html>').encode()

class Cases(unittest.TestCase):
    def test_positive(self):
        c=spec();r=p.inspect(c,page(c))
        self.assertEqual(r["status"],"evidence_review_candidate")
        self.assertEqual(r["scope_signals"],{"plans":True})
        self.assertTrue(all(r[k] is False for k in p.FLAGS))
        self.assertNotIn("Free and Pro",str(r))
    def test_canonical(self):
        c=spec();self.assertEqual(p.inspect(c,page(c,canonical="https://techcrunch.com/other/"))["reason"],"canonical_unconfirmed")
    def test_title_change(self):
        c=spec();self.assertEqual(p.inspect(c,page(c,title="Another story"))["reason"],"desk_title_unconfirmed")
    def test_declared_conflict(self):
        c=spec();self.assertEqual(p.inspect(c,page(c,extra='<meta property="og:title" content="Conflicting">'))["reason"],"declared_title_unconfirmed")
    def test_no_prior_title(self):
        c=spec();raw=page(c);c["title"]=None
        self.assertEqual(p.inspect(c,raw)["reason"],"desk_title_unconfirmed")
    def test_directive(self):
        c=spec();self.assertEqual(p.inspect(c,page(c,extra='<meta name="robots" content="noai">'))["reason"],"meta_directive")
    def test_access(self):
        c=spec();raw=page(c).decode().replace("<article>","<article class='paywall'>")
        self.assertEqual(p.inspect(c,raw.encode())["reason"],"access_restricted_signal")
    def test_date(self):
        c=spec();c["declared_calendar_date"]="2026-12-18"
        self.assertEqual(p.inspect(c,page(c))["reason"],"date_unconfirmed")
    def test_no_body(self):
        c=spec();self.assertEqual(p.inspect(c,page(c,body=False))["reason"],"body_unconfirmed")
    def test_terms_not_semantic(self):
        c=spec();r=p.inspect(c,page(c));self.assertFalse(r["scope_verified"])
        c["scope_groups"]={"absent":["missing term"]}
        r=p.inspect(c,page(c));self.assertEqual(r["scope_signals"],{"absent":False})
    def test_pinned_plan_and_no_network_on_denial(self):
        if not Path(".v6024-input/evidence-plan.json").exists():self.skipTest("private plan absent")
        cs=cases();calls=[]
        def get(url):
            calls.append(url);return b"User-agent: *\nDisallow: /\n"
        r=p.observe(cs,get,"test","head");self.assertEqual(len(calls),4);self.assertEqual(r["page_requests"],0)
        self.assertEqual(p.summary(r)["reasons"],{"robots_disallowed":4})
        altered=copy.deepcopy(r);altered["cases"][0]["writer_authorized"]=True
        with self.assertRaises(p.net.Hold):p.validate(altered,cs)
    def test_pinned_plan_http_no_retry(self):
        if not Path(".v6024-input/evidence-plan.json").exists():self.skipTest("private plan absent")
        cs=cases();calls=[]
        def get(url):
            calls.append(url)
            if url.endswith("/robots.txt"):return b"User-agent: *\nAllow: /\n"
            raise HTTPError(url,503,"unavailable",{},None)
        r=p.observe(cs,get,"test","head")
        self.assertEqual(len(calls),8);self.assertEqual(r["page_requests"],4)
        self.assertEqual(p.summary(r)["reasons"],{"http_error":4})
if __name__=="__main__":unittest.main()
