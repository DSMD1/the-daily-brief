"""V60.4 isolated specialist listing observation. No article, media or model requests."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import signal
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import xml.etree.ElementTree as ET

VERSION = "60.4"
AGENT = "TheDailyBrief-SourceReadinessPilot/1.0"
MAX_BYTES, TIMEOUT, CAP = 3_000_000, 20, 30
UTC = dt.timezone.utc
ROUTES = (
    ("pitchfork", "https://pitchfork.com/feed/google-latest-news/sitemap-google-news", "sitemap", "music_reporting", "us_music_candidate"),
    ("stereogum", "https://stereogum.com/category/music", "html", "music_reporting", "us_music_candidate"),
    ("hiphople", "https://hiphople.com/news_kr", "html", "hiphop_rnb_reporting", "korean_music_candidate"),
    ("korean_indie", "https://www.koreanindie.com/", "html", "independent_music_reporting", "korean_music_candidate"),
    ("poclanos", "https://poclanos.com/archive/", "html", "distributor_first_party", "korean_music_candidate"),
    ("fashionista", "https://fashionista.com/news-sitemap.xml", "sitemap", "fashion_reporting", "fashion_candidate"),
    ("fashionunited", "https://fashionunited.com/news", "html", "fashion_trade_reporting", "fashion_candidate"),
)
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
NEWS = "{http://www.google.com/schemas/sitemap-news/0.9}"
DIRECTIVE = re.compile(r"\b(?:noai|noarchive|nosnippet|no-store)\b", re.I)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})")
class Hold(Exception): pass
def require(ok, reason):
    if not ok: raise Hold(reason)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None
def timed_out(*_): raise TimeoutError()
def fetch(url):
    opener = build_opener(ProxyHandler({}), NoRedirect)
    req = Request(url, headers={"User-Agent":AGENT, "Accept-Encoding":"identity",
                                 "Accept":"text/plain, application/xml, text/xml, text/html"})
    old = signal.signal(signal.SIGALRM, timed_out)
    signal.setitimer(signal.ITIMER_REAL, TIMEOUT)
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            require(r.geturl()==url and r.status==200, "unexpected_response")
            require(r.headers.get("Content-Encoding","identity").strip().lower()=="identity", "content_encoding")
            require(not DIRECTIVE.search(r.headers.get("X-Robots-Tag","")), "header_directive")
            body=r.read(MAX_BYTES+1)
            require(len(body)<=MAX_BYTES, "response_limit")
            return body
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,old)
def decode(raw):
    require(len(raw)<=MAX_BYTES,"response_limit")
    out=raw.decode("utf-8-sig")
    require("\x00" not in out,"invalid_encoding")
    return out
def robot_policy(raw, endpoint, sitemap):
    text=decode(raw)
    require(not DIRECTIVE.search(text) and not re.search(r"<(?:html|!doctype)",text,re.I),"robots_format_or_directive")
    groups=[]; agents=[]; rules=[]; has_rule=False; sitemaps=[]
    for line in text.splitlines():
        key,sep,val=line.partition("#")[0].partition(":")
        if not sep: continue
        key=key.strip().lower(); val=val.strip()
        if key=="sitemap": sitemaps.append(val)
        if key=="user-agent":
            if has_rule:
                groups.append((agents,rules)); agents=[]; rules=[]; has_rule=False
            require(bool(val),"robots_format")
            agents.append(val.lower())
        elif key in ("allow","disallow"):
            require(bool(agents),"robots_format")
            has_rule=True
            if val: rules.append((key,val))
    if agents: groups.append((agents,rules))
    require(bool(groups),"robots_format")
    if sitemap: require(endpoint in sitemaps,"exact_sitemap_not_declared")
    token=AGENT.split("/")[0].lower()
    matched=[(max((len(n) if n!="*" else 0 for n in ag if n=="*" or n in token),default=-1),rs) for ag,rs in groups]
    best=max(n for n,_ in matched)
    path=urlsplit(endpoint).path
    hits=[]
    for n,rs in matched:
        if n<0 or n!=best: continue
        for kind,pat in rs:
            require("%" not in pat and pat.startswith("/") and pat.isascii(),"robots_pattern_unconfirmed")
            anchored=pat.endswith("$")
            literal=pat[:-1] if anchored else pat
            if re.search("^"+".*".join(re.escape(x) for x in literal.split("*"))+("$" if anchored else ""),path):
                hits.append((len(literal.replace("*","")), kind=="allow"))
    return max(hits,default=(0,True))[1]
def valid_link(link, endpoint):
    if not isinstance(link,str) or not link or len(link)>2048 or re.search(r"[\s\x00-\x1f\x7f]",link): return None
    try:
        u=urlsplit(link); origin=urlsplit(endpoint)
        if u.scheme!="https" or u.netloc!=origin.netloc or u.query or u.fragment or u.path in ("","/") or link==endpoint: return None
        if re.search(r"\.(?:mp3|wav|mp4|jpg|png|pdf|xml|zip|webp|m4a|aac|ogg|flac|svg)$",u.path,re.I): return None
        if re.match(r"^/(?:tag|category|author|search|page|about|privacy|terms|shop|forum|community|login|account|feed)(?:/|$)",u.path,re.I): return None
        return link
    except ValueError: return None
def date_state(value,now):
    if not value: return "missing",None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        try: dt.date.fromisoformat(value)
        except ValueError: return "invalid",None
        return "date_only",None
    if not DATE.fullmatch(value): return "invalid_or_unzoned",None
    try: t=dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(UTC)
    except ValueError: return "invalid",None
    delta=now-t
    if delta < -dt.timedelta(hours=1): state="future"
    elif delta <= dt.timedelta(hours=36): state="fresh_36h"
    elif delta <= dt.timedelta(days=7): state="context_7d_only"
    else: state="older"
    return state,t.isoformat()
def single(node,tag):
    values=node.findall(tag)
    return (values[0].text or "").strip() if len(values)==1 and not len(values[0]) else ""
def xml_rows(raw):
    text=decode(raw)
    require(not re.search(r"<!\s*(?:DOCTYPE|ENTITY)",text,re.I),"unsafe_xml")
    try: root=ET.fromstring(text)
    except ET.ParseError: raise Hold("invalid_xml")
    require(root.tag==SM+"urlset","not_news_urlset")
    nodes=root.findall(SM+"url")
    require(len(nodes)<=1000,"xml_row_limit")
    rows=[]
    for item in nodes:
        ns=item.findall(NEWS+"news")
        if len(ns)!=1: continue
        n=ns[0]
        rows.append((single(item,SM+"loc"), bool(single(n,NEWS+"title")), single(n,NEWS+"publication_date")))
    require(bool(rows),"no_news_metadata")
    return rows,len(nodes)

VOID=set("area base br col embed hr img input link meta param source track wbr".split())
class Listing(HTMLParser):
    """Conservative semantic listing adapter: only heading links in main/article.
    Date only if explicit datePublished belongs to a single-link article card.
    Never captures headline text, scripts, descriptions or bodies."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]; self.rows=[]; self.cards={}; self.anchor=None; self.directive=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        parent=self.stack[-1] if self.stack else ("",False,False,None,False)
        hidden=parent[1] or tag in ("nav","aside","footer","header","script","style","noscript","form","button") or "hidden" in a or a.get("aria-hidden")=="true"
        main=parent[2] or tag=="main" or a.get("role")=="main"
        card=parent[3]
        if tag=="article" and not hidden:
            card=len(self.cards); self.cards[card]={"links":[], "dates":[]}
        heading=parent[4] or tag in ("h2","h3","h4") or a.get("itemprop")=="headline"
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot") and DIRECTIVE.search(a.get("content") or ""): self.directive=True
        if not hidden and card is not None and a.get("itemprop")=="datePublished":
            val=a.get("datetime") or a.get("content") or ""
            if val:self.cards[card]["dates"].append(val)
        if tag=="a":
            self.anchor=None
            if not hidden and (main or card is not None) and a.get("href"):
                self.anchor={"link":a["href"],"heading":heading,"text":False,"card":card}
        if self.anchor and heading and not hidden: self.anchor["heading"]=True
        if tag not in VOID: self.stack.append((tag,hidden,main,card,heading))
        if len(self.stack)>500: raise Hold("html_nesting_limit")
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if self.anchor and data.strip() and self.stack and not self.stack[-1][1] and self.stack[-1][4]:self.anchor["text"]=True
    def handle_endtag(self,tag):
        if tag=="a" and self.anchor:
            x=self.anchor; self.anchor=None
            if x["heading"] and x["text"]:
                self.rows.append((x["link"],True,x["card"]))
                if x["card"] is not None:self.cards[x["card"]]["links"].append(x["link"])
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:del self.stack[i:];break
def html_rows(raw, endpoint):
    parser=Listing(); parser.feed(decode(raw));parser.close()
    require(not parser.directive,"html_directive")
    require(bool(parser.rows),"layout_unconfirmed_no_semantic_links")
    require(len(parser.rows)<=3000,"html_row_limit")
    rows=[]
    for href,title,card in parser.rows:
        dates=parser.cards[card]["dates"] if card is not None and len(set(parser.cards[card]["links"]))==1 else []
        # Ambiguous or non-publication date remains missing, never infer from page path/timestamp.
        value=dates[0] if dates and len(set(dates))==1 else ""
        rows.append((urljoin(endpoint,href),title,value))
    return rows,len(rows)
