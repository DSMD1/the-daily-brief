import datetime as dt
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
import test_complementary_collection as p
import test_specialist_layout_dates_cases as m
import test_hypebeast_layout_cases as h

NOW=dt.datetime(2026,12,30,8,tzinfo=p.UTC)
def rss(url,title="Fixture policy report today",date="Wed, 30 Dec 2026 07:00:00 GMT"):
    return f'<rss><channel><item><title>{title}</title><link>{url}</link><pubDate>{date}</pubDate><description>PRIVATE SUMMARY</description></item></channel></rss>'.encode()
class Cases(unittest.TestCase):
    def get(self,u,agent):
        if u in {r[2] for r in p.ordinary.FEEDS}:
            if u==p.ordinary.FEEDS[0][2]:return rss("https://www.info.gov.hk/gia/test.htm")
            return b"<rss><channel/></rss>"
        for n,route in p.SITES.items():
            if u==route[1]:return ("User-agent: *\nAllow: /\nSitemap: "+route[2]).encode()
            if u==route[2]:return p.sitemap.Tests().doc(route,dates=("2026-12-30T07:00:00Z",))
        if u.endswith("/robots.txt"):return b"User-agent: *\nAllow: /"
        if u==p.HK[6]:return rss("https://www.info.gov.hk/gia/test.htm")
        if u==p.ROW[6]:return rss("https://restofworld.org/2026/fixture/")
        if u==p.MUSIC["thekmeal_hiphop"][1]:return m.page(m.kc())
        if u==p.MUSIC["stereogum_all"][1]:return m.page(m.sc())
        if u==p.fashion.ENDPOINT:return h.page(h.card())
        raise AssertionError(u)
    def batch(self,get=None):return p.observe(get or self.get,lambda:NOW,"1","a"*40)
    def test_matched(self):
        private,s=self.batch()
        self.assertEqual(s["requests"],49)
        self.assertEqual(s["baseline_rows"],1)
        self.assertEqual(s["complementary_observations"],7)
        self.assertEqual(s["additional_distinct_normalized_urls"],6)
        self.assertEqual(s["comparison_counts"]["same_normalized_url"],1)
        self.assertEqual(s["complementary_lane_counts"],dict(fresh_declared=4,contextual=2,unconfirmed=1,held=0))
        self.assertEqual(s["comparable_fresh_new_urls"],3)
        self.assertNotIn("PRIVATE SUMMARY",str(private))
        self.assertNotIn("Fixture policy report today",str(s))
        self.assertNotIn("https://www.info.gov.hk/gia/test.htm",str(s))
        self.assertEqual(s["source_ready"],0)
    def test_replay(self):
        a,b=self.batch();self.assertEqual((a,b),self.batch())
    def test_block_robots(self):
        seen=[]
        def get(u,a):
            seen.append(u)
            if u=="https://thekmeal.com/robots.txt":return b"User-agent: *\nDisallow: /"
            return self.get(u,a)
        _,s=self.batch(get)
        self.assertEqual(s["requests"],48);self.assertNotIn(p.MUSIC["thekmeal_hiphop"][1],seen)
    def test_baseline_partial(self):
        def get(u,a):
            if u==p.ordinary.FEEDS[1][2]:raise HTTPError(u,302,"redirect",{},None)
            return self.get(u,a)
        _,s=self.batch(get);self.assertEqual(s["baseline_status"],"partial")
    def test_empty_baseline_not_ordinary_success(self):
        def get(u,a):
            if u in {r[2] for r in p.ordinary.FEEDS}:return b"<rss><channel/></rss>"
            return self.get(u,a)
        _,s=self.batch(get);self.assertEqual(s["baseline_status"],"empty")
    def test_fashion_time_not_fresh(self):
        private,_=self.batch()
        row=next(x for x in private["leads"] if x["route_id"]==p.fashion.RID)
        self.assertEqual(row["lane"],"unconfirmed")
    def test_link_only_not_novelty(self):
        private,s=self.batch()
        self.assertTrue(any(x["relation"]=="link_only_no_title_comparison" for x in private["comparison"]))
        self.assertFalse(s["event_identity_verified"])
    def test_exact_title_other_url(self):
        def get(u,a):
            if u==p.HK[6]:return rss("https://www.info.gov.hk/gia/another.htm")
            return self.get(u,a)
        _,s=self.batch(get);self.assertEqual(s["comparison_counts"]["same_normalized_title"],1)
    def test_manifest(self):
        private,s=self.batch()
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"out";p.write(out,private,s);self.assertEqual(p.verify(out),s)
            (out/"private-cohort.json").write_text("{}")
            with self.assertRaises(ValueError):p.verify(out)
    def test_no_promotion(self):
        private,s=self.batch()
        private["leads"][0]["source_ready"]=True
        with self.assertRaises(ValueError):p.validate(private,s)
    def test_old_news_not_fresh(self):
        def get(u,a):
            if u==p.ROW[6]:return rss("https://restofworld.org/2026/fixture/",date="Sat, 26 Dec 2026 07:00:00 GMT")
            return self.get(u,a)
        private,_=self.batch(get);self.assertEqual(next(x for x in private["leads"] if x["route_id"]==p.ROW[0])["lane"],"contextual")
if __name__=="__main__":unittest.main()
