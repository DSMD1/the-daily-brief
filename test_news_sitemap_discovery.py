"""V59.6.6: bounded publisher-declared News Sitemap metadata discovery."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import unittest
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

import test_newsroom_source_preparation as prep
import test_source_readiness_pilot as readiness
import test_gdelt_discovery_pilot as gdelt
from test_source_portfolio_pilot import write_outputs

VERSION="59.6.6"
ROUTES=(
    ("euronews","https://www.euronews.com/robots.txt","https://www.euronews.com/news.xml","general_international_europe"),
    ("kyiv_independent","https://kyivindependent.com/robots.txt","https://kyivindependent.com/news-sitemap.xml","regional_ukraine"),
    ("times_of_israel","https://www.timesofisrael.com/robots.txt","https://www.timesofisrael.com/news-sitemap.xml","regional_middle_east"),
)
PARENT_HASH="21d9a740bc7795da38c43b9b911f178a1d831f07041164fe7a3be57e075f2a8d"
MAX_RETAINED=30
SM="{http://www.sitemaps.org/schemas/sitemap/0.9}"
NEWS="{http://www.google.com/schemas/sitemap-news/0.9}"
FRESH="within_36h_declared_only"
DATE_PATTERN=re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})$")

def require(ok,why):
    if not ok:raise gdelt.FeedError(why)

def fetch(url):
    # Same transparent project identity as the existing source-readiness pilot;
    # explicit XML accept for sitemap retrieval, no redirect or retry.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),gdelt.NoRedirect)
    req=urllib.request.Request(url,headers={"User-Agent":readiness.AGENT,
        "Accept-Encoding":"identity","Accept":"application/xml, text/xml, text/plain"})
    old=signal.signal(signal.SIGALRM,gdelt.timeout_handler)
    signal.setitimer(signal.ITIMER_REAL,gdelt.TIMEOUT)
    try:
        with opener.open(req,timeout=gdelt.TIMEOUT) as r:
            require(r.geturl()==url and r.status==200 and r.headers.get("Content-Encoding","identity").strip().lower()=="identity","unexpected_response")
            raw=r.read(gdelt.MAX_BYTES+1)
            require(len(raw)<=gdelt.MAX_BYTES,"response_limit")
            return raw,dict(r.headers.items())
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,old)

def freeze(raw):
    require(hashlib.sha256(raw).hexdigest()==PARENT_HASH,"parent_hash_mismatch")
    d=json.loads(raw)
    require(d["run_id"]=="51903388409" and d["version"]=="59.6.4" and len(d["leads"])==199,"parent_identity_mismatch")
    links={x["link"] for x in d["leads"]}
    require(len(links)==199 and not d["publication_authorized"],"parent_census_mismatch")
    return links

def single(node,key):
    a=node.findall(key)
    if len(a)!=1 or len(a[0]):return None
    return (a[0].text or "").strip() or None

def url_ok(value,endpoint):
    if not value or len(value)>2048 or re.search(r"[\s\x00-\x1f\x7f]",value):return False
    try:
        u=urllib.parse.urlsplit(value)
        return (u.scheme=="https" and u.netloc==urllib.parse.urlsplit(endpoint).netloc
                and u.path not in ("","/") and not u.query and not u.fragment
                and not u.username and not u.password)
    except ValueError:return False

def date_status(value,now):
    if not value:return None,"missing"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        try:dt.date.fromisoformat(value)
        except ValueError:return None,"invalid"
        return None,"date_only"
    if not DATE_PATTERN.fullmatch(value):return None,"invalid_or_unzoned"
    return gdelt.declared_time(value,now)

def robots_ok(raw,endpoint):
    require(len(raw)<=readiness.MAX_BYTES,"response_limit")
    text=raw.decode("utf-8-sig")
    require(bool(text.strip()) and not re.search(r"\b(?:noai|no-store)\b",text,re.I),"robots_unconfirmed_or_directive")
    declarations=[m.group(1).strip() for m in re.finditer(r"^\s*sitemap\s*:\s*([^\r\n]+)",text,re.I|re.M)]
    require(endpoint in declarations,"exact_sitemap_not_declared")
    return prep.robot_rules(raw,endpoint)

def parse(raw,route,now):
    name,_,endpoint,_=route
    require(len(raw)<=readiness.MAX_BYTES,"response_limit")
    decoded=raw.decode("utf-8-sig")
    require("\x00" not in decoded and not re.search(r"<!\s*(?:DOCTYPE|ENTITY)",decoded,re.I),"unsafe_xml")
    try:root=ET.fromstring(decoded)
    except ET.ParseError:raise gdelt.FeedError("invalid_xml")
    require(root.tag==SM+"urlset","not_news_urlset")
    urls=root.findall(SM+"url")
    require(len(urls)<=1000,"url_count_limit")
    bins=Counter(); rows={}; conflicts=set(); seen=set()
    for pos,item in enumerate(urls,1):
        link=single(item,SM+"loc")
        ns=item.findall(NEWS+"news")
        if len(ns)!=1:bins["missing_or_multiple_news"]+=1;continue
        if not url_ok(link,endpoint):bins["out_of_scope_or_invalid_url"]+=1;continue
        news=ns[0];pubs=news.findall(NEWS+"publication")
        if len(pubs)!=1 or not single(pubs[0],NEWS+"name") or not single(pubs[0],NEWS+"language") or not single(news,NEWS+"title"):
            bins["missing_required_news_metadata"]+=1;continue
        val=single(news,NEWS+"publication_date")
        date,status=date_status(val,now)
        bins["date_"+status]+=1
        # Duplicate URL with disagreeing raw publication date is held altogether.
        if link in seen:
            bins["duplicate_url"]+=1
            if rows[link][0]!=val:conflicts.add(link)
            continue
        seen.add(link);rows[link]=(val,date,status,pos)
    bins["conflicting_date_urls"]=len(conflicts)
    eligible=[]
    for link,(_,date,status,pos) in rows.items():
        if link not in conflicts and status==FRESH:
            eligible.append(dict(channel=name,position=pos,link=link,declared_date_utc=date,
                date_basis="publisher_news_sitemap_declared_only",publication_time_verified=False,original_text_ready=False))
    counts=dict(bins)
    counts.update(returned_urls=len(urls),distinct_valid_metadata_urls=len(rows),fresh_eligible_before_cap=len(eligible),
                  cap_excluded=max(0,len(eligible)-MAX_RETAINED))
    return eligible[:MAX_RETAINED],counts

def observe(get,now,rid,head,prior):
    started=now();reports=[];leads=[]
    for route in ROUTES:
        name,robots,endpoint,coverage=route
        report=dict(channel=name,coverage_hint=coverage,robots_status="unconfirmed",robots_requests=1,
                    sitemap_requests=0,retained=0,status="held_robots")
        start=now()
        try:
            raw,h=get(robots)
            require(not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"robots_header_directive")
            allowed=robots_ok(raw,endpoint)
            report["robots_status"]="allowed_and_declared" if allowed else "disallowed"
            if allowed:
                report.update(sitemap_requests=1,status="held_sitemap")
                raw,h=get(endpoint)
                require(not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"sitemap_header_directive")
                items,counts=parse(raw,route,started)
                report.update(status="parsed",counts=counts,retained=len(items),response_bytes=len(raw))
                leads.extend(items)
        except urllib.error.HTTPError as e:report.update(status="http_error",http_status=e.code)
        except (urllib.error.URLError,TimeoutError,OSError):report.update(status="network_failure")
        except (gdelt.FeedError,UnicodeError,ValueError) as e:
            report.update(status="rejected",reason=str(e) if isinstance(e,gdelt.FeedError) else "decode_or_value_error")
        report["elapsed_seconds"]=round((now()-start).total_seconds(),3);reports.append(report)
    links={x["link"] for x in leads}
    summary=dict(version=VERSION,run_id=rid,head_sha=head,started_at_utc=started.isoformat(),finished_at_utc=now().isoformat(),
                 channels=reports,robots_requests=sum(r["robots_requests"] for r in reports),
                 sitemap_requests=sum(r["sitemap_requests"] for r in reports),
                 retained=len(leads),distinct_urls=len(links),overlap_prior_retained_urls=len(links&prior),
                 prior_comparison="V59.6.4 capped snapshot at different time; URL overlap only",
                 model_calls=0,publisher_page_requests=0,source_ready_packets=0,publication_authorized=False,
                 independent_origins_verified=False,selection_performed=False,raw_xml_archived=False)
    require(len(leads)==sum(r["retained"] for r in reports)<=len(ROUTES)*MAX_RETAINED,"retention_census")
    return {**summary,"leads":leads},summary

class Tests(unittest.TestCase):
    now=dt.datetime(2026,12,26,5,tzinfo=gdelt.UTC)
    def doc(self,route=ROUTES[0],dates=("2026-12-26T04:00:00Z",),links=None):
        host=urllib.parse.urlsplit(route[2]).netloc
        if links is None:links=[f"https://{host}/article-{i}" for i in range(len(dates))]
        xml='<urlset xmlns="'+SM[1:-1]+'" xmlns:news="'+NEWS[1:-1]+'">'
        for l,d in zip(links,dates):
            xml+=f'<url><loc>{escape(l)}</loc><lastmod>2026-12-26T04:00:00Z</lastmod><news:news><news:publication><news:name>Fixture</news:name><news:language>en</news:language></news:publication><news:title>NOT ARCHIVED</news:title><news:publication_date>{escape(d)}</news:publication_date></news:news></url>'
        return (xml+"</urlset>").encode()
    def test_fresh_and_old(self):
        rows,c=parse(self.doc(dates=("2026-12-26T04:00:00Z","2026-12-24T00:00:00Z")),ROUTES[0],self.now)
        self.assertEqual(len(rows),1);self.assertEqual(c["returned_urls"],2);self.assertNotIn("NOT ARCHIVED",str(rows))
    def test_no_lastmod_fallback(self):
        rows,c=parse(self.doc(dates=("", "2026-12-26","2026-12-26T04:00:00", "2026-12-26T06:00:00Z")),ROUTES[0],self.now)
        self.assertEqual(rows,[]);self.assertEqual(c["date_missing"],1);self.assertEqual(c["date_date_only"],1)
    def test_namespaces_and_index(self):
        for xml in (b"<urlset/>",b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"/>',b"<!DOCTYPE foo><foo/>"):
            with self.assertRaises(gdelt.FeedError):parse(xml,ROUTES[0],self.now)
    def test_conflicting_duplicates(self):
        l="https://www.euronews.com/test"
        r,c=parse(self.doc(dates=("2026-12-26T04:00:00Z","2026-12-25T04:00:00Z"),links=(l,l)),ROUTES[0],self.now)
        self.assertFalse(r);self.assertEqual(c["conflicting_date_urls"],1)
    def test_duplicate_same_date(self):
        l="https://www.euronews.com/test"
        r,c=parse(self.doc(dates=("2026-12-26T04:00:00Z",)*2,links=(l,l)),ROUTES[0],self.now)
        self.assertEqual(len(r),1)
    def test_host_and_cap(self):
        r,c=parse(self.doc(dates=("2026-12-26T04:00:00Z",)*32),ROUTES[0],self.now);self.assertEqual(len(r),30);self.assertEqual(c["cap_excluded"],2)
        r,c=parse(self.doc(links=["https://example.invalid/a"]),ROUTES[0],self.now);self.assertFalse(r)
    def test_robots(self):
        target=ROUTES[0][2]
        for raw in (b"User-agent: *\nDisallow:\n",b""):
            with self.assertRaises(gdelt.FeedError):robots_ok(raw,target)
        self.assertFalse(robots_ok(("User-agent: *\nDisallow: /\nSitemap: "+target).encode(),target))
        self.assertTrue(robots_ok(("User-agent: *\nDisallow:\nSitemap: "+target).encode(),target))
    def test_batch(self):
        seen=[]
        def get(u):
            seen.append(u)
            ch=next(r for r in ROUTES if u in r[1:3])
            if u==ch[1]:
                return ("User-agent: *\nDisallow:\nSitemap: "+ch[2]).encode(),{}
            return self.doc(ch),{}
        p,s=observe(get,lambda:self.now,"1","a"*40,{"https://www.euronews.com/article-0"})
        self.assertEqual(seen,[u for r in ROUTES for u in r[1:3]])
        self.assertEqual(s["retained"],3);self.assertEqual(s["overlap_prior_retained_urls"],1)
        self.assertEqual(s,{k:v for k,v in p.items() if k!="leads"});self.assertEqual(s["model_calls"],0)
    def test_no_follow_if_robots_held(self):
        seen=[]
        def get(u):seen.append(u);return b"User-agent: *\nDisallow: /\n",{}
        p,s=observe(get,lambda:self.now,"1","a"*40,set())
        self.assertEqual(seen,[r[1] for r in ROUTES]);self.assertEqual(s["sitemap_requests"],0)
    def test_header_and_redirect(self):
        seen=[]
        def get(u):
            seen.append(u)
            raise urllib.error.HTTPError(u,301,"redirect",{},None)
        _,s=observe(get,lambda:self.now,"1","a"*40,set())
        self.assertEqual(len(seen),3);self.assertEqual(s["sitemap_requests"],0)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--input",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if not all((a.input,a.output,a.reservation)):p.error("input/output/reservation required")
    rid,head=gdelt.check_dispatch(os.environ,a.reservation.read_text())
    prior=freeze(a.input.read_bytes());require(not a.output.exists(),"output_exists")
    os.umask(0o077)
    private,summary=observe(fetch,lambda:dt.datetime.now(gdelt.UTC),rid,head,prior)
    write_outputs(a.output,private,summary,version=VERSION)
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":main()