def parse(raw,route,now):
    rid,endpoint,method,role,hint=route
    rows,returned=xml_rows(raw) if method=="sitemap" else html_rows(raw,endpoint)
    by={}; conflicts=set(); counts=Counter()
    for link,title,rawdate in rows:
        link=valid_link(link,endpoint)
        if not link:counts["invalid_or_out_of_scope"]+=1;continue
        if link in by:
            counts["duplicate_url"]+=1
            if by[link][0]!=rawdate:conflicts.add(link)
            continue
        by[link]=(rawdate,title)
    counts["conflicting_urls"]=len(conflicts)
    if not by:raise Hold("no_scoped_candidate_links")
    eligible=[]
    for link,(rawdate,title) in by.items():
        state,date=date_state(rawdate,now)
        if link in conflicts:state,date="conflicting",None
        counts["date_"+state]+=1
        if state in ("older","future","conflicting"):continue
        eligible.append(dict(route_id=rid,link=link,date_state=state,declared_date_utc=date,title_present=title,role_hint=role,coverage_hint=hint,source_ready=False,publication_time_verified=False))
    # Fresh then contextual then unknown; cap total, never promote unknown to fresh.
    eligible.sort(key=lambda x:{"fresh_36h":0,"context_7d_only":1}.get(x["date_state"],2))
    counts.update(returned_rows=returned,parsed_rows=len(rows),unique_scoped_links=len(by),eligible_before_cap=len(eligible),cap_excluded=max(0,len(eligible)-CAP),retained=min(CAP,len(eligible)))
    return eligible[:CAP],dict(counts)
