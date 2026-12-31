import copy,html,json,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_source_refinement as q

PAR="이 문장은 가상의 음악 기사 테스트 자료입니다. 각 음악가와 편집자는 작품 제작 과정과 방향을 설명합니다. 실제 작품이나 기사 내용이 아닌 합성 예제입니다."
def fixture(c,lang="ko",schema_title=None,schema_lang=None,body=None,extra="",og=None,heading=None):
    title=c["title"];url=c["url"];brand=c["publisher_names"][0]
    schema={"@type":"NewsArticle","url":url,"headline":schema_title if schema_title is not None else title}
    if schema_lang is not None:schema["inLanguage"]=schema_lang
    body=body or '<section class="article-body">'+''.join(f"<p>{PAR} {i}</p>" for i in range(4))+"</section>"
    return (f'<html lang="{lang}"><head><link rel="canonical" href="{html.escape(url,quote=True)}"><meta property="og:url" content="{html.escape(url,quote=True)}"><meta property="og:title" content="{html.escape(og or title,quote=True)}"><meta property="og:site_name" content="{brand}"><meta property="article:published_time" content="{c["date"]}"><script type="application/ld+json">{json.dumps(schema,ensure_ascii=False)}</script>{extra}</head><body><article><header><h1>{html.escape(heading or title)}</h1></header>{body}</article></body></html>').encode()
def rank_body(ranks=None,omit=None,extra=""):
    ranks=ranks if ranks is not None else range(20,0,-1)
    return '<section class="zn-post__content gh-content"><p>'+PAR+'</p>'+''.join(f"<h1>{i:02d} 가상 앨범 {i}</h1>"+(f"<p>{PAR} {i}</p>" if i!=omit else "") for i in ranks)+extra+"</section>"
