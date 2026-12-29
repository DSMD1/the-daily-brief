"""V59.7.6c actual source-only verification of two prospectively frozen cases.
No model credentials, provider calls, raw source persistence or live reservation.
"""
import argparse
import os
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch
import test_editorial_depth_h7_source as h7
import test_editorial_depth_h9_source as h9
import test_editorial_incremental_live as prev
import test_newsroom_source_preparation as prep

VERSION="59.7.6c"
CASES=(("H7",h7.URL,"https://www.cheshireeast.gov.uk/robots.txt"),("H9",h9.URL,"https://www.gov.uk/robots.txt"))
need,sha,canonical=prev.need,prev.sha,prev.canonical
fetch_source=prev.prior.source.fetch
VOID=prev.VOID

class Node:
    def __init__(self,tag,attrs=None,hidden=False):
        self.tag=tag;self.attrs=attrs or {};self.children=[];self.hidden=hidden
    def has(self,cls):return cls in (self.attrs.get("class") or "").split()
    def walk(self):
        for c in self.children:
            if isinstance(c,Node):
                yield c
                yield from c.walk()
    def visible(self):
        if self.hidden:return ""
        return "".join(c if isinstance(c,str) else (" " if c.tag=="br" else c.visible()) for c in self.children)
    def text(self):return " ".join(self.visible().split())

class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.root=Node("document");self.stack=[self.root];self.denied=False;self.canon=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);hidden=self.stack[-1].hidden or "hidden" in a or a.get("aria-hidden")=="true" or tag in ("script","style","noscript","template") or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or "",re.I))
        n=Node(tag,a,hidden);self.stack[-1].children.append(n)
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot","bingbot"):
            self.denied |= bool(prev.DENY.search(a.get("content") or ""))
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split():self.canon.append(a.get("href"))
        if tag not in VOID:self.stack.append(n)
        need(len(self.stack)<200,"HTML nesting bound")
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag==tag:
                del self.stack[i:];break
    def handle_data(self,data):self.stack[-1].children.append(data)

def header_guard(headers,kind):
    need(kind in prev.content_type(headers) and not prev.DENY.search(prev.directives(headers)),"Response scope")
def parse(raw,headers):
    header_guard(headers,"text/html")
    t=Tree();t.feed(raw.decode("utf-8-sig"));t.close();need(not t.denied,"Page directives")
    return t
def unique(nodes):
    need(len(nodes)==1,"Missing or ambiguous scoped identity");return nodes[0]
def bind7(raw,headers):
    t=parse(raw,headers)
    need(not t.canon or t.canon==[h7.URL],"Canonical drift")
    root=unique([n for n in t.root.walk() if n.tag=="div" and n.has("cec-main-col-width") and not n.hidden])
    direct=[c for c in root.children if isinstance(c,Node) and not c.hidden]
    title=unique([n for n in direct if n.tag=="h1"]).text()
    need(len(direct)>=2 and direct[0].tag=="h1" and direct[1].tag=="p","Status layout drift")
    # Verify no additional substantive paragraph before Photos, and no new body hidden in the selected region.
    need(len(direct)>=3 and direct[2].tag=="h2" and direct[2].text()=="Photos of completed works","Status scope drift")
    review=unique([n for n in root.walk() if n.tag=="p" and n.has("pt-5") and n.text().startswith("Page last reviewed:")]).text()
    return h7.prepare(direct[1].text(),title,review)
def bind9(raw,headers):
    t=parse(raw,headers);need(t.canon==[h9.URL],"Canonical drift")
    nodes=list(t.root.walk())
    title=unique([n for n in nodes if n.tag=="h1" and n.text()==h9.TITLE]).text()
    outer=unique([n for n in nodes if n.has("gem-c-govspeak") and not n.hidden])
    root=unique([n for n in outer.walk() if n.has("govspeak") and not n.hidden])
    rows=[n.text() for n in root.walk() if n.tag in ("p","li") and not n.hidden]
    dd=[n.text() for n in nodes if n.tag=="dd" and n.has("gem-c-metadata__definition") and not n.hidden]
    need(dd.count(h9.ISSUER)==1 and dd.count("18 November 2026")==1,"Issuer/date drift")
    need(unique([n for n in nodes if n.tag=="span" and n.has("gem-c-heading__context") and not n.hidden]).text()=="Press release","Visible genre drift")
    return h9.prepare(rows,title,h9.DATE,h9.ISSUER,"Press release")
def allowed(raw,headers,url):
    header_guard(headers,"text/plain")
    need(bool(raw.strip()) and prep.robot_rules(raw,url,agent=prev.prior.source.AGENT),"Robots disallowed/unconfirmed")
def pin_code(root):
    prev.pin_code(root)
    for p,h in {"test_editorial_incremental_live.py":"013e785e29230230635cd676ff52ea9cfd60b6b0","test_newsroom_source_preparation.py":"d168a54cc033338524e67ad805c762322a1ea1b4","test_source_readiness_pilot.py":"0e9a9efd01da1e4fdbbb992e472fa52c5b01bb1e","test_editorial_depth_h7_source.py":"eee34a803ff1f139b4a9a4f4397c2a8a12bc6e93","test_editorial_depth_h9_source.py":"6b2a7b8b4702fc4365f99e2e200a52322cf539f6"}.items():
        need(prev.transport.blob((root/p).read_bytes())==h,"Reviewed dependency drift")
