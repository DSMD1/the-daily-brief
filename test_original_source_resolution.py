"""V59.6.5 fixed F1 regional-news original source/identity probe, no Writer call."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import unittest
import urllib.error
import urllib.parse
from html.parser import HTMLParser

import test_newsroom_source_preparation as prep
import test_source_readiness_pilot as readiness
import test_editorial_identity_context as identity
import test_writer_fresh_direct_writing as fresh
from test_gdelt_discovery_pilot import FeedError, UTC, check_dispatch
from test_source_portfolio_pilot import write_outputs

VERSION="59.6.5"
URL="https://www.capitalnews.com.br/politica-e-poder/executivo/ministerio-da-saude-envia-equipes-para-atender-vitimas-de-chuvas-em-mato-grosso-do-sul/452239"
ALIAS="https://www.capitalnews.com.br/cotidiano/geral/ministerio-da-saude-envia-equipes-para-atender-vitimas-de-chuvas-em-ms/452239"
ROBOTS="https://www.capitalnews.com.br/robots.txt"
TITLE="Ministério da Saúde envia equipes para atender vítimas de chuvas em Mato Grosso do Sul"
DATE="2026-12-25"
PINS={"prospective-selection.json":"b5a26efc05ae5528b2cf19db5692b96047d2df4573d485e4f2472d8fe2b0963c",
      "candidate-review.json":"70daf5be6c7feeaa1272674da412e2d3ef8b1075485d8b94811fd6f300a58a97"}
SHA=lambda b:hashlib.sha256(b).hexdigest()

def require(ok,reason):
    if not ok:raise FeedError(reason)

def freeze(folder):
    data={}
    for f,h in PINS.items():
        b=(folder/f).read_bytes();require(SHA(b)==h,"frozen_parent_drift");data[f]=json.loads(b)
    s,r=(data[f] for f in PINS)
    require(s["snapshot_run"]==r["run_id"]=="51903388409" and [x["id"] for x in s["cases"]]==["F1","F2","F3"] and
            s["cases"][0]["link"]==r["findings"][0]["source_links"][0]==URL and
            r["findings"][0]["source_links"][1]==ALIAS and r["findings"][0]["report_date"]==DATE and
            not s["publication_authorized"] and not r["publication_authorized"],"frozen_case_drift")

def exact_page(value):
    if not isinstance(value,str):return None
    v=urllib.parse.urljoin(URL,value)
    return v if v in (URL,ALIAS) else None

def norm(text):
    return readiness.norm(text)

def title_ok(value):
    if not isinstance(value,str):return False
    return norm(value.split(" | ",1)[0])==norm(TITLE)

def published_day(value):
    if not isinstance(value,str):return False
    try:
        return dt.datetime.fromisoformat(value.replace("Z","+00:00")).date().isoformat()==DATE
    except ValueError:
        return False

class VisibleIdentity(HTMLParser):
    """Only explicit article-scoped visible semantic fields; never infer from arbitrary class text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.roots=0;self.active=[];self.rows=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);outer=self.stack[-1] if self.stack else ("",False,False)
        hidden=outer[1] or tag in ("script","style","noscript","nav","footer","aside","figure","form") or "hidden" in a or a.get("aria-hidden")=="true" or bool(prep.HIDDEN_MARKERS.search((a.get("class") or "").replace("byline","")))
        inside=outer[2] or tag=="article"
        if tag=="article" and not hidden:self.roots+=1
        if tag not in readiness.VOID:
            self.stack.append((tag,hidden,inside))
            if inside and not hidden:
                props=(a.get("itemprop") or "").split()
                rel=(a.get("rel") or "").lower().split()
                if "author" in props or "author" in rel:self.active.append((len(self.stack),"author_byline",[]))
                elif "articleSection" in props:self.active.append((len(self.stack),"visible_genre",[]))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                done=[x for x in self.active if x[0]>=i+1]
                self.active=[x for x in self.active if x[0]<i+1]
                for _,k,parts in done:
                    v=" ".join("".join(parts).split())
                    if identity.safe_text(v):
                        self.rows.append({"kind":k,"locator":"same_page_visible_byline" if k=="author_byline" else "same_page_visible_genre","text":v})
                del self.stack[i:];break
    def handle_data(self,d):
        if self.stack and not self.stack[-1][1]:
            for _,_,parts in self.active:parts.append(d)

