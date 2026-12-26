"""V59.6.8: prospectively fixed three-source technical readiness, no model."""
import argparse
from collections import Counter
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
from test_original_source_resolution import VisibleIdentity
from test_candidate_intelligence import slug_terms
from test_news_sitemap_discovery import ROUTES
from test_gdelt_discovery_pilot import FeedError, UTC, check_dispatch
from test_source_portfolio_pilot import write_outputs

VERSION="59.6.8"
PINS={"candidate-private.json":"6dcc2fd95261784c740dfd8c6c0edf633ba7fdfe889bc6bfb1c642ac248e1ceb",
      "prospective-selection.json":"0275a90681112e3f9bfd9450837331e448c258ed560e5673f9e7de9d55dc208e"}
CASE_IDS=(("S1","euronews:7"),("S2","kyiv_independent:3"),("S3","times_of_israel:2"))
NAMES={"euronews":"Euronews","kyiv_independent":"Kyiv Independent","times_of_israel":"Times of Israel"}
ROBOTS={r[0]:r[1] for r in ROUTES}
SHA=lambda b:hashlib.sha256(b).hexdigest()
HIDDEN=re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)",re.I)
EXCLUDE=re.compile(r"(^|[-_\s])(paywall|subscription|subscribe|recommendations?|related|advert|cookie|sidebar|promo)([-_\s]|$)",re.I)
ACCESS=re.compile(r"(^|[-_\s])(paywall|subscriber-only|premium-only|locked-content)([-_\s]|$)",re.I)

def require(ok,reason):
    if not ok:raise FeedError(reason)

def freeze(folder):
    data={}
    for f,h in PINS.items():
        raw=(folder/f).read_bytes();require(SHA(raw)==h,"frozen_parent_drift");data[f]=json.loads(raw)
    p,s=(data[f] for f in PINS)
    require(p["version"]==s["version"]=="59.6.7" and p["parent_run"]==s["parent_run"]=="51905865586" and s["candidate_sha256"]==PINS["candidate-private.json"],"frozen_parent_identity")
    require(not s["publication_authorized"] and not s["model_authorized"] and not s["substitution_authorized"],"frozen_scope_drift")
    require(tuple((c["id"],c["candidate_id"]) for c in s["cases"])==CASE_IDS,"frozen_case_drift")
    by={r["id"]:r for r in p["candidate_rows"]};require(len(by)==70,"frozen_census")
    cases=[]
    for c in s["cases"]:
        r=by[c["candidate_id"]]
        require(c["link"]==r["link"] and c["declared_date_utc"]==r["declared_date_utc"] and r["format_hint"]=="article_shaped_or_unknown" and not c["source_ready"] and not r["original_text_ready"],"frozen_row_drift")
        ch=r["channel"];u=urllib.parse.urlsplit(c["link"])
        require(u.scheme=="https" and u.netloc==urllib.parse.urlsplit(ROBOTS[ch]).netloc and not u.query and not u.fragment,"case_host_drift")
        cases.append(dict(id=c["id"],channel=ch,link=c["link"],date=c["declared_date_utc"]))
    return cases

def same_page(value,target):
    if isinstance(value,dict):value=value.get("@id") or value.get("url")
    if not isinstance(value,str) or not value.strip():return False
    try:
        v=urllib.parse.urlsplit(urllib.parse.urljoin(target,value))
        t=urllib.parse.urlsplit(target)
        return v.scheme=="https" and v.netloc==t.netloc and v.path.rstrip("/")==t.path.rstrip("/") and not v.query and not v.fragment
    except ValueError:return False

def date_match(value,declared):
    if not isinstance(value,str):return "invalid",None
    try:
        d=dt.datetime.fromisoformat(declared).astimezone(UTC)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
            return ("day_only",None) if dt.date.fromisoformat(value)==d.date() else ("conflict",None)
        v=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        if v.utcoffset() is None:return "unzoned",None
        v=v.astimezone(UTC);delta=abs((v-d).total_seconds())
        return ("matched",round(delta,3)) if delta<=7200 else ("conflict",None)
    except (ValueError,TypeError,OverflowError):return "invalid",None

