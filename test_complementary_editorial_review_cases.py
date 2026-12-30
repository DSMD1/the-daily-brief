import datetime as dt,json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_complementary_editorial_review as p
NOW=dt.datetime(2026,12,30,13,tzinfo=dt.timezone.utc)
def spec(route="euronews",lane="fresh_declared",**kw):
    return dict(case_id="E1",route_id=route,lane=lane,url_hash="a"*64,target="https://example.test/story",declared_date_utc="2026-12-30T12:00:00+00:00",**kw)
def page(s,title="Local transport policy announced",date="2026-12-30T12:00:00Z",typ="NewsArticle",extra="",schema_extra=None,heading=None,canon=None):
    a={"@type":typ,"url":s["target"],"headline":title,"datePublished":date,"author":{"name":"Fixture reporter"}}
    a.update(schema_extra or {})
    return (f'<html><head><link rel="canonical" href="{canon or s["target"]}"><meta property="og:title" content="{title}"><script type="application/ld+json">{json.dumps(a)}</script></head><body><article><h1>{heading or title}</h1><div class="article-body"><p>{"Test article paragraph. "*8}</p><p>{"Second paragraph. "*8}</p></div></article>{extra}</body></html>').encode()
class Cases(unittest.TestCase):
    def test_cjk(self):
        self.assertGreater(p.cjk_score("政府公布指定培訓計劃","指定培訓計劃簽證實施方案公布"),0)
        self.assertEqual(p.cjk_score("港匯指數","English news"),0)
    def test_retrieval(self):
        b=[dict(url="https://example.test/one",title="指定培訓計劃簽證實施方案公布"),dict(url="https://example.test/two",title="香港生活新聞")]
        r=p.matches("政府公布指定培訓計劃",b);self.assertEqual(r[0]["baseline_url_hash"],p.digest(b[0]["url"]))
        self.assertNotIn("指定培訓計劃",str(r))
    def test_no_match(self):self.assertEqual(p.matches("港匯指數",[dict(url="https://example.test/one",title="English news")]),[])
    def test_canonical_gate(self):
        s=spec();self.assertEqual(p.inspect(s,page(s,canon="https://elsewhere.test/story"),[])["reason"],"canonical_unconfirmed")
    def test_title_gate(self):
        s=spec();self.assertEqual(p.inspect(s,page(s,heading="Different question"),[])["reason"],"headline_unconfirmed")
    def test_paywall(self):
        s=spec();r=p.inspect(s,page(s,schema_extra={"isAccessibleForFree":False}),[])
        self.assertEqual(r["reason"],"access_restricted_signal");self.assertNotIn("headline_sha256",r)
    def test_publish_date(self):
        s=spec();r=p.inspect(s,page(s),[])
        self.assertEqual(r["date_status"],"timestamp_declaration_agrees");self.assertEqual(r["status"],"metadata_review_candidate")
        self.assertFalse(r["source_ready"]);self.assertFalse(r["editorial_value_verified"]);self.assertFalse(r["publication_time_verified"])
        self.assertEqual(r["genre_signal"],"schema_news_type_only")
        self.assertNotIn("Test article paragraph",str(r));self.assertNotIn("Local transport policy",str(r))
    def test_genre_priority(self):
        self.assertEqual(p.genre_signal(["NewsArticle"],["Ideas / Contributor"]),"opinion_or_contributor_signal")
        self.assertEqual(p.genre_signal(["ReviewNewsArticle"],[]),"review_or_roundup_signal")
    def test_dates(self):
        s=spec();self.assertEqual(p.date_decision(["2026-12-30T12:00:00"],s),"invalid_or_conflicting")
        self.assertEqual(p.date_decision(["2026-12-30T12:00:00-00:00"],s),"invalid_or_conflicting")
        self.assertEqual(p.date_decision(["2026-12-30"],s),"calendar_only")
        self.assertEqual(p.date_decision(["2026-12-30T12:00:00Z","2026-12-30T06:00:00Z"],s),"invalid_or_conflicting")
    def test_specialist_day_not_verified(self):
        s=spec();s["declared_date_utc"]=None;s["declared_calendar_date"]="2026-12-30"
        r=p.inspect(s,page(s),[]);self.assertEqual(r["date_status"],"calendar_label_agrees");self.assertFalse(r["publication_time_verified"])
    def test_display_date(self):
        s=spec();s["declared_date_utc"]=None;s["display_timestamp_utc"]="2026-12-30T12:00:00Z"
        self.assertEqual(p.date_decision(["2026-12-30T12:00:00Z"],s),"publication_declaration_matches_display")
        self.assertEqual(p.date_decision([],s),"no_explicit_publication_declaration")
    def test_directive(self):
        s=spec();raw=page(s).replace(b"<head>",b'<head><meta name="robots" content="noarchive">')
        self.assertEqual(p.inspect(s,raw,[])["reason"],"meta_directive")
    def test_kyiv_sidebar(self):
        s=spec("kyiv_independent")
        raw=page(s,extra='<article class="NewsFeedSideItem_item__5V7ml"><p>'+("Unrelated content. "*12)+'</p></article>')
        self.assertEqual(p.inspect(s,raw,[])["body_status"],"unique_scoped_prose_observed")
    def test_no_retry(self):
        rows=[]
        for i,n in enumerate((*p.REVIEW_ROUTES,"row_latest","hypebeast_fashion")):
            z=spec(n);z.update(case_id=f"E{i+1}",target=f"https://{n}.test/story{i}");rows.append(z)
        hits=[]
        def get(url,agent):
            hits.append(url)
            if url.endswith("/robots.txt"):
                if "row_latest" in url:raise HTTPError(url,403,"forbidden",{},None)
                return b"User-agent: *\nAllow: /"
            return page(next(r for r in rows if r["target"]==url))
        with patch.object(p,"freeze",return_value=({"baseline":[]},{},rows)):
            r=p.observe(None,get,lambda:NOW,"1","a"*40)
        self.assertEqual(r["robots_requests"],6);self.assertEqual(r["page_requests"],6)
        self.assertEqual(hits.count("https://row_latest.test/robots.txt"),1)
        self.assertFalse(any("row_latest.test/story" in v for v in hits))
    def test_reuse_prior_no_page(self):
        rows=[]
        for i,n in enumerate((*p.REVIEW_ROUTES,"row_latest","hypebeast_fashion")):
            z=spec(n);z.update(case_id=f"E{i+1}",target=f"https://{n}.test/story{i}",reuse_prior=(i==6));rows.append(z)
        hits=[]
        def get(url,agent):
            hits.append(url)
            if url.endswith("/robots.txt"):return b"User-agent: *\nAllow: /"
            return page(next(r for r in rows if r["target"]==url))
        with patch.object(p,"freeze",return_value=({"baseline":[]},{},rows)):
            r=p.observe(None,get,lambda:NOW,"1","a"*40)
        self.assertEqual(r["page_requests"],7);self.assertEqual(r["robots_requests"],6)
        self.assertEqual(r["cases"][6]["status"],"prior_context_review_reused")
        self.assertNotIn(rows[6]["target"],hits)
    def test_frozen_actual_if_available(self):
        root=Path(os.environ.get("V6015_INPUT",".v6015-actual"))
        if not root.exists():self.skipTest("private archive not present")
        p0,s,rows=p.freeze(root);self.assertEqual(len(rows),8)
        self.assertEqual(len({x["route_id"] for x in rows}),6)
if __name__=="__main__":unittest.main()
