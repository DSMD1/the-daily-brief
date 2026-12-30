import unittest
import datetime as dt
import tempfile
from pathlib import Path
from urllib.error import HTTPError
import test_fashion_portfolio as f
NOW=dt.datetime(2026,12,30,9,tzinfo=dt.timezone.utc)
def card(url,t=""):
    return f'<article><h2><a href="{url}">Example</a></h2>{t}</article>'
def time(value):return f'<time itemprop="datePublished" datetime="{value}"></time>'
def page(*cards):return ("<main>"+"".join(cards)+"</main>").encode()
class Cases(unittest.TestCase):
    def test_vogue_scope(self):
        rows,c=f.parse(page(card("/article/designer",time("2026-12-30T08:00:00Z")),card("/fashion"),card("/slideshow/other"),card("https://evil.example/article/test")),f.ROUTES[0],NOW)
        self.assertEqual(len(rows),1);self.assertEqual(c["out_of_scope"],3);self.assertEqual(rows[0]["lane"],"fresh_news")
        self.assertFalse(rows[0]["publication_authorized"])
    def test_hypebeast_path_not_date(self):
        r,_=f.parse(page(card("/2026/12/test-story")),f.ROUTES[1],NOW)
        self.assertEqual(r[0]["lane"],"unconfirmed")
    def test_tfl_calendar(self):
        r,_=f.parse(page(card("/fashion-industry-news/",time("2026-12-29"))),f.ROUTES[2],NOW)
        self.assertEqual(r[0]["lane"],"contextual_discovery")
    def test_old_calendar(self):
        r,_=f.parse(page(card("/article/abc",time("2026-12-01"))),f.ROUTES[0],NOW)
        self.assertEqual(r[0]["lane"],"held")
    def test_relative_not_publication(self):
        r,_=f.parse(page(card("/article/abc","<time>2 hours ago</time>")),f.ROUTES[0],NOW)
        self.assertEqual(r[0]["lane"],"unconfirmed")
    def test_duplicate_conflict(self):
        r,c=f.parse(page(card("/article/abc",time("2026-12-29")),card("/article/abc",time("2026-12-30"))),f.ROUTES[0],NOW)
        self.assertEqual(r[0]["reason"],"conflicting_declarations");self.assertEqual(c["duplicate_observations"],1)
    def test_unknown_zone(self):
        r,_=f.parse(page(card("/article/abc",time("2026-12-30T08:00:00-00:00"))),f.ROUTES[0],NOW)
        self.assertEqual(r[0]["lane"],"unconfirmed")
    def test_no_valid(self):
        with self.assertRaises(f.base.Hold):f.parse(page(card("/fashion")),f.ROUTES[0],NOW)
    def test_cap(self):
        r,c=f.parse(page(*(card("/article/test-"+str(i)) for i in range(35))),f.ROUTES[0],NOW)
        self.assertEqual(len(r),30);self.assertEqual(c["cap_excluded"],5)
    def test_robots_and_bounded(self):
        calls=[]
        def get(u):
            calls.append(u)
            if u=="https://hypebeast.com/robots.txt":raise HTTPError(u,403,"",{},None)
            if u.endswith("/robots.txt"):return b"User-agent: *\nDisallow: /\n" if "fashionlaw" in u else b"User-agent: *\nAllow: /\n"
            return page(card("/article/abc"))
        s,r=f.observe(get,lambda:NOW,"1","head")
        self.assertEqual(s["requests"],4);self.assertEqual(len(r),1);self.assertEqual(len(calls),4)
        self.assertFalse(s["registry_adopted"])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out";f.write(p,s,r);self.assertEqual(f.verify(p),s)
            (p/"private-leads.json").write_text("[]")
            with self.assertRaises(f.base.Hold):f.verify(p)
    def test_max_requests(self):
        calls=[]
        def get(u):
            calls.append(u)
            if u.endswith("/robots.txt"):return b"User-agent: *\nAllow: /\n"
            return page(card("/article/abc"))
        s,_=f.observe(get,lambda:NOW,"1","head");self.assertEqual(s["requests"],6)
if __name__=="__main__":unittest.main()
