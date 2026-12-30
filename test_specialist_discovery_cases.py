import datetime as dt
import tempfile
from pathlib import Path
import unittest
from urllib.error import HTTPError
import test_specialist_discovery as p

NOW=dt.datetime(2026,12,30,8,tzinfo=p.UTC)
def route(i):return p.ROUTES[i]
def robots(r,rule="Disallow:"):
    return ("User-agent: *\n"+rule+"\nSitemap: "+r[1]+"\n").encode()
def listing(r, count=1, date="2026-12-30T07:00:00Z"):
    return ("<main>"+''.join(f'<article><h2><a href="/story-{i}">Fixture title</a></h2><time itemprop="datePublished" datetime="{date}"></time></article>' for i in range(count))+"</main>").encode()
def xml(dates):
    return ('<urlset xmlns="'+p.SM[1:-1]+'" xmlns:news="'+p.NEWS[1:-1]+'">'+''.join(f'<url><loc>https://pitchfork.com/story-{i}</loc><lastmod>2026-12-30T08:00:00Z</lastmod><news:news><news:title>Fixture</news:title><news:publication_date>{d}</news:publication_date></news:news></url>' for i,d in enumerate(dates))+'</urlset>').encode()

class Tests(unittest.TestCase):
    def test_exact_routes(self):self.assertEqual(len({r[1] for r in p.ROUTES}),7)
    def test_robots_sitemap_declared(self):self.assertTrue(p.robot_policy(robots(route(0)),route(0)[1],True))
    def test_robots_missing_declaration(self):
        with self.assertRaises(p.Hold):p.robot_policy(b"User-agent: *\nDisallow:",route(0)[1],True)
    def test_robots_disallow(self):self.assertFalse(p.robot_policy(robots(route(0),"Disallow: /feed/"),route(0)[1],True))
    def test_specific_agent_and_wildcard(self):
        raw=b"User-agent: *\nDisallow: /\nUser-agent: TheDailyBrief-SourceReadinessPilot\nDisallow: /category/*\nAllow: /category/music$"
        self.assertTrue(p.robot_policy(raw,route(1)[1],False))
    def test_robots_bad_formats(self):
        for raw in (b"",b"<html>error</html>",b"User-agent: *\nNoAI: true",b"Disallow: /"):
            with self.subTest(raw=raw),self.assertRaises(p.Hold):p.robot_policy(raw,route(1)[1],False)
    def test_two_windows_and_unknown(self):
        rows,c=p.parse(xml(["2026-12-30T07:00:00Z","2026-12-25T07:00:00Z","2026-12-29","","2026-12-01T00:00:00Z","2026-12-31T00:00:00Z"]),route(0),NOW)
        self.assertEqual([r["date_state"] for r in rows],["fresh_36h","context_7d_only","date_only","missing"])
        self.assertEqual(c["date_older"],1);self.assertEqual(c["date_future"],1)
    def test_sitemap_lastmod_not_publication(self):
        rows,_=p.parse(xml([""]),route(0),NOW);self.assertEqual(rows[0]["date_state"],"missing")
    def test_xml_unsafe_or_index(self):
        for raw in (b"<!DOCTYPE x><x/>",b"<sitemapindex/>"):
            with self.assertRaises(p.Hold):p.parse(raw,route(0),NOW)
    def test_all_html_candidates(self):
        for i in (1,2,3,4,6):
            with self.subTest(i=i):
                rows,c=p.parse(listing(route(i)),route(i),NOW)
                self.assertEqual(rows[0]["route_id"],route(i)[0])
                self.assertEqual(rows[0]["date_state"],"fresh_36h")
                self.assertNotIn("title",rows[0]);self.assertFalse(rows[0]["source_ready"])
    def test_html_unlabeled_time(self):
        rows,_=p.parse(b'<main><article><h2><a href="/story">News</a></h2><time datetime="2026-12-30T07:00:00Z"></time></article></main>',route(2),NOW)
        self.assertEqual(rows[0]["date_state"],"missing")
    def test_html_multi_link_unknown(self):
        rows,_=p.parse(b'<article><h2><a href="/a">A</a></h2><h2><a href="/b">B</a></h2><time itemprop="datePublished" datetime="2026-12-30T07:00:00Z"></time></article>',route(1),NOW)
        self.assertEqual({r["date_state"] for r in rows},{"missing"})
    def test_html_navigation_exclusion(self):
        raw=b'<nav><h2><a href="/bad">bad</a></h2></nav><main><aside><h2><a href="/bad2">bad</a></h2></aside><article><h2><a href="/good">good</a></h2></article></main>'
        rows,_=p.parse(raw,route(1),NOW);self.assertEqual([x["link"] for x in rows],["https://stereogum.com/good"])
    def test_html_layout_failure(self):
        with self.assertRaises(p.Hold):p.parse(b"<main>no content</main>",route(1),NOW)
    def test_html_directive(self):
        with self.assertRaises(p.Hold):p.parse(b'<meta name="robots" content="noarchive">'+listing(route(1)),route(1),NOW)
    def test_link_scope(self):
        for u in ("https://evil.test/story","https://stereogum.com/track.mp3","https://stereogum.com/category/music","https://stereogum.com/tag/song","https://stereogum.com/story?x=2","http://stereogum.com/story"):
            self.assertIsNone(p.valid_link(u,route(1)[1]))
    def test_cap(self):
        rows,c=p.parse(listing(route(1),35),route(1),NOW);self.assertEqual((len(rows),c["cap_excluded"]),(30,5))
    def test_conflicting_dates(self):
        raw=b'<article><h2><a href="/a">A</a></h2><time itemprop="datePublished" datetime="2026-12-30T07:00:00Z"></time></article><article><h2><a href="/a">A</a></h2><time itemprop="datePublished" datetime="2026-12-29T07:00:00Z"></time></article>'
        rows,c=p.parse(raw,route(1),NOW);self.assertEqual(len(rows),0);self.assertEqual(c["conflicting_urls"],1)
    def test_request_limit_and_no_articles(self):
        calls=[]
        mapping={}
        for r in p.ROUTES:
            mapping[p.urljoin(r[1],"/robots.txt")]=robots(r)
            mapping[r[1]]=xml(["2026-12-30T07:00:00Z"]) if r==route(0) else listing(r) if r[2]=="html" else b"<bad/>"
        def get(url):calls.append(url);return mapping[url]
        s,rows=p.observe(get,lambda:NOW,"123","abc")
        self.assertEqual(len(calls),14);self.assertEqual(set(calls),set(mapping));self.assertEqual(s["requests"],14)
        self.assertEqual(s["article_requests"],0);self.assertEqual(s["source_ready"],0)
    def test_robots_404_only_html(self):
        calls=[]
        def get(url):
            calls.append(url)
            if url.endswith("/robots.txt"):raise HTTPError(url,404,"not found",{},None)
            return listing(route(1))
        s,_=p.observe(get,lambda:NOW,"1","2")
        self.assertEqual(s["requests"],12);self.assertNotIn(route(0)[1],calls)
    def test_disallow_no_listing(self):
        s,_=p.observe(lambda url:b"User-agent: *\nDisallow: /",lambda:NOW,"1","2")
        self.assertEqual(s["requests"],7)
    def test_robot_network_failure(self):
        def get(url):raise TimeoutError()
        s,_=p.observe(get,lambda:NOW,"1","2");self.assertEqual(s["requests"],7)
    def test_manifest(self):
        s,rows=p.observe(lambda _:b"bad",lambda:NOW,"1","2")
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result";p.write(out,s,rows);self.assertEqual(p.verify(out),s)
            (out/"private-leads.json").write_text("[]")
            with self.assertRaises(p.Hold):p.verify(out)
    def test_size(self):
        with self.assertRaises(p.Hold):p.decode(b"x"*(p.MAX_BYTES+1))