class Cases(unittest.TestCase):
    def setUp(self):
        self.cs=[dict(id=i,url="https://"+h+"/posts"+("?id=34325" if i=="K01" else "/item"),title=t,publisher_names=["Example"],date="2026-12-07",heading_tags=["h1","h6"] if i=="K01" else ["h1"]) for i,h,t in zip(q.IDS,q.old.HOSTS,("음악 인터뷰","한국 R&B 음악 인터뷰","한국 최고의 음악 앨범 목록"))]
        self.plan={"cases":self.cs};self.k1,self.k2,self.k3=self.cs
        self.pages={self.k1["url"]:fixture(self.k1),self.k2["url"]:fixture(self.k2,schema_title=self.k2["title"].replace("R&B","R&amp;B")),self.k3["url"]:fixture(self.k3,lang="kr",body=rank_body())}
        self.parent={"cases":[{"id":"K01"},{"id":"K02","inspection":q.old.inspect(self.k2,self.pages[self.k2["url"]])},{"id":"K03","inspection":q.old.inspect(self.k3,self.pages[self.k3["url"]])}]}
        self.calls=[]
    def test_headline(self):
        r=q.inspect(self.k2,self.pages[self.k2["url"]],self.parent["cases"][1]);self.assertEqual(r["status"],"qualification_candidate");self.assertEqual(r["headline_resolution"],"schema_amp_entity_candidate");self.assertEqual(r["prior_rule_inspection"]["headline"],"conflict");self.assertEqual(r["parent_paragraph_binding"],"same")
    def test_headline_negative(self):
        for r in (fixture(self.k2,schema_title="다른 R&amp;B 인터뷰"),fixture(self.k2,schema_title=self.k2["title"].replace("R&B","R&amp;amp;B")),fixture(self.k2,schema_title=self.k2["title"].replace("R&B","R&amp;B"),og="다른 기사"),fixture(self.k2,schema_title=self.k2["title"].replace("R&B","R&amp;B"),heading="다른 기사"),fixture(self.k2,schema_title=self.k2["title"].replace("R&B","R&amp;B"),extra='<meta name="robots" content="noai">')):
            self.assertEqual(q.inspect(self.k2,r,{})["status"],"held")
    def test_language_structure(self):
        r=q.inspect(self.k3,self.pages[self.k3["url"]],self.parent["cases"][2])
        self.assertEqual(r["status"],"qualification_candidate");self.assertEqual(r["language_resolution"],"template_kr_discrepancy_candidate");self.assertEqual(r["prior_rule_inspection"]["declared_language"],"conflict");self.assertEqual(r["parent_paragraph_binding"],"same")
        s=r["structure"];self.assertEqual(s["rank_count"],20);self.assertEqual(s["intro_paragraphs"],[1]);self.assertEqual(s["groups"][0]["paragraphs"],[2]);self.assertEqual(s["groups"][-1]["paragraphs"],[21]);q.verify_structure(s,r["prior_rule_inspection"],"K03")
    def test_language_negative(self):
        for r in (fixture(self.k3,lang="en",body=rank_body()),fixture(self.k3,lang="kr",schema_lang="en",body=rank_body()),fixture(self.k3,lang="kr",extra='<meta property="og:locale" content="en_US">',body=rank_body()),fixture(self.k3,lang="kr",body=rank_body().replace('<section class=', '<section lang="en" class=')),fixture(self.k3,lang="kr",body=rank_body()).replace(b"<article>",b'<article lang="en">')):
            self.assertEqual(q.inspect(self.k3,r,{})["status"],"held")
    def test_rank_negative(self):
        for body in (rank_body(range(19,0,-1)),rank_body([20,20]+list(range(18,0,-1))),rank_body(omit=10),rank_body(extra="<h2>추가 제목</h2>"),rank_body().replace('zn-post__content ','',1)):
            r=q.inspect(self.k3,fixture(self.k3,lang="ko",body=body),{});self.assertEqual(r["status"],"held");self.assertEqual(r["structure"]["status"],"held")
    def test_rank_tamper(self):
        r=q.inspect(self.k3,self.pages[self.k3["url"]],{});s=copy.deepcopy(r["structure"]);s["groups"][0]["paragraphs"]=[3]
        with self.assertRaises(q.net.Hold):q.verify_structure(s,r["prior_rule_inspection"],"K03")
    def test_changed_prior(self):
        r=q.inspect(self.k2,self.pages[self.k2["url"]].replace(PAR.encode(),(PAR+" 추가 문장").encode(),1),self.parent["cases"][1]);self.assertEqual(r["parent_paragraph_binding"],"changed")
    def get(self,url):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            if "izm" in url:raise HTTPError(url,404,"",{},None)
            return b"User-agent: *\nAllow: /\n"
        return self.pages[url]
    def test_404_scoped(self):
        r=q.observe(self.plan,self.parent,self.get,"run","head");self.assertEqual(len(self.calls),6);self.assertEqual(r["page_requests"],3);self.assertEqual(r["cases"][0]["robots_status"],"unavailable_404");self.assertEqual([x["status"] for x in r["cases"]],["qualification_candidate"]*3);self.assertEqual(r["model_calls"],0);self.assertNotIn("body_sha256",json.dumps(q.summary(r)));self.assertNotIn("heading_sha256",json.dumps(q.summary(r)))
    def test_robots_other_errors(self):
        for code in (401,403,429,503):
            def get(u):
                if u.endswith("/robots.txt"):raise HTTPError(u,code,"",{},None)
                self.fail("unexpected page")
            r=q.observe(self.plan,self.parent,get,"r","h");self.assertEqual(r["page_requests"],0)
        def get(u):
            if u.endswith("/robots.txt"):raise HTTPError(u,404,"",{"X-Robots-Tag":"noai"},None)
            self.fail("unexpected page")
        self.assertEqual(q.observe(self.plan,self.parent,get,"r","h")["page_requests"],0)
    def test_404_different_host_or_url(self):
        def get(u):
            if u.endswith("/robots.txt"):raise HTTPError(u+"/different" if "izm" in u else u,404,"",{},None)
            self.fail("unexpected page")
        self.assertEqual(q.observe(self.plan,self.parent,get,"r","h")["page_requests"],0)
    def test_robots_disallow(self):
        r=q.observe(self.plan,self.parent,lambda u:b"User-agent: *\nDisallow: /\n","r","h");self.assertEqual(r["page_requests"],0)
    def test_manifest(self):
        r=q.observe(self.plan,self.parent,self.get,"r","h")
        files={"review.json":q.encoded(r),"summary.json":q.encoded(q.summary(r))}
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)
            for n,b in files.items():(f/n).write_bytes(b)
            (f/"manifest.json").write_bytes(q.encoded(dict(version=q.VERSION,run_id="r",head_sha="h",files={n:dict(bytes=len(b),sha256=q.digest(b)) for n,b in files.items()})))
            self.assertEqual(q.verify(f,self.plan,self.parent),r);(f/"summary.json").write_text("{}")
            with self.assertRaises(q.net.Hold):q.verify(f,self.plan,self.parent)
if __name__=="__main__":unittest.main()
