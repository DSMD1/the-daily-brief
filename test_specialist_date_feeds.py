"""V60.5 official-feed and date-aware listing pilot, metadata only."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET
import test_specialist_discovery as base

VERSION="60.5"
ROUTES=(
 ("guardian_fashion_rss","https://www.theguardian.com/fashion/rss","rss","fashion_reporting","fashion_candidate",("www.theguardian.com",)),
 ("lemonde_fashion_rss","https://www.lemonde.fr/en/fashion/rss_full.xml","rss","fashion_reporting","fashion_candidate",("www.lemonde.fr",)),
 ("koreatimes_entertainment_rss","https://feed.koreatimes.co.kr/k/entertainment.xml","rss","general_entertainment_reporting","korean_music_candidate",("www.koreatimes.co.kr","koreatimes.co.kr")),
 ("thekmeal_hiphop","https://thekmeal.com/category/k-hip-hop/","html","hiphop_rnb_roundups","korean_music_candidate",("thekmeal.com",)),
 ("stereogum_all","https://stereogum.com/all","html","music_reporting","us_music_candidate",("stereogum.com",)),
 ("ratedrnb_news","https://ratedrnb.com/news/","html","rnb_reporting","us_music_candidate",("ratedrnb.com",)),
)
ATOM="{http://www.w3.org/2005/Atom}"
# Only explicit publication markers; a CSS class is a candidate declaration, not verification.
PUBLISHED_CLASSES={"published","date-published","post-published","entry-published"}
def rfc_date(raw):
    if not raw:return ""
    # Require real timezone; -0000 explicitly denotes unknown zone.
    if not re.search(r"(?:[+-]\d{4}|GMT|UTC|UT)$",raw,re.I) or raw.endswith("-0000"):return raw
    try:
        t=parsedate_to_datetime(raw)
        if t.tzinfo is not None:return t.isoformat()
    except (TypeError,ValueError,OverflowError):pass
    return raw

def feed_rows(raw):
    s=base.decode(raw);base.require(not re.search(r"<!\s*(?:DOCTYPE|ENTITY)",s,re.I),"unsafe_xml")
    try:root=ET.fromstring(s)
    except ET.ParseError:raise base.Hold("invalid_xml")
    rows=[]
    if root.tag=="rss" and len(root.findall("channel"))==1:
        nodes=root.find("channel").findall("item")
        for item in nodes:
            rows.append((base.single(item,"link"),bool(base.single(item,"title")),rfc_date(base.single(item,"pubDate")),"rss_pubDate"))
    elif root.tag==ATOM+"feed":
        nodes=root.findall(ATOM+"entry")
        for item in nodes:
            links=[x.get("href","") for x in item.findall(ATOM+"link") if x.get("rel","alternate")=="alternate" and x.get("type","text/html") in ("text/html","application/xhtml+xml")]
            rows.append((links[0] if len(links)==1 else "", bool(base.single(item,ATOM+"title")),base.single(item,ATOM+"published"),"atom_published"))
    else:raise base.Hold("unsupported_feed")
    base.require(len(rows)<=1000,"feed_row_limit")
    return rows,len(rows)

class DatedListing(base.Listing):
    """Extends prior semantic article adapter with declared publication markers.
    Never associates a date outside its own single-headline article card."""
    def __init__(self):
        super().__init__();self.textdate=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        classes=set((a.get("class") or "").lower().split())
        contradictory=a.get("itemprop")=="dateModified" or bool(classes&{"updated","modified","date-modified","entry-modified"})
        # Prevent inherited datePublished handling from accepting mixed declarations.
        safe_attrs=[(k,v) for k,v in attrs if not (contradictory and k=="itemprop")]
        super().handle_starttag(tag,safe_attrs)
        if tag in base.VOID or not self.stack:return
        _,hidden,_,card,_=self.stack[-1]
        if hidden or card is None:return
        if contradictory:
            if a.get("itemprop")=="datePublished" or classes&PUBLISHED_CLASSES:
                self.cards[card]["dates"].extend(["ambiguous-published","ambiguous-modified"])
            return
        explicit=a.get("itemprop")=="datePublished" or (tag=="time" and bool(classes&PUBLISHED_CLASSES))
        if not explicit:return
        val=a.get("datetime") or a.get("content") or ""
        if val:
            self.cards[card]["dates"].append(val)
        elif tag=="time" and self.textdate is None:self.textdate=(card,[])
    def handle_data(self,data):
        super().handle_data(data)
        if self.textdate is not None and self.stack and not self.stack[-1][1]:
            parts=self.textdate[1]
            if sum(map(len,parts))<100:parts.append(data[:100])
    def handle_endtag(self,tag):
        if tag=="time" and self.textdate is not None:
            card,parts=self.textdate;self.textdate=None
            value=" ".join("".join(parts).split())
            # Only absolute full calendar date, never relative date or duration.
            for fmt in ("%B %d, %Y","%b %d, %Y","%Y-%m-%d"):
                try:
                    value=dt.datetime.strptime(value,fmt).date().isoformat()
                    self.cards[card]["dates"].append(value);break
                except ValueError:pass
        super().handle_endtag(tag)

def listing_rows(raw,endpoint):
    p=DatedListing();p.feed(base.decode(raw));p.close()
    base.require(not p.directive,"html_directive")
    base.require(bool(p.rows) and len(p.rows)<=3000,"layout_unconfirmed")
    result=[]
    for href,title,card in p.rows:
        dates=p.cards[card]["dates"] if card is not None and len(set(p.cards[card]["links"]))==1 else []
        # Conflicting card date markers are explicitly held as unknown ambiguity.
        date=dates[0] if dates and len(set(dates))==1 else ""
        basis="html_declared_publication" if date else ("html_conflicting_date" if dates else "html_unbound_or_missing")
        result.append((urljoin(endpoint,href),title,date,basis))
    return result,len(result)

def scoped_link(link,route):
    try:u=urlsplit(link)
    except ValueError:return None
    if u.netloc not in route[5]:return None
    return base.valid_link(link,"https://"+u.netloc+"/") if link!=route[1] else None

def parse(raw,route,now):
    rid,endpoint,method,role,hint,_=route
    rows,returned=feed_rows(raw) if method=="rss" else listing_rows(raw,endpoint)
    counts=Counter(); by={};conflicts=set()
    for link,title,date,basis in rows:
        link=scoped_link(link,route)
        if not link:counts["invalid_or_out_of_scope"]+=1;continue
        if link in by:
            counts["duplicate_url"]+=1
            if by[link]!=(title,date,basis):conflicts.add(link)
            continue
        by[link]=(title,date,basis)
    # Empty valid feed is a successful zero-yield observation, not parser failure.
    if returned and not by:raise base.Hold("no_scoped_candidate_links")
    eligible=[]
    for link,(title,rawdate,basis) in by.items():
        state,date=base.date_state(rawdate,now)
        if link in conflicts or basis=="html_conflicting_date":state,date="conflicting",None
        counts["date_"+state]+=1
        if state in ("older","future","conflicting"):continue
        eligible.append(dict(route_id=rid,link=link,title_present=title,
          date_state=state,declared_date_utc=date,declared_calendar_date=rawdate if state=="date_only" else None,date_basis=basis,
          role_hint=role,coverage_hint=hint,source_ready=False,publication_time_verified=False))
    eligible.sort(key=lambda x:{"fresh_36h":0,"context_7d_only":1,"date_only":2}.get(x["date_state"],3))
    counts.update(returned_rows=returned,unique_scoped_links=len(by),eligible_before_cap=len(eligible),cap_excluded=max(0,len(eligible)-base.CAP),retained=min(base.CAP,len(eligible)))
    return eligible[:base.CAP],dict(counts)

def observe(get,now,run,head):
    started=now();reports=[];leads=[]
    for route in ROUTES:
        rid,endpoint,method,role,hint,_=route
        report=dict(route_id=rid,method=method,role_hint=role,coverage_hint=hint,robots_requests=1,listing_requests=0,status="held_robots",retained=0)
        phase="robots"
        try:
            try:
                allowed=base.robot_policy(get(urljoin(endpoint,"/robots.txt")),endpoint,False)
                report["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                if e.code!=404:raise
                allowed=True;report["robots_status"]="not_found_404"
            if allowed:
                phase="listing";report["listing_requests"]=1
                raw=get(endpoint);rows,counts=parse(raw,route,started)
                leads.extend(rows);report.update(status="parsed",counts=counts,retained=len(rows),response_bytes=len(raw))
        except HTTPError as e:report.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):report.update(status="network_failure",phase=phase)
        except (base.Hold,UnicodeError,ValueError,RecursionError) as e:report.update(status="held",phase=phase,reason=str(e) if isinstance(e,base.Hold) else "decode_or_parse_error")
        reports.append(report)
    links=defaultdict(set)
    for r in leads:links[r["link"]].add(r["route_id"])
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=started.isoformat(),finished_at_utc=now().isoformat(),routes=reports,requests=sum(r["robots_requests"]+r["listing_requests"] for r in reports),retained=len(leads),distinct_urls=len(links),multi_route_urls=sum(len(x)>1 for x in links.values()),retained_date_states=dict(Counter(r["date_state"] for r in leads)),source_ready=0,article_requests=0,media_requests=0,model_calls=0,publication_authorized=False,independent_origins_verified=False,raw_archived=False)
    base.require(s["requests"]<=2*len(ROUTES) and len(leads)<=base.CAP*len(ROUTES),"census")
    return s,leads

def write(out,s,rows):
    out.mkdir(mode=0o700)
    files={"summary.json":base.json_bytes(s),"private-leads.json":base.json_bytes(rows)}
    files["manifest.json"]=base.json_bytes(dict(version=VERSION,run_id=s["run_id"],head_sha=s["head_sha"],files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()}))
    for n,b in files.items():
        with (out/n).open("xb") as f:f.write(b)
def verify(out):
    m=json.loads((out/"manifest.json").read_bytes())
    base.require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-leads.json"},"manifest")
    for n,check in m["files"].items():
        b=(out/n).read_bytes();base.require(check==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"manifest_hash")
    s=json.loads((out/"summary.json").read_bytes());rows=json.loads((out/"private-leads.json").read_bytes())
    base.require((s["run_id"],s["head_sha"])==(m["run_id"],m["head_sha"]) and s["retained"]==len(rows) and s["requests"]<=12,"manifest_census")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    base.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,rows=observe(base.fetch,lambda:dt.datetime.now(base.UTC),run,head)
    os.umask(0o077);write(a.output,s,rows);verify(a.output);print(base.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
