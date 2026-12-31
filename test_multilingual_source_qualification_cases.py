import copy,html,json,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_source_qualification as m
def fixture(c,lang="ko-KR"):
    title=html.escape(c["title"],quote=True);url=html.escape(c["url"],quote=True);brand=html.escape(c["publisher_names"][0],quote=True)
    par="이것은 가상의 음악 기사입니다. 음악가와 편집자는 새로운 작품의 제작 과정과 음악적 방향을 설명합니다. 이 문장은 실제 기사나 음악 작품이 아닌 테스트 자료입니다."
    return (f'<html lang="{lang}"><head><link rel="canonical" href="{url}"><meta property="og:url" content="{url}"><meta property="og:title" content="{title}"><meta property="og:site_name" content="{brand}"><meta property="article:published_time" content="{c["date"]}"></head><body><article><header><h1>{title}</h1></header><div class="article-body">'+''.join(f'<p>{par} {i}</p>' for i in range(4))+'</div><aside><p>exclude me</p></aside></article></body></html>').encode()
class Cases(unittest.TestCase):
    def setUp(self):
        self.cs=[dict(id=i,url="https://"+h+"/posts"+("?id=34325" if i=="K01" else "/item"),title="음악 인터뷰",publisher_names=["Music Test"],date="2026-12-07",heading_tags=["h1","h6"] if i=="K01" else ["h1"]) for i,h in zip(m.IDS,m.HOSTS)]
        self.plan={"cases":self.cs};self.calls=[]
    def test_valid(self):
        for c in self.cs:
            x=m.inspect(c,fixture(c));self.assertEqual(x["status"],"qualification_candidate");self.assertEqual(x["paragraphs"],4);self.assertEqual(len(x["paragraph_fingerprints"]),4)
    def test_h6(self):
        c=self.cs[0];self.assertEqual(m.inspect(c,fixture(c).replace(b"h1",b"h6"))["status"],"qualification_candidate")
        c=self.cs[1];self.assertEqual(m.inspect(c,fixture(c).replace(b"h1",b"h6"))["status"],"held")
    def test_robots_query_and_percent(self):
        raw=b"User-agent: *\nDisallow: /posts?id=34325$\n"
        self.assertFalse(m.robots(raw,self.cs[0]["url"]))
        self.assertTrue(m.robots(raw,self.cs[0]["url"].replace("34325","34326")))
        with self.assertRaises(m.net.Hold):m.robots(b"User-agent: *\nDisallow: /%ED\n",self.cs[1]["url"])
    def test_access_and_directive(self):
        c=self.cs[1];raw=fixture(c)
        for v in (raw.replace(b'<head>',b'<head><meta name="robots" content="noai">'),raw.replace(b'article-body',b'article-body paywall'),raw.replace(b'<head>',b'<head><script type="application/ld+json">{"hasPart":{"isAccessibleForFree":false}}</script>')):
            r=m.inspect(c,v);self.assertEqual(r["access"],"held");self.assertNotIn("body_sha256",r)
    def test_metadata_conflicts(self):
        c=self.cs[0];raw=fixture(c)
        for v in (raw.replace(b"Music Test",b"Other"),raw.replace(b"2026-12-07",b"2026-12-08"),raw.replace(b"ko-KR",b"en"),raw.replace(b"rel=\"canonical\"",b"rel=\"alternate\""),raw.replace(b"<h1>",b"<h2>").replace(b"</h1>",b"</h2>")):
            self.assertEqual(m.inspect(c,v)["status"],"held")
    def test_date_kst(self):
        self.assertEqual(m.date_label("2026-12-06T15:00:00Z"),"2026-12-07")
        self.assertIsNone(m.date_label("2026-12-07T08:00:00"))
    def test_ambiguous_body(self):
        c=self.cs[0];raw=fixture(c);body=raw.split(b'<div class="article-body">')[1].split(b"</div>")[0]
        x=m.inspect(c,raw.replace(b"</article>",b'<div class="article-body">'+body+b'</div></article>'))
        self.assertEqual(x["body"],"ambiguous");self.assertEqual(x["status"],"held")
    def test_mixed_transport(self):
        def get(url):
            self.calls.append(url)
            if url.endswith("/robots.txt"):
                if "izm." in url:raise HTTPError(url,403,"",None,None)
                if "glowup" in url:return b"User-agent: *\nDisallow: /\n"
                return b"User-agent: *\nAllow: /\n"
            return fixture(self.cs[2])
        r=m.observe(self.plan,get,"fake","fake");self.assertEqual(len(self.calls),4);self.assertEqual(r["page_requests"],1);self.assertEqual(r["model_calls"],0);self.assertEqual(r["cases"][2]["status"],"qualification_candidate")
        self.assertNotIn("body_sha256",json.dumps(m.summary(r)))
        bad=copy.deepcopy(r);bad["publication_authorized"]=True
        with self.assertRaises(m.net.Hold):m.validate(bad,self.plan)
    def test_manifest(self):
        r=m.observe(self.plan,lambda u:b"User-agent: *\nAllow: /\n" if u.endswith("/robots.txt") else fixture(next(c for c in self.cs if c["url"]==u)),"fake","fake")
        files={"review.json":m.encoded(r),"summary.json":m.encoded(m.summary(r))};manifest=dict(version=m.VERSION,run_id="fake",head_sha="fake",files={n:dict(bytes=len(b),sha256=m.digest(b)) for n,b in files.items()})
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)
            for n,b in files.items():(f/n).write_bytes(b)
            (f/"manifest.json").write_bytes(m.encoded(manifest));self.assertEqual(m.verify(f,self.plan),r)
            (f/"summary.json").write_text("{}")
            with self.assertRaises(m.net.Hold):m.verify(f,self.plan)
if __name__=="__main__":unittest.main()
