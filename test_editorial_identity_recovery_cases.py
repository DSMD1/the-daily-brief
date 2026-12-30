"""Observed-layout positive controls and false-binding negative controls."""
import copy,json,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_editorial_identity_recovery as p

def fixture(id):
    route="defector" if id=="B02" else "hypebeast_fashion"
    host="defector.com" if id=="B02" else "hypebeast.com"
    return dict(id=id,source=host,route=route,url="https://"+host+"/example",title="Example Article",
                declared_calendar_date="2026-12-17",scope_groups={})
def markup(c,brand=None,og=None,schema_url=None,header=None,extra="",root_extra="",h1_extra="",other=""):
    brand=brand or ("Defector" if c["id"]=="B02" else "Hypebeast")
    og=og or (c["title"]+" | "+brand if c["id"]=="B02" else c["title"])
    schema=json.dumps({"@type":"NewsArticle","headline":c["title"],"publisher":{"name":brand},"mainEntityOfPage":{"@id":schema_url or c["url"]}})
    heading=f'<h1 class="post-body-title" {h1_extra}>{c["title"]}</h1>'
    if c["id"]=="E7":
        heading=f'<div id="post-123" class="post-container post-status-publish" {root_extra}><section class="post"><div id="post-upper" class="post-upper"><div class="container-fluid"><header class="{header or "post-header"}">{heading}</header></div></div></section></div>'
    else:heading='<main>'+heading+'</main>'
    body='<article><p>'+('A reported product announcement with scoped details. '*4)+'</p><p>'+('The article provides some additional context and limits. '*4)+'</p></article>'
    return (f'<html><head><link rel="canonical" href="{c["url"]}"><meta property="og:title" content="{og}"><meta property="article:published_time" content="2026-12-17"><script type="application/ld+json">{schema}</script>{extra}</head><body>{heading}{body}{other}</body></html>').encode()

class Cases(unittest.TestCase):
    def test_defector_schema_brand(self):
        c=fixture("B02");r=p.inspect(c,markup(c))
        self.assertEqual(r["prior_status"],"held")
        self.assertEqual(r["candidate_status"],"evidence_review_candidate")
        self.assertEqual(r["headline_field_relations"]["og_title"],{"brand_suffix":1})
        self.assertEqual(r["publisher_alias_status"],"confirmed_same_page_alias")
        self.assertTrue(all(r[k] is False for k in p.FLAGS))
    def test_defector_wrong_brand(self):
        c=fixture("B02")
        self.assertEqual(p.inspect(c,markup(c,brand="Other"))["candidate_status"],"held")
    def test_defector_unbound_schema(self):
        c=fixture("B02")
        self.assertEqual(p.inspect(c,markup(c,schema_url="https://defector.com/other"))["candidate_status"],"held")
    def test_title_conflict(self):
        c=fixture("B02")
        self.assertEqual(p.inspect(c,markup(c,og="Example Different Article | Defector"))["candidate_status"],"held")
    def test_conflicting_brand(self):
        c=fixture("B02")
        self.assertEqual(p.inspect(c,markup(c,extra='<meta property="og:site_name" content="Other">'))["candidate_status"],"held")
    def test_hype_narrow_header(self):
        c=fixture("E7");r=p.inspect(c,markup(c))
        self.assertEqual(r["prior_headline_status"],"visible_h1_missing")
        self.assertTrue(r["candidate_header_scope_used"])
        self.assertEqual(r["candidate_status"],"evidence_review_candidate")
    def test_wrong_header(self):
        c=fixture("E7")
        r=p.inspect(c,markup(c,header="site-header"))
        self.assertFalse(r["candidate_header_scope_used"]);self.assertEqual(r["candidate_status"],"held")
    def test_hidden_root(self):
        c=fixture("E7");r=p.inspect(c,markup(c,root_extra="hidden"))
        self.assertFalse(r["candidate_header_scope_used"]);self.assertEqual(r["candidate_status"],"held")
    def test_hidden_h1(self):
        c=fixture("E7");r=p.inspect(c,markup(c,h1_extra='aria-hidden="true"'))
        self.assertFalse(r["candidate_header_scope_used"]);self.assertEqual(r["candidate_status"],"held")
    def test_multiple_heading(self):
        c=fixture("E7");r=p.inspect(c,markup(c,other="<nav><h1>Other</h1></nav>"))
        self.assertFalse(r["candidate_header_scope_used"]);self.assertEqual(r["candidate_status"],"held")
    def test_directive_access(self):
        for id in p.IDS:
            c=fixture(id)
            for raw in (markup(c,extra='<meta name="robots" content="noai">'),markup(c).replace(b'<article>',b'<article class="paywall">')):
                r=p.inspect(c,raw);self.assertEqual(r["candidate_status"],"held")
                self.assertEqual(r["candidate_reason"],"prior_guard_not_passed")
    def test_date_and_body_not_promoted(self):
        c=fixture("E7");c["declared_calendar_date"]="2026-12-18"
        r=p.inspect(c,markup(c));self.assertEqual(r["candidate_status"],"identity_candidate")
        self.assertEqual(r["candidate_reason"],"date_unconfirmed")
    def test_no_requests_on_robots_denial(self):
        c=[fixture(i) for i in p.IDS];calls=[]
        def get(url):calls.append(url);return b"User-agent: *\nDisallow: /\n"
        r=p.observe(c,get,"fake","fake");self.assertEqual(len(calls),2);self.assertEqual(r["page_requests"],0)
        self.assertEqual(p.summary(r)["candidate_statuses"],{"held":2})
        x=copy.deepcopy(r);x["cases"][0]["writer_authorized"]=True
        with self.assertRaises(p.p.net.Hold):p.validate(x,c)
    def test_actual_frozen_parents(self):
        roots=[Path(".v6024-input/evidence-plan.json"),Path(".v6024-input/offline-routing.json"),Path(".v6024-actual")]
        if not all(x.exists() for x in roots):self.skipTest("private inputs absent")
        self.assertEqual([r["id"] for r in p.freeze(*roots)],list(p.IDS))
if __name__=="__main__":unittest.main()
