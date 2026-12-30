import datetime as dt
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
import test_specialist_layout_dates as p
import test_specialist_discovery as b
NOW=dt.datetime(2026,12,30,8,tzinfo=b.UTC)
K,S=p.ROUTES
def kc(slug="story",date="December 29, 2026",extra="",classes="post56 post type-post status-publish category-k-hip-hop"):
    return f'<article class="{classes}"><div class="post56__text__inner"><h2 class="title56 component56"><a href="/{slug}/">Fixture</a></h2><div class="meta56 component56"><div class="meta56__item meta56__date">{date}</div>{extra}</div></div></article>'
def sc(id="123",date="December 29, 2026",extra=""):
    return f'<div class="PostCard_stackedWrapper__S21Fy"><div class="PostCard_left__N7nXY PostCard_textAlignLeft__gVr7x"><a class="PostCard_titleLink__xUJeU" href="/{id}/fixture/news">Fixture</a><div class="PostCard_dateWrapper__x37g9"><span>{date}</span></div>{extra}</div><a class="PostCard_cardImage__C9Ww7" href="/{id}/fixture/news"><img src="/image.jpg"/></a></div>'
def page(*cards):return ("<main>"+''.join(cards)+"</main>").encode()
class Tests(unittest.TestCase):
    def test_k_date(self):
        rows,c=p.layout(page(kc()),K,NOW)
        self.assertEqual(rows[0]["declared_calendar_date"],"2026-12-29");self.assertEqual(rows[0]["calendar_bucket"],"recent_calendar_7d");self.assertIsNone(rows[0]["declared_date_utc"])
        self.assertFalse(rows[0]["source_ready"])
    def test_s_date(self):
        rows,c=p.layout(page(sc()),S,NOW)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["declared_calendar_date"],"2026-12-29")
    def test_old_vs_new_same_response(self):
        rows,c,comp=p.compare(page(kc()),K,NOW)
        self.assertEqual(comp["matched_previously_missing"],1);self.assertEqual(comp["previous_date_states"],{"missing":1})
    def test_hkt_calendar_not_timestamp(self):
        rows,c=p.layout(page(kc("a","December 24, 2026"),kc("b","December 23, 2026"),kc("c","December 31, 2026")),K,NOW)
        self.assertEqual(c["recent_calendar_7d"],1);self.assertEqual(c["older_calendar_label"],1);self.assertEqual(c["future_calendar_label"],1)
        self.assertTrue(all(r["declared_date_utc"] is None for r in rows))
    def test_no_date_path_or_relative(self):
        rows,c=p.layout(page(kc("2026","Yesterday"),kc("other","December 40, 2026")),K,NOW)
        self.assertEqual(c["invalid_calendar_label"],2);self.assertEqual(rows,[])
    def test_k_wrong_category(self):
        with self.assertRaises(b.Hold):p.layout(page(kc(classes="post56 post type-post status-publish category-music")),K,NOW)
    def test_sidebar_excluded(self):
        rows,c=p.layout(page(kc("good"),"<aside>"+kc("bad")+"</aside>"),K,NOW)
        self.assertEqual(len(rows),1);self.assertTrue(rows[0]["link"].endswith("/good/"))
    def test_multiple_date(self):
        rows,c=p.layout(page(kc(extra='<div class="meta56__item meta56__date">December 28, 2026</div>')),K,NOW)
        self.assertEqual(c["ambiguous_card"],1);self.assertEqual(rows,[])
    def test_multiple_title(self):
        rows,c=p.layout(page(sc(extra='<a class="PostCard_titleLink__xUJeU" href="/321/another/news">Another</a>')),S,NOW)
        self.assertEqual(c["ambiguous_card"],1);self.assertEqual(rows,[])
    def test_date_outside_card(self):
        raw=b'<main><div class="PostCard_left__N7nXY"><a class="PostCard_titleLink__xUJeU" href="/123/a/news">A</a></div><div class="PostCard_dateWrapper__x37g9">December 29, 2026</div></main>'
        rows,c=p.layout(raw,S,NOW);self.assertEqual(c["ambiguous_card"],1)
    def test_s_no_fuzzy_class_match(self):
        with self.assertRaises(b.Hold):p.layout(page(sc().replace("PostCard_left__N7nXY","PostCard_left__changed")),S,NOW)
    def test_duplicate_same_date(self):
        rows,c=p.layout(page(kc(),kc()),K,NOW);self.assertEqual(len(rows),1);self.assertEqual(c["duplicate_url"],1)
    def test_conflict_same_link(self):
        rows,c=p.layout(page(kc(),kc(date="December 28, 2026")),K,NOW);self.assertEqual(c["conflicting_urls"],1);self.assertEqual(rows,[])
    def test_directive(self):
        with self.assertRaises(b.Hold):p.layout(b'<meta name="robots" content="noarchive">'+page(kc()),K,NOW)
    def test_future_and_older_still_audit_only(self):
        rows,_=p.layout(page(sc("1","December 1, 2026"),sc("2","January 1, 2027")),S,NOW)
        self.assertEqual(len(rows),2);self.assertFalse(any(x["source_ready"] for x in rows))
    def test_caps(self):
        rows,c=p.layout(page(*(kc("slug-"+str(i)) for i in range(40))),K,NOW);self.assertEqual((len(rows),c["cap_excluded"]),(30,10))
    def test_bad_link(self):
        rows,c=p.layout(page(sc().replace("/123/fixture/news","https://other.test/123/fixture/news")),S,NOW);self.assertEqual(c["invalid_link_or_title"],1)
    def test_bounds_requests(self):
        calls=[]
        def get(url):
            calls.append(url)
            if url.endswith("/robots.txt"):return b"User-agent: *\nDisallow:"
            return page(kc()) if url==K[1] else page(sc())
        s,rows=p.observe(get,lambda:NOW,"1","head")
        self.assertEqual((len(calls),s["requests"],len(rows)),(4,4,2));self.assertEqual(set(calls),{K[1],S[1],"https://thekmeal.com/robots.txt","https://stereogum.com/robots.txt"})
        self.assertEqual(s["verified_timestamps"],0)
    def test_forbidden_no_retry(self):
        def get(url):raise HTTPError(url,403,"blocked",{},None)
        s,_=p.observe(get,lambda:NOW,"1","head");self.assertEqual(s["requests"],2)
    def test_manifest(self):
        s,rows=p.observe(lambda _:b"bad",lambda:NOW,"1","head")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result";p.write(out,s,rows);self.assertEqual(p.verify(out),s)
            (out/"private-leads.json").write_text("[]")
            with self.assertRaises(b.Hold):p.verify(out)