def assess(raw,headers):
    require(len(raw)<=readiness.MAX_BYTES,"response_limit")
    require(not any(prep.DIRECTIVE.search(v) for k,v in headers.items() if k.lower()=="x-robots-tag"),"header_directive")
    p=prep.ArticleHTML();v=VisibleIdentity()
    text=raw.decode("utf-8-sig");p.feed(text);p.close();v.feed(text);v.close()
    require(not p.directive,"meta_directive")
    canon=p.canonical;ids=canon+p.meta["og:url"]
    require(bool(canon) and len(set(canon))==1 and all(exact_page(x) for x in ids),"canonical_identity_unconfirmed")
    canonical=exact_page(canon[0])
    require(canonical in (URL,ALIAS),"canonical_identity_unconfirmed")
    matched=[]
    for a in prep.articles(p.ld):
        page=a.get("url") or a.get("mainEntityOfPage") or a.get("@id")
        if isinstance(page,dict):page=page.get("@id") or page.get("url")
        if exact_page(page):matched.append(a)
    titles=[" ".join("".join(p.h1).split())]+p.meta["og:title"]+p.meta["headline"]+[x.get("headline") for x in matched]
    titles=[x for x in titles if x]
    require(bool(titles) and all(title_ok(x) for x in titles),"headline_identity_unconfirmed")
    dates=p.meta["article:published_time"]+p.meta["datepublished"]+[x.get("datePublished") for x in matched]
    dates=[x for x in dates if x]
    require(bool(dates) and all(published_day(x) for x in dates),"publication_day_unconfirmed")
    zones=[z for z,rows in p.pars.items() if rows]
    require(bool(zones),"scoped_body_missing")
    priority=max(p.zones[z] for z in zones);zones=[z for z in zones if p.zones[z]==priority]
    require(len(zones)==1,"ambiguous_body")
    rows=p.pars[zones[0]];n=sum(map(len,rows))
    require(2<=len(rows)<=60 and 200<=n<=12000,"body_size_unconfirmed")
    # Exact metadata only, no article description/subject/publisher-as-issuer.
    obs=v.rows if v.roots==1 else []
    for a in matched:
        authors=a.get("author",[])
        if not isinstance(authors,list):authors=[authors]
        for author in authors:
            name=author.get("name") if isinstance(author,dict) else author
            if identity.safe_text(name):
                obs.append({"kind":"author_byline","locator":"matched_article_author","text":name})
        types=a.get("@type",[])
        if isinstance(types,str):types=[types]
        if isinstance(types,list):
            for ty in types:
                if isinstance(ty,str) and ty in prep.ARTICLE_TYPES:
                    obs.append({"kind":"schema_genre","locator":"matched_article_type","text":ty})
    unique=[]
    for o in obs:
        if o not in unique:unique.append(o)
    sid="F1-S1"
    view=fresh.make_view({"event":"F1","title":TITLE,
        "sources":[{"source_id":sid,"publisher":"Capital News","title":TITLE,"published_at":DATE,"url":canonical}],
        "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":t} for i,t in enumerate(rows,1)]})
    # Pure local candidate projection, no transfer or claim of independent origin.
    out,contract=identity.prepare(view,[{"source_id":sid,"page_url":canonical,"published_at":DATE,
        "channel":"gdelt_event_resolution","observations":unique}])
    rec=contract["source_records"][0]
    return {"status":"prepared_pending_editorial_review","canonical_url":canonical,
            "canonical_alias_declared":canonical==ALIAS,"article_id":"452239","publication_day_matched":True,
            "headline_matched":True,"body_scope":"explicit_body" if priority==2 else "article_element",
            "body_paragraphs":len(rows),"body_characters":n,"body_sha256":SHA("\n".join(rows).encode()),
            "author_status":rec["author_status"],"issuer_status":rec["issuer_status"],
            "genre_status":rec["genre_status"],"identity_observations":unique,"identity_units":contract["identity_units"],
            "observation_sha256":rec["observations_sha256"],"baseline_payload_sha256":contract["baseline_payload_sha256"],
            "candidate_payload_sha256":contract["candidate_payload_sha256"],"candidate_payload_bytes":contract["candidate_payload_bytes"],
            "original_source_ready":False,"writer_authorized":False}

def observe(get,now,rid,head):
    start=now()
    result={"status":"held_robots_unconfirmed"};attempts=1;source_attempts=0;robots="unconfirmed"
    try:
        raw,_=get(ROBOTS)
        allowed=prep.robot_rules(raw,URL)
        robots="allowed" if allowed else "disallowed"
    except (FeedError,UnicodeError,urllib.error.URLError,TimeoutError,OSError):allowed=False
    if robots=="disallowed":result={"status":"held_robots_disallowed"}
    if allowed:
        attempts+=1;source_attempts=1
        try:
            raw,h=get(URL);result=assess(raw,h)
        except urllib.error.HTTPError as e:result={"status":"http_error","http_status":e.code}
        except FeedError as e:result={"status":"held_source","reason":str(e)}
        except (urllib.error.URLError,TimeoutError,OSError):result={"status":"network_failure"}
        except (ValueError,KeyError,TypeError,UnicodeError,RecursionError):result={"status":"held_source","reason":"parse_or_identity_unconfirmed"}
    # Private stores observed identity metadata and hashes, never source prose or prompt.
    private={"version":VERSION,"run_id":rid,"head_sha":head,"source_id":"F1","target":URL,
             "started_at_utc":start.isoformat(),"finished_at_utc":now().isoformat(),
             "requests_attempted":attempts,"source_requests_attempted":source_attempts,
             "robots_status":robots,"model_calls":0,"source_ready_packets":0,"publication_authorized":False,
             "raw_body_archived":False,"fresh_event_verified":False,"result":result}
    redacted={k:v for k,v in result.items() if k not in ("canonical_url","identity_observations")}
    return private,{**{k:v for k,v in private.items() if k not in ("target","result")},"result":redacted}

