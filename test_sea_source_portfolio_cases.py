import datetime as dt
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError
import test_sea_source_portfolio as p
import test_specialist_discovery as base
NOW=dt.datetime(2026,12,30,12,tzinfo=dt.timezone.utc)
ROUTE=p.ROUTES[0]
URL="https://www.malaymail.com/news/malaysia/2026/12/30/example/1"
def item(link=URL,date="Wed, 30 Dec 2026 08:00:00 +0000",title="Example"):
    return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate><description>private example</description></item>"
def rss(*items):return ("<rss version=\"2.0\"><channel>"+"".join(items)+"</channel></rss>").encode()
class Pilot(unittest.TestCase):
    def test_fresh_candidate_only(self):
        rows,_=p.parse(rss(item()),ROUTE,NOW)
        self.assertEqual(rows[0]["lane"],"fresh_news")
        self.assertTrue(all(rows[0][k] is False for k in p.FLAGS))
        self.assertIsNone(rows[0]["reviewed_geography_tags"])
        self.assertNotIn("private example",str(rows))
    def test_unknown_timezone(self):
        rows,_=p.parse(rss(item(date="Wed, 30 Dec 2026 08:00:00 -0000")),ROUTE,NOW)
        self.assertEqual(rows[0]["lane"],"unconfirmed")
    def test_calendar_only(self):
        rows,_=p.parse(rss(item(date="2026-12-29")),ROUTE,NOW)
        self.assertEqual(rows[0]["lane"],"contextual_discovery")
    def test_duplicate_date_conflict(self):
        rows,c=p.parse(rss(item(),item(date="Tue, 29 Dec 2026 08:00:00 +0000")),ROUTE,NOW)
        self.assertEqual(rows[0]["lane"],"unconfirmed");self.assertEqual(c["duplicate_observations"],1)
    def test_older_and_future(self):
        for d in ("Sun, 20 Dec 2026 08:00:00 +0000","Thu, 31 Dec 2026 08:00:00 +0000"):
            self.assertEqual(p.parse(rss(item(date=d)),ROUTE,NOW)[0][0]["lane"],"held")
    def test_outside_host(self):
        with self.assertRaises(base.Hold):p.parse(rss(item(link="https://external.example/story")),ROUTE,NOW)
    def test_missing_title(self):
        with self.assertRaises(base.Hold):p.parse(rss(item(title="")),ROUTE,NOW)
    def test_empty_feed(self):self.assertEqual(p.parse(rss(),ROUTE,NOW)[0],[])
    def test_html_not_feed(self):
        with self.assertRaises(base.Hold):p.parse(b"<html>listing</html>",ROUTE,NOW)
    def test_cap(self):
        rows,c=p.parse(rss(*(item(link=URL+str(i)) for i in range(35))),ROUTE,NOW)
        self.assertEqual(len(rows),30);self.assertEqual(c["cap_excluded"],5)
    def test_disallowed(self):
        calls=[]
        def get(u):calls.append(u);return b"User-agent: *\nDisallow: /\n"
        s,r=p.observe(get,lambda:NOW,"1","head")
        self.assertEqual(len(calls),3);self.assertEqual(s["requests"],3);self.assertEqual(r,[])
    def test_allowed_one_each_and_private_verify(self):
        calls=[]
        def get(u):
            calls.append(u)
            if u.endswith("/robots.txt"):return b"User-agent: *\nDisallow:\n"
            return rss(item()) if u==ROUTE[1] else rss()
        s,r=p.observe(get,lambda:NOW,"1","head")
        self.assertEqual(len(calls),6);self.assertEqual(s["retained"],1)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"result";p.write(out,s,r);self.assertEqual(p.verify(out),s)
            (out/"private-leads.json").write_text("[]")
            with self.assertRaises(base.Hold):p.verify(out)
    def test_http_403_no_retry(self):
        calls=[]
        def get(u):calls.append(u);raise HTTPError(u,403,"blocked",None,None)
        s,r=p.observe(get,lambda:NOW,"1","head")
        self.assertEqual(len(calls),3);self.assertTrue(all(x["http_status"]==403 for x in s["routes"]))
if __name__=="__main__":unittest.main()
