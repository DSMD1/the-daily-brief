"""V60.7 offline discovery-lane shadow: exact acquisition lineage, temporal precision only."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit
import test_specialist_discovery as v604
import test_specialist_date_feeds as v605
import test_specialist_layout_dates as v606

VERSION="60.7"
UTC=dt.timezone.utc
HK=dt.timezone(dt.timedelta(hours=8))
FLAGS=dict(source_ready=False,publication_time_verified=False,event_identity_verified=False,
           independent_origins_verified=False,writer_authorized=False,rank_authorized=False,publication_authorized=False)
PINNED={
 "60.4":("52712565924","ed1a7f7b958adbc5bc60414dd593617754dfa8a2","60f7fdfbc235a106b725855b108dcea8c75e6971","92ee5cfc0f3bb9fcee0e5c48cb4e60866bbfc0eb","d346607cc7d69597fdf9254565bfbc145f77b596",48,11),
 "60.5":("52716765306","e9350389bbb980d24ca1b8231ce464d2e749baa7","b920049e8f88a093d093209381c99b24c388f28b","e62bfb6442561f96ce01f0216177294e7f9631c0","9f027e28c82f9b7f7229a8c6814c46bd37a59aae",35,9),
 "60.6":("52719413016","bd38fbbe74fe6d3ff3b8acea8a50801758bb197e","2cf538011719724a8ee11ff064fc41a9b528429b","3ea2dbed73e0466ff93aef06ea83ae231c2891d1","ac1b6fcb7b7d7d0ac4972bae2046fc77dc45fb88",27,4),
}
ROUTES={v:{r[0]:r for r in rs} for v,rs in [("60.4",v604.ROUTES),("60.5",v605.ROUTES),("60.6",v606.ROUTES)]}
AS_OF="2026-12-30T09:16:50.115583+00:00"
STAMP_BASES={"rss_pubDate","atom_published","html_declared_publication","v604_declared_publication"}
CAL_BASES={"rss_pubDate","atom_published","html_declared_publication","observed_listing_card_label"}
def require(v,why):
    if not v:raise ValueError(why)
def blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def ts(value):
    require(isinstance(value,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})",value),"timezone timestamp")
    require(not value.endswith("-00:00"),"unknown timezone")
    t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    require(t.tzinfo is not None,"timezone")
    return t.astimezone(UTC)
def cal(value):
    require(isinstance(value,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",value),"calendar date")
    return dt.date.fromisoformat(value)
def exact_url(u):
    require(isinstance(u,str) and u and len(u)<=2048 and not any(c.isspace() for c in u),"URL")
    x=urlsplit(u)
    require(x.scheme=="https" and x.hostname and not x.username and not x.password,"URL")
    return u
def route_key(endpoint):return "candidate:"+hashlib.sha256(exact_url(endpoint).encode()).hexdigest()
def gather(root,version):
    run,head,sh,lh,mh,n,requests=PINNED[version];p=Path(root)/version
    raw={f:(p/f).read_bytes() for f in ("summary.json","private-leads.json","manifest.json")}
    require([blob(raw[f]) for f in ("summary.json","private-leads.json","manifest.json")]==[sh,lh,mh],"archive blob drift")
    s=json.loads(raw["summary.json"]);m=json.loads(raw["manifest.json"]);rows=json.loads(raw["private-leads.json"])
    require(m["version"]==s["version"]==version and m["run_id"]==s["run_id"]==run and m["head_sha"]==s["head_sha"]==head,"archive binding")
    require(set(m["files"])=={"summary.json","private-leads.json"},"manifest files")
    for f,c in m["files"].items():require(c==dict(bytes=len(raw[f]),sha256=hashlib.sha256(raw[f]).hexdigest()),"manifest hash")
    require(s["retained"]==len(rows)==n and s["requests"]==requests and s["source_ready"]==0 and not s["publication_authorized"],"archive census")
    require(s["article_requests"]==s["media_requests"]==s["model_calls"]==0,"historical calls")
    reports={r["route_id"]:r for r in s["routes"]}
    require(set(reports)==set(ROUTES[version]) and len(reports)==len(s["routes"]),"route reports")
    require(sum(r["retained"] for r in reports.values())==n and sum(r["robots_requests"]+r["listing_requests"] for r in reports.values())==requests,"route census")
    started=ts(s["started_at_utc"]);require(started<=ts(AS_OF),"observation after replay anchor")
    per=Counter();out=[]
    for position,row in enumerate(rows,1):
        rid=row["route_id"];require(rid in reports and reports[rid]["status"]=="parsed","route not parsed")
        route=ROUTES[version][rid]
        require(row["role_hint"]==route[3] and row["coverage_hint"]==route[4] and row["source_ready"] is False and row["publication_time_verified"] is False,"lead binding")
        u=exact_url(row["link"])
        if version=="60.4":require(v604.valid_link(u,route[1])==u,"scoped link")
        else:require(v605.scoped_link(u,route)==u,"scoped link")
        per[rid]+=1
        basis=row.get("date_basis")
        if version=="60.4" and row.get("declared_date_utc") is not None:basis="v604_declared_publication"
        out.append(dict(observation_id=f"{run}:{position}",version=version,run_id=run,head_sha=head,observed_at_utc=s["started_at_utc"],route_id=rid,route_key=route_key(route[1]),endpoint=route[1],link=u,role_hint=route[3],coverage_hint=route[4],date_basis=basis,declared_date_utc=row.get("declared_date_utc"),declared_calendar_date=row.get("declared_calendar_date"),historical_date_state=row.get("date_state",row.get("calendar_bucket")),archive_leads_blob=lh))
    require(all(per[r]==reports[r]["retained"] for r in reports),"per route census")
    require(len({x["link"] for x in out})==n,"prior exact unique census")
    return out

def evidence(x):
    stamp=x.get("declared_date_utc");date=x.get("declared_calendar_date");basis=x.get("date_basis")
    # Timestamp-only or date-only declaration; unknown historical observations remain intact.
    if stamp is not None and date is not None:return "invalid",None
    try:
        if stamp is not None:
            return ("timestamp",ts(stamp)) if basis in STAMP_BASES else ("invalid",None)
        if date is not None:
            return ("calendar",cal(date)) if basis in CAL_BASES else ("invalid",None)
    except (ValueError,TypeError):return "invalid",None
    if x.get("historical_date_state") in ("conflicting","invalid","invalid_or_unzoned"):return "invalid",None
    return "unknown",None

def decide(observations,as_of):
    timestamps=set();dates=set();invalid=0;unknown=0
    for x in observations:
        typ,val=evidence(x)
        if typ=="timestamp":timestamps.add(val)
        elif typ=="calendar":dates.add(val)
        elif typ=="invalid":invalid+=1
        else:unknown+=1
    precision="unknown";value=None;lane="unconfirmed";reason="no_usable_date_declaration"
    if invalid:
        lane="unconfirmed";reason="invalid_or_ambiguous_declaration"
    elif len(timestamps)>1 or len(dates)>1:
        lane="unconfirmed";reason="conflicting_declarations"
    elif timestamps:
        t=next(iter(timestamps));precision="zoned_declared";value=t.isoformat()
        # A calendar-only label has unknown timezone. Different UTC calendar date is not proof of contradiction;
        # require review rather than silently override. Same day is compatible but not corroboration.
        if dates and next(iter(dates))!=t.date():
            lane="unconfirmed";reason="mixed_precision_reconciliation_required"
        else:
            age=as_of-t
            if age < -dt.timedelta(hours=1):lane="held";reason="future_timestamp"
            elif age<=dt.timedelta(hours=36):lane="fresh_news";reason="declared_zoned_timestamp_36h"
            elif age<=dt.timedelta(days=7):lane="contextual_discovery";reason="declared_zoned_timestamp_rolling_7d"
            else:lane="held";reason="older_timestamp"
    elif dates:
        date=next(iter(dates));precision="calendar_label_only";value=date.isoformat()
        age=(as_of.astimezone(HK).date()-date).days
        if age<0:lane="held";reason="future_calendar_label"
        elif age<=6:lane="contextual_discovery";reason="calendar_label_today_previous_6"
        else:lane="held";reason="older_calendar_label"
    return dict(lane=lane,reason=reason,date_precision=precision,date_value=value,
                timestamp_declarations=len(timestamps),calendar_declarations=len(dates),
                unknown_observations=unknown,invalid_observations=invalid)

def project(observations,as_of):
    require(as_of.tzinfo is not None,"replay anchor")
    seen=set();groups={}
    for x in observations:
        require(x["observation_id"] not in seen,"duplicate observation")
        require(ts(x["observed_at_utc"])<=as_of,"future observation")
        require(x["route_key"]==route_key(x["endpoint"]),"route key binding")
        u=exact_url(x["link"]);seen.add(x["observation_id"])
        groups.setdefault(u,[]).append(x)
    results=[]
    for u,obs in groups.items():
        results.append(dict(link=u,observations=obs,route_keys=sorted({x["route_key"] for x in obs}),
                            **decide(obs,as_of),reviewed_category_tags=None,editorial_review_required=True,**FLAGS))
    return results

def replay(root):
    observations=[x for v in PINNED for x in gather(root,v)]
    results=project(observations,ts(AS_OF))
    counts=Counter(r["lane"] for r in results)
    reasons=Counter(r["reason"] for r in results)
    # All actual observed calendar evidence is from 60.6; never call it fresh.
    require(len(observations)==110 and len(results)==80,"combined census")
    require(sum(len(r["observations"]) for r in results)==110,"preserved lineage")
    require(counts=={"contextual_discovery":15,"held":12,"unconfirmed":53},"actual lane census")
    require(sum(len(r["route_keys"])>1 for r in results)==3,"multi-route census")
    require(sum(r["date_precision"]=="calendar_label_only" for r in results)==27,"date precision census")
    require(all(not r["source_ready"] and not r["publication_authorized"] for r in results),"no promotion")
    summary=dict(version=VERSION,as_of_utc=AS_OF,observations=len(observations),exact_url_groups=len(results),
        routes=len({o["route_key"] for o in observations}),multi_route_groups=sum(len(r["route_keys"])>1 for r in results),
        lane_counts={k:counts.get(k,0) for k in ("fresh_news","contextual_discovery","unconfirmed","held")},
        reasons=dict(reasons),calendar_label_groups=27,source_ready=0,reviewed_categories=0,
        source_requests=0,model_calls=0,registry_adopted=False,publication_authorized=False,rank_authorized=False,
        cohort_scope="three archived specialist snapshots, same exact URL membership; not events or independent origins",historical_run_ids=[PINNED[v][0] for v in PINNED])
    return summary,results
def main():
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    s,r=replay(a.input);os.umask(0o077);a.output.mkdir(mode=0o700)
    files={"summary.json":v604.json_bytes(s),"private-groups.json":v604.json_bytes(r)}
    files["manifest.json"]=v604.json_bytes(dict(version=VERSION,files={k:dict(bytes=len(v),sha256=hashlib.sha256(v).hexdigest()) for k,v in files.items()},publication_authorized=False))
    for n,b in files.items():
        with (a.output/n).open("xb") as f:f.write(b)
    print(v604.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