def observe(get,now,run,head):
    start=now(); all_rows=[]; reports=[]
    for route in ROUTES:
        rid,endpoint,method,role,hint=route
        robots=urljoin(endpoint,"/robots.txt")
        report=dict(route_id=rid,method=method,role_hint=role,coverage_hint=hint,robots_requests=1,listing_requests=0,status="held_robots",retained=0)
        phase="robots"
        try:
            try:
                allowed=robot_policy(get(robots),endpoint,method=="sitemap")
                report["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                if e.code!=404 or method=="sitemap":raise
                allowed=True; report["robots_status"]="not_found_404"
            if allowed:
                phase="listing";report["listing_requests"]=1
                raw=get(endpoint)
                leads,counts=parse(raw,route,start)
                report.update(status="parsed",counts=counts,retained=len(leads),response_bytes=len(raw))
                all_rows.extend(leads)
        except HTTPError as e:report.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):report.update(status="network_failure",phase=phase)
        except (Hold,UnicodeError,ValueError,RecursionError) as e:report.update(status="held",phase=phase,reason=str(e) if isinstance(e,Hold) else "decode_or_parse_error")
        reports.append(report)
    links=defaultdict(set)
    for row in all_rows:links[row["link"]].add(row["route_id"])
    summary=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),routes=reports,requests=sum(r["robots_requests"]+r["listing_requests"] for r in reports),retained=len(all_rows),distinct_urls=len(links),multi_route_urls=sum(len(x)>1 for x in links.values()),retained_date_states=dict(Counter(r["date_state"] for r in all_rows)),source_ready=0,article_requests=0,media_requests=0,model_calls=0,publication_authorized=False,independent_origins_verified=False,raw_archived=False)
    require(summary["requests"]<=14 and len(all_rows)<=210,"census")
    return summary,all_rows
def json_bytes(obj):return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def write(output,summary,rows):
    output.mkdir(mode=0o700)
    files={"summary.json":json_bytes(summary),"private-leads.json":json_bytes(rows)}
    files["manifest.json"]=json_bytes(dict(version=VERSION,run_id=summary["run_id"],head_sha=summary["head_sha"],files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()}))
    for name,body in files.items():
        with (output/name).open("xb") as f:f.write(body)
def verify(output):
    m=json.loads((output/"manifest.json").read_bytes())
    require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-leads.json"},"manifest")
    for name,check in m["files"].items():
        b=(output/name).read_bytes()
        require(check==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"manifest_hash")
    s=json.loads((output/"summary.json").read_bytes());rows=json.loads((output/"private-leads.json").read_bytes())
    require((s["run_id"],s["head_sha"])==(m["run_id"],m["head_sha"]) and s["retained"]==len(rows) and s["requests"]<=14,"manifest_census")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);args=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and args.reservation.read_text()==run+"\n" and not args.output.exists(),"dispatch_binding")
    summary,rows=observe(fetch,lambda:dt.datetime.now(UTC),run,head)
    os.umask(0o077);write(args.output,summary,rows);verify(args.output)
    print(json_bytes(summary).decode(),end="")
if __name__=="__main__":main()