class Tests(unittest.TestCase):
    def doc(self,canonical=URL,date=DATE,title=TITLE,body=None,author="Fixture Author",extra=""):
        a={"@type":"NewsArticle","url":canonical,"datePublished":date,"headline":title,"author":{"name":author},"articleBody":"NOT_BODY"}
        if body is None:body="<article><span itemprop='author'>Fixture Author</span><span itemprop='articleSection'>Feature</span><div class='article-body'><p>"+"a"*110+"</p><p>"+"b"*120+"</p></div></article>"
        return ("<html><head><link rel='canonical' href='"+canonical+"'><script type='application/ld+json'>"+json.dumps(a)+"</script>"+extra+"</head><body><h1>"+title+"</h1>"+body+"</body></html>").encode()
    def test_exact_identity(self):
        r=assess(self.doc(),{});self.assertEqual(r["status"],"prepared_pending_editorial_review")
        self.assertEqual(r["author_status"],"explicit_description");self.assertEqual(r["issuer_status"],"unknown")
        self.assertEqual(r["genre_status"],"feature_label");self.assertFalse(r["writer_authorized"])
        self.assertEqual(r["identity_units"],2)
        self.assertNotIn("NOT_BODY",str(r))
    def test_known_alias_only_if_declared(self):
        r=assess(self.doc(canonical=ALIAS),{});self.assertTrue(r["canonical_alias_declared"])
        for url in (URL+"?x=1","https://example.invalid/452239",URL.replace("452239","452240")):
            with self.subTest(url=url),self.assertRaises(FeedError):assess(self.doc(canonical=url),{})
    def test_title_date_conflict(self):
        for b in (self.doc(title="Other"),self.doc(date="2026-12-24"),self.doc(extra="<meta property='article:published_time' content='2026-12-26'>")):
            with self.assertRaises(FeedError):assess(b,{})
    def test_no_body_or_ambiguous(self):
        for b in ("<main><p>"+"x"*500+"</p></main>","<article><p>"+"x"*100+"</p></article><article><p>"+"y"*100+"</p></article>"):
            with self.assertRaises(FeedError):assess(self.doc(body=b),{})
    def test_header_directive(self):
        with self.assertRaises(FeedError):assess(self.doc(),{"X-Robots-Tag":"noai"})
    def test_no_visible_genre_schema_only(self):
        b="<article><p>"+"a"*120+"</p><p>"+"b"*120+"</p></article>"
        r=assess(self.doc(body=b),{});self.assertEqual(r["genre_status"],"schema_news_type_only")
    def test_conflicting_visible_author_preserved(self):
        r=assess(self.doc(author="Different Author"),{});self.assertEqual(r["author_status"],"multiple_unresolved")
    def run_case(self,get):
        return observe(get,lambda:dt.datetime(2026,12,26,tzinfo=UTC),"1","a"*40)
    def test_robots_hold(self):
        seen=[]
        def get(u):seen.append(u);return b"User-agent: *\nDisallow: /\n",{}
        p,s=self.run_case(get);self.assertEqual(seen,[ROBOTS]);self.assertEqual(p["source_requests_attempted"],0)
    def test_one_get_no_alias_follow(self):
        seen=[]
        def get(u):
            seen.append(u)
            return (b"User-agent: *\nDisallow:\n",{}) if u==ROBOTS else (self.doc(canonical=ALIAS),{})
        p,s=self.run_case(get);self.assertEqual(seen,[ROBOTS,URL]);self.assertEqual(p["model_calls"],0)
        self.assertNotIn("identity_observations",s["result"]);self.assertNotIn("Fixture Author",str(s))
    def test_redirect_not_followed(self):
        seen=[]
        def get(u):
            seen.append(u)
            if u==ROBOTS:return b"User-agent: *\nDisallow:\n",{}
            raise urllib.error.HTTPError(u,301,"redirect",{},None)
        p,_=self.run_case(get);self.assertEqual(seen,[ROBOTS,URL]);self.assertEqual(p["result"]["http_status"],301)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--input",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if not all((a.input,a.output,a.reservation)):p.error("input/output/reservation required")
    rid,head=check_dispatch(os.environ,a.reservation.read_text())
    freeze(a.input);require(not a.output.exists(),"output_exists")
    os.umask(0o077);private,summary=observe(readiness.fetch,lambda:dt.datetime.now(UTC),rid,head)
    write_outputs(a.output,private,summary,version=VERSION)
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":main()