def title_hint(title,target):
    a=slug_terms(target)
    b={x for x in re.findall(r"[a-z]{3,}",title.casefold())}
    n=len(a&b)
    return n>=3 and n/max(1,len(a))>=.40

class ScopedHTML(prep.ArticleHTML):
    """Do not broaden existing body selectors; exclude additional hidden/promotional nodes."""
    def __init__(self):
        super().__init__();self.access_marker=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);marker=(a.get("class") or "")+" "+(a.get("id") or "")
        if ACCESS.search(marker):self.access_marker=True
        if HIDDEN.search(a.get("style") or "") or EXCLUDE.search(marker):
            attrs=[*attrs,("hidden","")]
        super().handle_starttag(tag,attrs)

class ScopedVisibleIdentity(VisibleIdentity):
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);marker=(a.get("class") or "")+" "+(a.get("id") or "")
        if HIDDEN.search(a.get("style") or "") or EXCLUDE.search(marker):
            attrs=[*attrs,("hidden","")]
        super().handle_starttag(tag,attrs)

def restricted(a):
    if str(a.get("isAccessibleForFree","")).lower()=="false":return True
    parts=a.get("hasPart",[])
    if not isinstance(parts,list):parts=[parts]
    return any(isinstance(x,dict) and str(x.get("isAccessibleForFree","")).lower()=="false" for x in parts)