def observe(get,env):
    rid=env.get("GITHUB_RUN_ID","");head=env.get("GITHUB_SHA","")
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT")=="1" and re.fullmatch(r"[0-9]+",rid) and re.fullmatch(r"[a-f0-9]{40}",head),"Dispatch guard")
    reports=[]
    for (event,url,robots),binder,view,payload in zip(CASES,(bind7,bind9),(h7.VIEW_PIN,h9.VIEW_PIN),(h7.PAYLOAD_PIN,h9.PAYLOAD_PIN)):
        r={"event":event,"status":"held_source","robots_requests":0,"article_requests":0,"writer_authorized":False}
        try:
            r["robots_requests"]+=1;allowed(*get(robots),url)
            r["article_requests"]+=1;b=binder(*get(url))
            need(b.event==event and b.payload_sha256==payload,"Payload drift")
            r.update(status="source_bound",view_sha256=view,payload_sha256=payload,payload_bytes=len(b.payload))
        except HTTPError as e:r.update(status="http_error",http_status=e.code)
        except (ValueError,TypeError,KeyError,UnicodeError,OSError,URLError,RecursionError,prev.prior.source.FeedError):pass
        reports.append(r)
    return {"version":VERSION,"run_id":rid,"head_sha":head,"cases":reports,"model_requests":0,"writer_authorized":False,"publication_authorized":False,"raw_source_archived":False,
            "status":"both_source_bound" if all(r["status"]=="source_bound" for r in reports) else "held_source"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    need(a.output is not None,"Output required");pin_code(Path(__file__).resolve().parent)
    result=observe(fetch_source,os.environ);a.output.mkdir(mode=0o700,exist_ok=False);prev.adapter.atomic(a.output/"source-summary.json",result)
    print(result["status"])
    if result["status"]!="both_source_bound":raise SystemExit(1)

class Tests(unittest.TestCase):
    def env(self):return {"GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/dev/v58-writer","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"1","GITHUB_SHA":"a"*40}
    def test_robots_disallow(self):
        seen=[]
        def get(url):seen.append(url);return b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"}
        r=observe(get,self.env());self.assertEqual(seen,[c[2] for c in CASES]);self.assertEqual(r["model_requests"],0);self.assertTrue(all(c["article_requests"]==0 for c in r["cases"]))
    def test_exact_two(self):
        from types import SimpleNamespace
        seen=[]
        def get(url):
            seen.append(url)
            return b"User-agent: *\nDisallow:",{"Content-Type":"text/plain"}
        with patch(__name__+".bind7",return_value=SimpleNamespace(event="H7",payload_sha256=h7.PAYLOAD_PIN,payload=b"x"*4201)),patch(__name__+".bind9",return_value=SimpleNamespace(event="H9",payload_sha256=h9.PAYLOAD_PIN,payload=b"x"*10974)):
            r=observe(get,self.env())
        self.assertEqual(seen,[CASES[0][2],CASES[0][1],CASES[1][2],CASES[1][1]])
        self.assertEqual(r["status"],"both_source_bound");self.assertFalse(r["writer_authorized"])
    def test_h7_markup(self):
        html='<div class="cec-main-col-width"><h1>'+h7.TITLE+'</h1><p>status</p><h2>Photos of completed works</h2><p class="pt-5">'+h7.REVIEW+'</p></div>'
        with patch.object(h7,"prepare",return_value="ok") as m:
            self.assertEqual(bind7(html.encode(),{"Content-Type":"text/html"}),"ok");m.assert_called_once_with("status",h7.TITLE,h7.REVIEW)
        with self.assertRaises(ValueError):bind7(html.replace("Photos of completed works","Changed").encode(),{"Content-Type":"text/html"})
    def test_h9_markup(self):
        html=f'<link rel="canonical" href="{h9.URL}"><span class="gem-c-heading__context">Press release</span><h1>{h9.TITLE}</h1><dd class="gem-c-metadata__definition">{h9.ISSUER}</dd><dd class="gem-c-metadata__definition">18 November 2026</dd><div class="gem-c-govspeak"><div class="govspeak"><p>first</p><ul><li>second</li></ul></div></div>'
        with patch.object(h9,"prepare",return_value="ok") as m:
            self.assertEqual(bind9(html.encode(),{"Content-Type":"text/html"}),"ok");m.assert_called_once_with(["first","second"],h9.TITLE,h9.DATE,h9.ISSUER,"Press release")
    def test_denied(self):
        with self.assertRaises(ValueError):parse(b'<meta name="robots" content="noai">',{"Content-Type":"text/html"})
        with self.assertRaises(ValueError):header_guard({"Content-Type":"text/html","X-Robots-Tag":"noarchive"},"text/html")
    def test_guard(self):
        e=self.env();e["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaises(ValueError):observe(lambda _:None,e)

if __name__=="__main__":main()
