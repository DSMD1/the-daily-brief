import datetime as dt
import tempfile
from pathlib import Path
import unittest
from urllib.error import HTTPError
import test_specialist_date_feeds as p
import test_specialist_discovery as b

NOW=dt.datetime(2026,12,30,8,tzinfo=b.UTC)
def rss(host,dates):
    return ('<rss version="2.0"><channel>'+''.join(f'<item><link>https://{host}/story-{i}</link><title>Fixture</title><pubDate>{x}</pubDate><description>Not retained</description><enclosure url="https://evil.test/audio.mp3"/></item>' for i,x in enumerate(dates))+'</channel></rss>').encode()
def card(time):
    return ('<main><article><h2><a href="/story">Fixture</a></h2>'+time+'</article></main>').encode()
class Tests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(len(p.ROUTES),6)
        self.assertFalse(set(r[1] for r in p.ROUTES)&set(r[1] for r in b.ROUTES))
    def test_rss_date_windows(self):
        rows,c=p.parse(rss("www.theguardian.com",["Wed, 30 Dec 2026 07:00:00 GMT","Sat, 26 Dec 2026 07:00:00 +0000","Tue, 01 Dec 2026 07:00:00 GMT","Wed, 30 Dec 2026 07:00:00 -0000",""]),p.ROUTES[0],NOW)
        self.assertEqual([x["date_state"] for x in rows],["fresh_36h","context_7d_only","invalid_or_unzoned","missing"])
        self.assertEqual(c["date_older"],1)
        self.assertNotIn("title",rows[0])
        self.assertNotIn("description",rows[0])
    def test_rss_offset(self):self.assertEqual(p.rfc_date("Wed, 30 Dec 2026 15:00:00 +0800"),"2026-12-30T15:00:00+08:00")
    def test_rss_wrong_host(self):
        with self.assertRaises(b.Hold):p.parse(rss("evil.test",[""]),p.ROUTES[0],NOW)
    def test_koreatimes_feed_host_not_article_host(self):
        r,c=p.parse(rss("www.koreatimes.co.kr",["Wed, 30 Dec 2026 07:00:00 GMT"]),p.ROUTES[2],NOW)
        self.assertEqual(r[0]["coverage_hint"],"korean_music_candidate");self.assertFalse(r[0]["source_ready"])
        with self.assertRaises(b.Hold):p.parse(rss("feed.koreatimes.co.kr",[""]),p.ROUTES[2],NOW)
    def test_rss_empty(self):
        rows,c=p.parse(b'<rss><channel/></rss>',p.ROUTES[0],NOW);self.assertEqual(rows,[]);self.assertEqual(c["returned_rows"],0)
    def test_atom_updated_not_published(self):
        raw=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="https://www.theguardian.com/story"/><title>Fixture</title><updated>2026-12-30T07:00:00Z</updated></entry></feed>'
        rows,_=p.parse(raw,p.ROUTES[0],NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_atom_published(self):
        raw=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="https://www.theguardian.com/story"/><title>Fixture</title><published>2026-12-30T07:00:00Z</published></entry></feed>'
        rows,_=p.parse(raw,p.ROUTES[0],NOW);self.assertEqual(rows[0]["date_state"],"fresh_36h")
    def test_no_external_entity(self):
        with self.assertRaises(b.Hold):p.feed_rows(b'<!DOCTYPE x><rss/>')
    def test_html_date_declared(self):
        for i in (3,4,5):
            rows,_=p.parse(card('<time class="published" datetime="2026-12-30T07:00:00Z"></time>'),p.ROUTES[i],NOW)
            self.assertEqual(rows[0]["date_state"],"fresh_36h")
    def test_html_date_only(self):
        rows,_=p.parse(card('<time itemprop="datePublished">December 29, 2026</time>'),p.ROUTES[3],NOW)
        self.assertEqual(rows[0]["declared_calendar_date"],"2026-12-29");self.assertEqual(rows[0]["date_state"],"date_only");self.assertIsNone(rows[0]["declared_date_utc"])
    def test_relative_not_date(self):
        rows,_=p.parse(card('<time class="published">2 days ago</time>'),p.ROUTES[3],NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_plain_date_unknown(self):
        rows,_=p.parse(card('<time datetime="2026-12-30T07:00:00Z">December 30, 2026</time>'),p.ROUTES[3],NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_updated_or_event_not_published(self):
        rows,_=p.parse(card('<time itemprop="dateModified" class="updated" datetime="2026-12-30T07:00:00Z"></time><time itemprop="startDate" datetime="2026-12-30T07:00:00Z"></time>'),p.ROUTES[3],NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_conflicting_published_updated(self):
        rows,c=p.parse(card('<time itemprop="datePublished" class="updated" datetime="2026-12-30T07:00:00Z"></time>'),p.ROUTES[3],NOW);self.assertEqual(rows,[]);self.assertEqual(c["date_conflicting"],1)
    def test_card_date_conflict(self):
        rows,c=p.parse(card('<time itemprop="datePublished" datetime="2026-12-30T07:00:00Z"></time><time class="published" datetime="2026-12-29T07:00:00Z"></time>'),p.ROUTES[3],NOW);self.assertEqual(c["date_conflicting"],1);self.assertEqual(rows,[])
    def test_date_not_bound_multi_card(self):
        raw=b'<article><h2><a href="/story1">A</a></h2><h2><a href="/story2">B</a></h2><time class="published" datetime="2026-12-30T07:00:00Z"></time></article>'
        rows,_=p.parse(raw,p.ROUTES[3],NOW);self.assertEqual({r["date_state"] for r in rows},{"missing"})
    def test_date_path_never_inferred(self):
        raw=b'<article><h2><a href="/2026/12/29/story">A</a></h2></article>'
        rows,_=p.parse(raw,p.ROUTES[3],NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_no_media_links(self):
        self.assertIsNone(p.scoped_link("https://www.theguardian.com/audio.mp3",p.ROUTES[0]))
    def test_request_limit(self):
        calls=[];routes={r[1]:r for r in p.ROUTES}
        def get(u):
            calls.append(u)
            if u.endswith("/robots.txt"):return b'User-agent: *\nDisallow:'
            r=routes[u]
            return rss(r[5][0],["Wed, 30 Dec 2026 07:00:00 GMT"]) if r[2]=="rss" else card('<time class="published" datetime="2026-12-30T07:00:00Z"/>')
        s,rows=p.observe(get,lambda:NOW,"1","head")
        self.assertEqual((len(calls),s["requests"],len(rows)),(12,12,6))
        self.assertEqual(s["model_calls"],0);self.assertEqual(s["source_ready"],0)
    def test_robots_forbidden_no_retry(self):
        calls=[]
        def get(u):calls.append(u);raise HTTPError(u,403,"forbidden",{},None)
        s,_=p.observe(get,lambda:NOW,"1","head");self.assertEqual(len(calls),6);self.assertEqual(s["requests"],6)
    def test_cap(self):
        rows,c=p.parse(rss("www.lemonde.fr",["Wed, 30 Dec 2026 07:00:00 GMT"]*31),p.ROUTES[1],NOW)
        self.assertEqual(len(rows),30);self.assertEqual(c["cap_excluded"],1)
    def test_manifest(self):
        s,rows=p.observe(lambda _:b'bad',lambda:NOW,"1","head")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result";p.write(out,s,rows);self.assertEqual(p.verify(out),s)
            (out/"private-leads.json").write_text("[]")
            with self.assertRaises(b.Hold):p.verify(out)