class Structure(HTMLParser):
    """Visible paragraph container counts only; never return prose or infer a body."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.stack=[];self.counts=Counter();self.paragraph=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);parent=self.stack[-1] if self.stack else ("",False,())
        marker=(a.get("class") or "")+" "+(a.get("id") or "")
        hidden=parent[1] or tag in ("script","style","noscript","nav","footer","aside","header","figure","button","form") or "hidden" in a or a.get("aria-hidden")=="true" or bool(HIDDEN.search(a.get("style") or "")) or bool(prep.HIDDEN_MARKERS.search(marker)) or bool(EXCLUDE.search(marker))
        classes=tuple(sorted(set(x for x in (a.get("class") or "").split() if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,60}",x))))[:4]
        if tag=="p" and not hidden:self.paragraph=[parent[0],parent[2],0]
        if tag not in readiness.VOID:self.stack.append((tag,hidden,classes))
    def handle_data(self,data):
        if self.paragraph and self.stack and not self.stack[-1][1]:self.paragraph[2]+=len(data.strip())
    def handle_endtag(self,tag):
        if tag=="p" and self.paragraph:
            t,c,n=self.paragraph
            if n>=30 and t in ("article","div","section","main"):self.counts[(t,c)]+=1
            self.paragraph=None
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:del self.stack[i:];break
    def hints(self):
        return [dict(tag=t,classes=list(c),paragraph_count=n) for (t,c),n in self.counts.most_common(5)]

def inspect(spec,raw,headers):
    # A staged report preserves observations made before a later failure.
    r=dict(canonical_status="not_assessed",headline_status="not_assessed",date_status="not_assessed",
           author_status="not_assessed",genre_status="not_assessed",body_status="not_assessed",
           source_scope="transient_technical_probe_only",original_source_ready=False,writer_authorized=False)
    def stop(reason):
        r.update(status="held",reason=reason);return r
    if len(raw)>readiness.MAX_BYTES:return stop("response_limit")
    if any(prep.DIRECTIVE.search(v) for k,v in headers.items() if k.lower()=="x-robots-tag"):return stop("header_directive")
    try:
        text=raw.decode("utf-8-sig");p=ScopedHTML();p.feed(text);p.close()
    except (UnicodeError,ValueError,RecursionError):return stop("html_parse_failure")
    if p.directive:return stop("meta_directive")
    target=spec["link"];ids=p.canonical+p.meta["og:url"]
    r["canonical_status"]="matched" if p.canonical and all(same_page(v,target) for v in ids) else "missing_or_conflicting"
    if r["canonical_status"]!="matched":return stop("canonical_unconfirmed")
    matched=[]
    for a in prep.articles(p.ld):
        vals=[a[k] for k in ("url","mainEntityOfPage") if a.get(k)]
        if vals and all(same_page(v,target) for v in vals):matched.append(a)
        elif not vals and same_page(a.get("@id"),target):matched.append(a)
    titles=[" ".join("".join(p.h1).split())]+p.meta["og:title"]+p.meta["headline"]+[a.get("headline") for a in matched]
    titles=[v for v in titles if isinstance(v,str) and v.strip()]
    r["headline_status"]="slug_consistent_hint" if titles and all(title_hint(t,target) for t in titles) else "missing_or_weak_slug_match"
    dates=p.meta["article:published_time"]+p.meta["datepublished"]+[a.get("datePublished") for a in matched]
    dates=[v for v in dates if v]
    checks=[date_match(v,spec["date"]) for v in dates]
    r["date_status"]=("timestamp_within_2h" if checks and all(x[0] in ("matched","day_only") for x in checks) and any(x[0]=="matched" for x in checks) else "day_only" if checks and all(x[0]=="day_only" for x in checks) else "missing_or_conflicting")
    deltas=[x[1] for x in checks if x[1] is not None]
    if deltas:r["max_timestamp_delta_seconds"]=max(deltas)
    if p.access_marker or any(restricted(a) for a in matched):
        r["body_status"]="access_restricted_signal";return stop("access_restricted_signal")
    obs=[];v=ScopedVisibleIdentity()
    try:v.feed(text);v.close()
    except (ValueError,RecursionError):pass
    if v.roots==1:obs.extend(v.rows)
    for a in matched:
        authors=a.get("author",[])
        for author in authors if isinstance(authors,list) else [authors]:
            name=author.get("name") if isinstance(author,dict) else author
            if identity.safe_text(name):obs.append(dict(kind="author_byline",locator="matched_article_author",text=name))
        types=a.get("@type",[])
        for ty in types if isinstance(types,list) else [types]:
            if isinstance(ty,str) and ty in prep.ARTICLE_TYPES:obs.append(dict(kind="schema_genre",locator="matched_article_type",text=ty))
    unique=[]
    for o in obs:
        if o not in unique:unique.append(o)
    source=dict(source_id=spec["id"],url=target,published_at=spec["date"],publisher=NAMES[spec["channel"]])
    try:
        rec=identity.derive(source,dict(source_id=spec["id"],page_url=target,published_at=spec["date"],channel=spec["channel"],observations=unique))
        r.update(author_status=rec["author_status"],genre_status=rec["genre_status"],identity_observation_count=len(unique),identity_observation_sha256=rec["observations_sha256"])
    except (ValueError,TypeError,KeyError):r.update(author_status="unresolved",genre_status="unresolved")
    if r["headline_status"]!="slug_consistent_hint":return stop("headline_unconfirmed")
    if r["date_status"]=="missing_or_conflicting":return stop("publication_date_unconfirmed")
    zones=[z for z,rows in p.pars.items() if rows]
    if not zones:
        q=Structure()
        try:q.feed(text);q.close();r["structure_hints"]=q.hints()
        except (ValueError,RecursionError):r["structure_hints"]=[]
        r["body_status"]="no_scoped_body";return stop("scoped_body_missing")
    priority=max(p.zones[z] for z in zones);zones=[z for z in zones if p.zones[z]==priority]
    if len(zones)!=1:r["body_status"]="ambiguous";return stop("ambiguous_body")
    rows=p.pars[zones[0]];n=sum(map(len,rows))
    r.update(body_scope="explicit_body" if priority==2 else "article_element",body_paragraphs=len(rows),body_characters=n)
    if not (2<=len(rows)<=60 and 200<=n<=12000):
        r["body_status"]="insufficient_or_excessive";return stop("body_size_unconfirmed")
    r.update(body_status="scoped_prose_observed",body_sha256=SHA("\n".join(rows).encode()),status="technical_candidate_pending_editorial_review")
    return r

def observe(cases,get,now,rid,head):
    start=now();reports=[]
    for spec in cases:
        r=dict(id=spec["id"],channel=spec["channel"],target=spec["link"],robots_requests=1,page_requests=0,robots_status="unconfirmed",original_source_ready=False,writer_authorized=False)
        try:
            raw,h=get(ROBOTS[spec["channel"]])
            require(bool(raw.strip()) and not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"robots_unconfirmed")
            allowed=prep.robot_rules(raw,spec["link"])
            r["robots_status"]="allowed" if allowed else "disallowed"
            if not allowed:r.update(status="held",reason="robots_disallowed")
            else:
                r["page_requests"]=1;raw,h=get(spec["link"]);r.update(inspect(spec,raw,h))
        except urllib.error.HTTPError as e:r.update(status="http_error",http_status=e.code)
        except (urllib.error.URLError,TimeoutError,OSError):r.update(status="network_failure")
        except (FeedError,UnicodeError,ValueError,TypeError,KeyError,RecursionError) as e:r.update(status="held",reason=str(e) if isinstance(e,FeedError) else "parse_or_validation_failure")
        reports.append(r)
    private=dict(version=VERSION,run_id=rid,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
                 robots_requests=len(cases),page_requests=sum(r["page_requests"] for r in reports),
                 technical_candidates=sum(r["status"]=="technical_candidate_pending_editorial_review" for r in reports),
                 model_calls=0,source_ready_packets=0,publication_authorized=False,raw_body_archived=False,
                 independent_origins_verified=False,cases=reports)
    summary={**private,"cases":[{k:v for k,v in r.items() if k not in ("target","structure_hints")} for r in reports]}
    return private,summary

class Tests(unittest.TestCase):
    def spec(self):return dict(id="S1",channel="euronews",link="https://www.euronews.com/2026/12/25/port-authority-reopens-bridge-after-storm",date="2026-12-25T16:00:00+00:00")
    def doc(self,body=None,canonical=None,date="2026-12-25T16:00:00Z",title="Port authority reopens bridge after storm",free=True,extra=""):
        s=self.spec();canonical=canonical or s["link"]
        a={"@type":"NewsArticle","url":canonical,"headline":title,"datePublished":date,"author":{"name":"Fixture Author"},"isAccessibleForFree":free,"articleBody":"NOT_VISIBLE_BODY"}
        if body is None:body="<article><span itemprop='author'>Fixture Author</span><div class='article-body'><p>"+"a"*110+"</p><p>"+"b"*120+"</p></div></article>"
        return ("<html><head><link rel='canonical' href='"+canonical+"'><script type='application/ld+json'>"+json.dumps(a)+"</script>"+extra+"</head><body><h1>"+title+"</h1>"+body+"</body></html>").encode()
    def test_scoped_candidate(self):
        r=inspect(self.spec(),self.doc(),{});self.assertEqual(r["status"],"technical_candidate_pending_editorial_review");self.assertEqual(r["author_status"],"explicit_description");self.assertFalse(r["writer_authorized"]);self.assertNotIn("Fixture Author",str(r))
    def test_preserve_metadata_on_missing_body(self):
        r=inspect(self.spec(),self.doc(body="<div class='new-content'><p>"+"a"*160+"</p></div>"),{});self.assertEqual(r["body_status"],"no_scoped_body");self.assertEqual(r["canonical_status"],"matched");self.assertEqual(r["author_status"],"explicit_description");self.assertEqual(r["structure_hints"][0]["classes"],["new-content"]);self.assertNotIn("a"*160,str(r))
    def test_canonical_conflict(self):
        r=inspect(self.spec(),self.doc(canonical="https://www.euronews.com/other"),{});self.assertEqual(r["reason"],"canonical_unconfirmed")
    def test_title_conflict(self):
        r=inspect(self.spec(),self.doc(title="Unrelated report about cooking"),{});self.assertEqual(r["reason"],"headline_unconfirmed")
    def test_date_conflict(self):
        r=inspect(self.spec(),self.doc(date="2026-12-24T16:00:00Z"),{});self.assertEqual(r["reason"],"publication_date_unconfirmed")
    def test_date_only(self):
        r=inspect(self.spec(),self.doc(date="2026-12-25"),{});self.assertEqual(r["date_status"],"day_only")
    def test_access_hold(self):
        r=inspect(self.spec(),self.doc(free=False),{});self.assertEqual(r["body_status"],"access_restricted_signal")
        r=inspect(self.spec(),self.doc(),{"X-Robots-Tag":"noai"});self.assertEqual(r["reason"],"header_directive")
    def test_partial_access_declaration(self):
        self.assertTrue(restricted({"hasPart":{"isAccessibleForFree":False}}))
        self.assertFalse(restricted({"isAccessibleForFree":True}))
    def test_hidden_byline(self):
        b="<article><span style='display:none' itemprop='author'>Hidden Author</span><div class='article-body'><p>"+"a"*110+"</p><p>"+"b"*120+"</p></div></article>"
        r=inspect(self.spec(),self.doc(body=b),{});self.assertEqual(r["author_status"],"explicit_description")
    def test_hidden_content_not_body(self):
        r=inspect(self.spec(),self.doc(body="<article><div style='display:none' class='article-body'><p>"+"a"*400+"</p></div></article>"),{});self.assertEqual(r["body_status"],"no_scoped_body")
    def test_ambiguous_body(self):
        b="<div class='article-body'><p>"+"a"*200+"</p></div>"
        r=inspect(self.spec(),self.doc(body=b+b),{});self.assertEqual(r["body_status"],"ambiguous")
    def test_no_follow_when_disallowed(self):
        seen=[]
        def get(u):seen.append(u);return b"User-agent: *\nDisallow: /\n",{}
        p,s=observe([self.spec()],get,lambda:dt.datetime(2026,12,26,tzinfo=UTC),"1","a"*40);self.assertEqual(seen,[ROBOTS["euronews"]]);self.assertEqual(s["page_requests"],0)
    def test_redirect_held(self):
        seen=[]
        def get(u):
            seen.append(u)
            if u==ROBOTS["euronews"]:return b"User-agent: *\nDisallow:\n",{}
            raise urllib.error.HTTPError(u,301,"redirect",{},None)
        _,s=observe([self.spec()],get,lambda:dt.datetime(2026,12,26,tzinfo=UTC),"1","a"*40);self.assertEqual(len(seen),2);self.assertEqual(s["cases"][0]["http_status"],301)
    def test_public_projection(self):
        def get(u):
            if u==ROBOTS["euronews"]:return b"User-agent: *\nDisallow:\n",{}
            return self.doc(),{}
        p,s=observe([self.spec()],get,lambda:dt.datetime(2026,12,26,tzinfo=UTC),"1","a"*40)
        self.assertEqual(s["technical_candidates"],1);self.assertNotIn("target",s["cases"][0]);self.assertEqual(s["source_ready_packets"],0)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--input",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if not all((a.input,a.output,a.reservation)):p.error("input/output/reservation required")
    rid,head=check_dispatch(os.environ,a.reservation.read_text());cases=freeze(a.input)
    require(not a.output.exists(),"output_exists");os.umask(0o077)
    private,summary=observe(cases,readiness.fetch,lambda:dt.datetime.now(UTC),rid,head)
    write_outputs(a.output,private,summary,version=VERSION);print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":main()
