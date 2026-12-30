"""V60.6 observed layout metadata adapter and same-response comparison."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin,urlsplit
import test_specialist_discovery as base
import test_specialist_date_feeds as old

VERSION="60.6"
ROUTES=(old.ROUTES[3],old.ROUTES[4])
HK=dt.timezone(dt.timedelta(hours=8))
K_ROOT={"post56","post","type-post","status-publish","category-k-hip-hop"}
K_H={"title56","component56"}
K_META={"meta56","component56"}
K_DATE={"meta56__item","meta56__date"}
S_ROOT="PostCard_left__N7nXY"
S_TITLE="PostCard_titleLink__xUJeU"
S_DATE="PostCard_dateWrapper__x37g9"
HIDDEN={"nav","aside","footer","header","script","style","noscript","form","button","iframe"}
def absolute_date(value):
    # Browser observed full English calendar labels only. No timezone or midnight inference.
    value=" ".join(value.split())
    if not re.fullmatch(r"[A-Za-z]+ \d{1,2}, \d{4}",value):return None
    try:return dt.datetime.strptime(value,"%B %d, %Y").date()
    except ValueError:return None

class Cards(HTMLParser):
    def __init__(self,kind):
        super().__init__(convert_charrefs=True)
        self.kind=kind;self.stack=[];self.cards=[];self.directive=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);cls=set((a.get("class") or "").split())
        parent=self.stack[-1] if self.stack else None
        hidden=(parent["hidden"] if parent else False) or tag in HIDDEN or "hidden" in a or a.get("aria-hidden")=="true"
        main=(parent["main"] if parent else False) or tag=="main"
        card=parent["card"] if parent else None
        link=parent["link"] if parent else None
        date=parent["date"] if parent else None
        root=not hidden and ((self.kind=="thekmeal_hiphop" and tag=="article" and K_ROOT<=cls) or (self.kind=="stereogum_all" and main and tag=="div" and S_ROOT in cls))
        if root:
            nested=card is not None
            if nested:self.cards[card]["invalid"]=True
            card=len(self.cards);self.cards.append({"links":[],"dates":[],"invalid":nested})
            link=date=None
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot") and base.DIRECTIVE.search(a.get("content") or ""):self.directive=True
        if not hidden and card is not None:
            c=self.cards[card]
            headline=(tag=="a" and ((self.kind=="thekmeal_hiphop" and parent and parent["tag"]=="h2" and K_H<=parent["classes"]) or (self.kind=="stereogum_all" and S_TITLE in cls)))
            if headline:
                link=len(c["links"]);c["links"].append({"href":a.get("href",""),"text_present":False})
            elif tag=="a":link=None
            date_node=tag=="div" and ((self.kind=="thekmeal_hiphop" and K_DATE<=cls and parent and K_META<=parent["classes"]) or (self.kind=="stereogum_all" and S_DATE in cls))
            if date_node:
                date=len(c["dates"]);c["dates"].append([])
                if a.get("datetime") or a.get("itemprop") in ("dateModified","startDate","endDate") or cls&{"updated","modified"}:c["invalid"]=True
        if tag not in base.VOID:
            self.stack.append(dict(tag=tag,classes=cls,hidden=hidden,main=main,card=card,link=link,date=date))
        base.require(len(self.stack)<=500 and len(self.cards)<=1000,"layout_limit")
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in base.VOID:self.handle_endtag(tag)
    def handle_data(self,s):
        if not self.stack:return
        x=self.stack[-1]
        if x["hidden"] or x["card"] is None:return
        c=self.cards[x["card"]]
        if x["link"] is not None and s.strip():c["links"][x["link"]]["text_present"]=True
        if x["date"] is not None:
            pieces=c["dates"][x["date"]]
            if sum(map(len,pieces))+len(s)>100:c["invalid"]=True
            else:pieces.append(s)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]["tag"]==tag:del self.stack[i:];break

def layout(raw,route,now):
    rid,endpoint,_,role,hint,_=route
    p=Cards(rid);p.feed(base.decode(raw));p.close()
    base.require(not p.directive,"html_directive")
    base.require(bool(p.cards),"observed_layout_missing")
    counts=Counter(cards=len(p.cards));by={};conflicts=set()
    today=now.astimezone(HK).date()
    for c in p.cards:
        if c["invalid"] or len(c["links"])!=1 or len(c["dates"])!=1:
            counts["ambiguous_card"]+=1;continue
        l=c["links"][0]
        link=old.scoped_link(urljoin(endpoint,l["href"]),route)
        if not link or not l["text_present"]:
            counts["invalid_link_or_title"]+=1;continue
        path=urlsplit(link).path
        if (rid=="stereogum_all" and not re.match(r"^/\d+/[^/]+/",path)) or (rid=="thekmeal_hiphop" and not re.fullmatch(r"/[^/]+/?",path)):
            counts["out_of_card_scope"]+=1;continue
        date=absolute_date("".join(c["dates"][0]))
        if date is None:
            counts["invalid_calendar_label"]+=1;continue
        if link in by:
            counts["duplicate_url"]+=1
            if by[link]!=date:conflicts.add(link)
        else:by[link]=date
    counts["conflicting_urls"]=len(conflicts)
    rows=[]
    for link,date in by.items():
        if link in conflicts:continue
        age=(today-date).days
        state="future_calendar_label" if age<0 else "recent_calendar_7d" if age<=6 else "older_calendar_label"
        counts[state]+=1
        rows.append(dict(route_id=rid,link=link,declared_calendar_date=date.isoformat(),date_basis="observed_listing_card_label",calendar_bucket=state,declared_date_utc=None,publication_time_verified=False,source_ready=False,role_hint=role,coverage_hint=hint))
    rows.sort(key=lambda x:x["declared_calendar_date"],reverse=True)
    counts.update(unique_scoped_links=len(by),valid_calendar_labels=len(rows),cap_excluded=max(0,len(rows)-base.CAP),retained=min(len(rows),base.CAP))
    return rows[:base.CAP],dict(counts)

def compare(raw,route,now):
    rows,c=layout(raw,route,now)
    try:previous,pc=old.parse(raw,route,now)
    except base.Hold as e:previous=[];pc={"held":str(e)}
    oldlinks={r["link"]:r for r in previous};newlinks={r["link"] for r in rows}
    comparison=dict(previous_retained=len(previous),previous_date_states=dict(Counter(r["date_state"] for r in previous)),matched_links=len(newlinks&set(oldlinks)),old_only=len(set(oldlinks)-newlinks),new_only=len(newlinks-set(oldlinks)),matched_previously_missing=sum(oldlinks[l]["date_state"]=="missing" for l in newlinks&set(oldlinks)),previous_counts=pc,comparison_scope="same response, capped link metadata; new calendar label is not a verified timestamp")
    return rows,c,comparison

def observe(get,now,run,head):
    started=now();reports=[];leads=[]
    for route in ROUTES:
        rid,endpoint,_,role,hint,_=route
        r=dict(route_id=rid,role_hint=role,coverage_hint=hint,robots_requests=1,listing_requests=0,status="held_robots",retained=0)
        phase="robots"
        try:
            try:
                allowed=base.robot_policy(get(urljoin(endpoint,"/robots.txt")),endpoint,False);r["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                if e.code!=404:raise
                allowed=True;r["robots_status"]="not_found_404"
            if allowed:
                phase="listing";r["listing_requests"]=1
                raw=get(endpoint);rows,c,comp=compare(raw,route,started);leads.extend(rows)
                r.update(status="parsed",counts=c,comparison=comp,retained=len(rows),response_bytes=len(raw))
        except HTTPError as e:r.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):r.update(status="network_failure",phase=phase)
        except (base.Hold,UnicodeError,ValueError,RecursionError) as e:r.update(status="held",phase=phase,reason=str(e) if isinstance(e,base.Hold) else "decode_or_parse_error")
        reports.append(r)
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=started.isoformat(),finished_at_utc=now().isoformat(),routes=reports,requests=sum(r["robots_requests"]+r["listing_requests"] for r in reports),retained=len(leads),distinct_urls=len({row["link"] for row in leads}),calendar_buckets=dict(Counter(row["calendar_bucket"] for row in leads)),source_ready=0,verified_timestamps=0,article_requests=0,media_requests=0,model_calls=0,raw_archived=False,publication_authorized=False)
    base.require(s["requests"]<=4 and len(leads)<=60,"census")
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
    base.require((s["run_id"],s["head_sha"])==(m["run_id"],m["head_sha"]) and s["retained"]==len(rows) and s["requests"]<=4,"manifest_census")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    base.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,rows=observe(base.fetch,lambda:dt.datetime.now(base.UTC),run,head)
    os.umask(0o077);write(a.output,s,rows);verify(a.output);print(base.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
