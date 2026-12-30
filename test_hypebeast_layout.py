"""V60.11 scoped fashion listing observation; display time is NOT verified publication."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError,URLError
from urllib.parse import urljoin
import test_specialist_discovery as base
import test_fashion_portfolio as old
import test_discovery_precision_lanes as precision
from test_specialist_layout_dates import HIDDEN

VERSION="60.11"
ROUTE=old.ROUTES[1]
RID,ENDPOINT,ROLE,_=ROUTE
ROBOTS="https://hypebeast.com/robots.txt"
TIME_GROUPS={"post-box-meta-author-time","post-box-content-meta-time-info"}
SPONSOR={"post-box-presented-by","post-box-content-presented-by","presented-by"}
FLAGS=dict(precision.FLAGS, registry_adopted=False)
class Cards(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.cards=[];self.roots=0;self.directive=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);cls=set((a.get("class") or "").split())
        p=self.stack[-1] if self.stack else {}
        hidden=p.get("hidden",False) or tag in HIDDEN or "hidden" in a or a.get("aria-hidden")=="true"
        root=p.get("root",False)
        if not hidden and tag=="div" and a.get("id")=="latest-posts":
            self.roots+=1;root=True
        card=p.get("card");title=p.get("title");time=p.get("time")
        group=p.get("group")
        if not hidden and root and tag=="div" and "posts" in p.get("classes",set()) and "post-box-container" in cls and re.fullmatch(r"post-\d+",a.get("id") or ""):
            nested=card is not None
            if nested:self.cards[card]["invalid"]=True
            card=len(self.cards);self.cards.append(dict(id=a["id"],invalid=nested,sponsored=bool(cls&SPONSOR),titles=[],categories=[],times=[]));title=time=group=None
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot") and base.DIRECTIVE.search(a.get("content") or ""):self.directive=True
        if not hidden and card is not None:
            c=self.cards[card]
            if cls&SPONSOR:c["sponsored"]=True
            if tag=="div" and cls&TIME_GROUPS:
                group=next(iter(cls&TIME_GROUPS)) if len(cls&TIME_GROUPS)==1 else "ambiguous"
            if tag=="a":
                title=None
                if "title" in cls and "post-box-content-title" in p.get("classes",set()):
                    title=len(c["titles"]);c["titles"].append(dict(href=a.get("href",""),heading=False,text=False))
                if {"category","fashion-category"}<=cls and "post-box-content-categories-title" in p.get("classes",set()):
                    c["categories"].append(a.get("href",""))
            if tag=="h2" and title is not None:c["titles"][title]["heading"]=True
            if tag=="time" and group in TIME_GROUPS and "time" in p.get("classes",set()):
                time=len(c["times"]);c["times"].append(dict(group=group,stamp=a.get("datetime"),classes=cls,itemprop=a.get("itemprop"),text=""))
        if tag not in base.VOID:self.stack.append(dict(tag=tag,classes=cls,hidden=hidden,root=root,card=card,title=title,time=time,group=group))
        base.require(len(self.stack)<=500 and len(self.cards)<=1000,"layout_limit")
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in base.VOID:self.handle_endtag(tag)
    def handle_data(self,s):
        if not self.stack:return
        p=self.stack[-1]
        if p["hidden"] or p["card"] is None:return
        c=self.cards[p["card"]]
        if p["title"] is not None and s.strip():c["titles"][p["title"]]["text"]=True
        if p["time"] is not None:
            t=c["times"][p["time"]];t["text"]=(t["text"]+s)[:101]
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]["tag"]==tag:del self.stack[i:];break

def candidate_date(times,now):
    out=dict(lane="unconfirmed",date_precision="unknown",date_basis="display_time_missing_or_ambiguous",
        display_timestamp_utc=None,declared_calendar_date=None,publication_time_verified=False,display_window=None)
    if len(times)!=2 or {t["group"] for t in times}!=TIME_GROUPS or any(t["itemprop"] not in (None,"datePublished") or t["classes"]&{"modified","updated"} for t in times):return out
    try:
        if all(t["stamp"] and "timeago" in t["classes"] for t in times):
            stamps={precision.ts(t["stamp"]) for t in times}
            if len(stamps)!=1:return out
            stamp=stamps.pop();age=now-stamp
            bucket="future" if age < -dt.timedelta(hours=1) else "within_36h" if age<=dt.timedelta(hours=36) else "within_7d" if age<=dt.timedelta(days=7) else "older"
            # No explicit publication meaning in observed timeago markup. Only a display timestamp.
            out.update(date_precision="zoned_display_time",date_basis="observed_listing_display_timestamp",
                display_timestamp_utc=stamp.isoformat(),display_window=bucket)
            if bucket in ("older","future"):out["lane"]="held"
        elif all(not t["stamp"] for t in times):
            dates={dt.datetime.strptime(" ".join(t["text"].split()),"%b %d, %Y").date() for t in times}
            if len(dates)!=1:return out
            date=dates.pop();age=(now.astimezone(precision.HK).date()-date).days
            out.update(date_precision="calendar_label_only",date_basis="observed_listing_card_label",declared_calendar_date=date.isoformat(),
              lane="contextual_discovery" if 0<=age<=6 else "held")
    except (ValueError,TypeError):pass
    return out
def layout(raw,now):
    p=Cards();p.feed(base.decode(raw));p.close()
    base.require(not p.directive,"html_directive")
    base.require(p.roots==1 and bool(p.cards),"observed_layout_missing")
    c=Counter(cards=len(p.cards));by={};conflicts=set()
    ids=Counter(x["id"] for x in p.cards)
    sponsor_links={urljoin(ENDPOINT,t["href"]) for x in p.cards if x["sponsored"] for t in x["titles"] if old.scoped(urljoin(ENDPOINT,t["href"]),ROUTE)}
    for x in p.cards:
        if x["sponsored"]:c["sponsored_excluded"]+=1;continue
        if x["invalid"] or ids[x["id"]]!=1 or len(x["titles"])!=1 or len(x["categories"])!=1:
            c["ambiguous_card"]+=1;continue
        t=x["titles"][0]
        link=urljoin(ENDPOINT,t["href"])
        if link in sponsor_links:c["sponsored_duplicate_excluded"]+=1;continue
        if urljoin(ENDPOINT,x["categories"][0])!=ENDPOINT or not old.scoped(link,ROUTE) or not t["heading"] or not t["text"]:
            c["invalid_link_or_title"]+=1;continue
        date=candidate_date(x["times"],now)
        if link in by:
            c["duplicate_url"]+=1
            if by[link]!=date:conflicts.add(link)
        else:by[link]=date
    c["conflicting_urls"]=len(conflicts)
    rows=[]
    for link,ev in by.items():
        if link in conflicts:continue
        rows.append(dict(route_id=RID,link=link,role_hint=ROLE,coverage_hint="fashion_candidate",
            sponsorship_status="no_observed_sponsor_marker_not_independently_verified",**ev,
            **{k:v for k,v in FLAGS.items() if k not in ev},reviewed_category_tags=None))
    c.update({"precision_"+k:v for k,v in Counter(r["date_precision"] for r in rows).items()})
    c.update({"display_"+k:v for k,v in Counter(r["display_window"] for r in rows if r["display_window"]).items()})
    c.update(unique_scoped_links=len(by),retained=min(len(rows),base.CAP),cap_excluded=max(0,len(rows)-base.CAP))
    return rows[:base.CAP],dict(c)
def compare(raw,now):
    rows,counts=layout(raw,now)
    try:prior,pc=old.parse(raw,ROUTE,now)
    except base.Hold as e:prior=[];pc={"held":str(e)}
    a={x["link"] for x in prior};b={x["link"] for x in rows}
    return rows,counts,dict(previous_retained=len(a),previous_counts=pc,matched=len(a&b),old_only=len(a-b),new_only=len(b-a))
def observe(get,now,run,head):
    start=now();r=dict(route_id=RID,robots_requests=1,listing_requests=0,status="held_robots",retained=0);rows=[];phase="robots"
    try:
        try:
            allowed=base.robot_policy(get(ROBOTS),ENDPOINT,False)
            r["robots_status"]="allowed" if allowed else "disallowed"
        except HTTPError as exc:
            if exc.code!=404:raise
            allowed=True;r["robots_status"]="not_found_404"
        if allowed:
            phase="listing";r["listing_requests"]=1;raw=get(ENDPOINT)
            rows,counts,comparison=compare(raw,start)
            r.update(status="parsed",counts=counts,comparison=comparison,retained=len(rows),response_bytes=len(raw))
    except HTTPError as e:r.update(status="http_error",phase=phase,http_status=e.code)
    except (URLError,TimeoutError,OSError):r.update(status="network_failure",phase=phase)
    except (base.Hold,UnicodeError,ValueError,RecursionError) as e:r.update(status="held",phase=phase,reason=str(e) if isinstance(e,base.Hold) else "decode_or_parse_error")
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),routes=[r],
           requests=1+r["listing_requests"],retained=len(rows),distinct_urls=len({x["link"] for x in rows}),
           lane_counts={k:sum(x["lane"]==k for x in rows) for k in old.LANES},source_ready=0,
           article_requests=0,media_requests=0,model_calls=0,publication_authorized=False,rank_authorized=False,registry_adopted=False)
    return s,rows
def write(out,s,rows):
    out.mkdir(mode=0o700)
    files={"summary.json":base.json_bytes(s),"private-leads.json":base.json_bytes(rows)}
    files["manifest.json"]=base.json_bytes(dict(version=VERSION,run_id=s["run_id"],head_sha=s["head_sha"],files={k:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for k,b in files.items()}))
    for n,b in files.items():
        with (out/n).open("xb") as f:f.write(b)
def verify(out):
    m=json.loads((out/"manifest.json").read_bytes())
    base.require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-leads.json"},"manifest")
    for n,c in m["files"].items():
        b=(out/n).read_bytes();base.require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"manifest_hash")
    s=json.loads((out/"summary.json").read_bytes());r=json.loads((out/"private-leads.json").read_bytes())
    base.require(s["version"]==VERSION and (m["run_id"],m["head_sha"])==(s["run_id"],s["head_sha"]) and s["retained"]==len(r)<=30 and s["requests"] in (1,2),"manifest_census")
    base.require(s["lane_counts"]["fresh_news"]==0 and sum(s["lane_counts"].values())==len(r) and all(all(x.get(k)==v for k,v in FLAGS.items()) for x in r),"no_promotion")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    base.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,r=observe(base.fetch,lambda:dt.datetime.now(base.UTC),run,head)
    os.umask(0o077);write(a.output,s,r);verify(a.output);print(base.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
