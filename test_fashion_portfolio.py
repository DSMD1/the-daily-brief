"""V60.8: new fashion channels; bounded metadata-only observation, no adoption."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
import test_specialist_discovery as base
import test_specialist_date_feeds as dated
import test_discovery_precision_lanes as precision

VERSION="60.8"
ROUTES=(
 ("vogue_fashion","https://www.vogue.com/fashion","fashion_creative_culture_editorial",r"/article/[a-z0-9-]+/?"),
 ("hypebeast_fashion","https://hypebeast.com/fashion","streetwear_design_editorial",r"/20[0-9]{2}/(?:0?[1-9]|1[0-2])/[a-z0-9-]+/?"),
 ("fashionlaw_fashion","https://www.thefashionlaw.com/retail/fashion-and-luxury/","fashion_business_legal_editorial",r"/[a-z0-9]+(?:-[a-z0-9]+){2,}/?"),
)
LANES=("fresh_news","contextual_discovery","unconfirmed","held")
def scoped(link,route):
    if not base.valid_link(link,route[1]):return False
    path=urlsplit(link).path
    return bool(re.fullmatch(route[3],path)) and path.rstrip("/") not in ("/about-us","/terms-of-use","/privacy-policy","/contact-us","/sign-up-now")
def one_evidence(raw,basis):
    x=dict(declared_date_utc=None,declared_calendar_date=None,date_basis=basis)
    if basis=="html_conflicting_date":x["historical_date_state"]="conflicting"
    elif raw:
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",raw):
                precision.cal(raw);x["declared_calendar_date"]=raw
            else:x["declared_date_utc"]=precision.ts(raw).isoformat()
        except (TypeError,ValueError):x["historical_date_state"]="invalid"
    return x
def parse(raw,route,now):
    rows,returned=dated.listing_rows(raw,route[1])
    by=defaultdict(list);counts=Counter()
    for u,title,value,basis in rows:
        if not title or not scoped(u,route):counts["out_of_scope"]+=1;continue
        by[u].append(one_evidence(value,basis))
    base.require(bool(by),"no_scoped_candidate_links")
    leads=[]
    for u,ev in by.items():
        # Preserve ambiguous duplicate dates, not an inferred URL/relative date.
        decision=precision.decide(ev,now)
        leads.append(dict(route_id=route[0],link=u,role_hint=route[2],coverage_hint="fashion_candidate",
            date_observations=ev,**decision,**precision.FLAGS,reviewed_category_tags=None))
    leads.sort(key=lambda r:LANES.index(r["lane"]))
    counts.update(returned_rows=returned,unique_scoped_links=len(leads),duplicate_observations=sum(len(ev)-1 for ev in by.values()),
        cap_excluded=max(0,len(leads)-base.CAP),retained=min(base.CAP,len(leads)))
    counts.update({"all_"+k:v for k,v in Counter(r["lane"] for r in leads).items()})
    return leads[:base.CAP],dict(counts)
def observe(get,now,run,head):
    start=now();reports=[];leads=[]
    for route in ROUTES:
        rid,url,role,_=route
        report=dict(route_id=rid,role_hint=role,robots_requests=1,listing_requests=0,status="held_robots",retained=0)
        phase="robots"
        try:
            try:
                allowed=base.robot_policy(get(urljoin(url,"/robots.txt")),url,False)
                report["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                if e.code!=404:raise
                allowed=True;report["robots_status"]="not_found_404"
            if allowed:
                phase="listing";report["listing_requests"]=1
                raw=get(url);rows,counts=parse(raw,route,start)
                leads.extend(rows);report.update(status="parsed",counts=counts,retained=len(rows),response_bytes=len(raw))
        except HTTPError as e:report.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):report.update(status="network_failure",phase=phase)
        except (base.Hold,UnicodeError,ValueError,RecursionError) as e:report.update(status="held",phase=phase,reason=str(e) if isinstance(e,base.Hold) else "decode_or_parse_error")
        reports.append(report)
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
           routes=reports,requests=sum(r["robots_requests"]+r["listing_requests"] for r in reports),
           retained=len(leads),distinct_urls=len({r["link"] for r in leads}),
           lane_counts={k:sum(r["lane"]==k for r in leads) for k in LANES},
           source_ready=0,article_requests=0,media_requests=0,model_calls=0,publication_authorized=False,
           rank_authorized=False,independent_origins_verified=False,registry_adopted=False)
    base.require(s["requests"]<=6 and len(leads)<=3*base.CAP,"census")
    return s,leads
def write(out,s,rows):
    out.mkdir(mode=0o700)
    files={"summary.json":base.json_bytes(s),"private-leads.json":base.json_bytes(rows)}
    files["manifest.json"]=base.json_bytes(dict(version=VERSION,run_id=s["run_id"],head_sha=s["head_sha"],
      files={k:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for k,b in files.items()}))
    for n,b in files.items():
        with (out/n).open("xb") as f:f.write(b)
def verify(out):
    m=json.loads((out/"manifest.json").read_bytes())
    base.require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-leads.json"},"manifest")
    for n,c in m["files"].items():
        b=(out/n).read_bytes();base.require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"manifest_hash")
    s=json.loads((out/"summary.json").read_bytes());r=json.loads((out/"private-leads.json").read_bytes())
    base.require(s["version"]==VERSION and (m["run_id"],m["head_sha"])==(s["run_id"],s["head_sha"]) and s["retained"]==len(r)<=90 and s["requests"]<=6,"manifest_census")
    base.require(sum(s["lane_counts"].values())==len(r) and all(not x["source_ready"] and not x["publication_authorized"] for x in r),"no_promotion")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    base.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,rows=observe(base.fetch,lambda:dt.datetime.now(base.UTC),run,head)
    os.umask(0o077);write(a.output,s,rows);verify(a.output);print(base.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
