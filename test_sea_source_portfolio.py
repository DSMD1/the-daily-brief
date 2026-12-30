"""V60.12 bounded publisher-declared SEA RSS pilot; metadata only."""
import argparse, datetime as dt, hashlib, json, os
from collections import Counter, defaultdict
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
import test_specialist_discovery as base
import test_specialist_date_feeds as dated
import test_discovery_precision_lanes as precision
from test_fashion_portfolio import one_evidence, LANES

VERSION="60.12"
# Geography and role are acquisition hints, never reviewed article tags.
ROUTES=(
 ("malaymail_malaysia","https://www.malaymail.com/feed/rss/malaysia","rss","local_newsroom","Malaysia",("www.malaymail.com",)),
 ("vietnamnews_society","https://vietnamnews.vn/rss/society.rss","rss","national_news_agency_publication","Vietnam",("vietnamnews.vn",)),
 ("sfa_newsroom","https://www.sfa.gov.sg/rss/newsroom","rss","official_agency_first_party","Singapore",("www.sfa.gov.sg",)),
)
FLAGS=dict(precision.FLAGS,registry_adopted=False)
def parse(raw,route,now):
    rows,returned=dated.feed_rows(raw)
    by=defaultdict(list);counts=Counter()
    for link,title,date,basis in rows:
        if not title or not dated.scoped_link(link,route):
            counts["invalid_or_out_of_scope"]+=1;continue
        by[link].append(one_evidence(date,basis))
    if returned:base.require(bool(by),"no_scoped_candidate_links")
    leads=[]
    for link,ev in by.items():
        leads.append(dict(route_id=route[0],route_key=precision.route_key(route[1]),link=link,
            role_hint=route[3],geography_hint=route[4],reviewed_category_tags=None,reviewed_geography_tags=None,
            date_observations=ev,**precision.decide(ev,now),**FLAGS))
    leads.sort(key=lambda x:LANES.index(x["lane"]))
    counts.update(returned_rows=returned,unique_scoped_links=len(leads),
        duplicate_observations=sum(len(x)-1 for x in by.values()),cap_excluded=max(0,len(leads)-base.CAP),
        retained=min(base.CAP,len(leads)))
    counts.update({"all_"+k:v for k,v in Counter(x["lane"] for x in leads).items()})
    return leads[:base.CAP],dict(counts)
def observe(get,now,run,head):
    start=now();reports=[];leads=[]
    for route in ROUTES:
        rid,url,_,role,geo,_=route
        r=dict(route_id=rid,role_hint=role,geography_hint=geo,robots_requests=1,listing_requests=0,status="held_robots",retained=0)
        phase="robots"
        try:
            try:
                allowed=base.robot_policy(get(urljoin(url,"/robots.txt")),url,False)
                r["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                if e.code!=404:raise
                allowed=True;r["robots_status"]="not_found_404"
            if allowed:
                phase="feed";r["listing_requests"]=1;raw=get(url)
                rows,counts=parse(raw,route,start)
                leads.extend(rows);r.update(status="parsed",retained=len(rows),counts=counts,response_bytes=len(raw))
        except HTTPError as e:r.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):r.update(status="network_failure",phase=phase)
        except (base.Hold,UnicodeError,ValueError,RecursionError) as e:r.update(status="held",phase=phase,reason=str(e) if isinstance(e,base.Hold) else "decode_or_parse_error")
        reports.append(r)
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
        routes=reports,requests=sum(r["robots_requests"]+r["listing_requests"] for r in reports),retained=len(leads),
        distinct_urls=len({x["link"] for x in leads}),lane_counts={k:sum(x["lane"]==k for x in leads) for k in LANES},
        source_ready=0,article_requests=0,media_requests=0,model_calls=0,publication_authorized=False,
        rank_authorized=False,registry_adopted=False,independent_origins_verified=False)
    base.require(s["requests"]<=6 and len(leads)<=90,"census")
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
    for n,c in m["files"].items():
        b=(out/n).read_bytes();base.require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"manifest_hash")
    s=json.loads((out/"summary.json").read_bytes());rows=json.loads((out/"private-leads.json").read_bytes())
    base.require(s["version"]==VERSION and (s["run_id"],s["head_sha"])==(m["run_id"],m["head_sha"]),"manifest_binding")
    base.require(s["retained"]==len(rows)<=90 and s["distinct_urls"]==len({x["link"] for x in rows}) and 3<=s["requests"]<=6,"census")
    base.require(all(s[k]==0 for k in ("source_ready","article_requests","media_requests","model_calls")) and all(s[k] is False for k in ("publication_authorized","rank_authorized","registry_adopted","independent_origins_verified")),"summary_flags")
    routes={r[0]:r for r in ROUTES}
    base.require(len(s["routes"])==len(routes) and {r["route_id"] for r in s["routes"]}==set(routes),"route_census")
    base.require(s["requests"]==sum(r["robots_requests"]+r["listing_requests"] for r in s["routes"]) and all(r["robots_requests"]==1 and r["listing_requests"] in (0,1) and r["retained"]==sum(x["route_id"]==r["route_id"] for x in rows)<=30 for r in s["routes"]),"request_census")
    base.require(s["lane_counts"]=={k:sum(x["lane"]==k for x in rows) for k in LANES} and sum(s["lane_counts"].values())==len(rows),"lanes")
    for x in rows:
        r=routes[x["route_id"]]
        base.require(dated.scoped_link(x["link"],r)==x["link"] and x["role_hint"]==r[3] and x["geography_hint"]==r[4] and x["route_key"]==precision.route_key(r[1]),"route_binding")
        base.require(all(x.get(k) is v for k,v in FLAGS.items()) and x["reviewed_category_tags"] is None and x["reviewed_geography_tags"] is None,"no_promotion")
        decision=precision.decide(x["date_observations"],precision.ts(s["started_at_utc"]))
        base.require(all(x[k]==v for k,v in decision.items()),"lane_replay")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    base.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,r=observe(base.fetch,lambda:dt.datetime.now(base.UTC),run,head)
    os.umask(0o077);write(a.output,s,r);verify(a.output);print(base.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
