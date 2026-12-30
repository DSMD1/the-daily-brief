"""V60.13 offline qualification census. Historical observations, not production admission."""
import argparse, hashlib, json, re
from collections import Counter, defaultdict
from pathlib import Path
import test_collection_baseline_audit as baseline
import test_specialist_discovery as v604
import test_specialist_date_feeds as v605
import test_specialist_layout_dates as v606
import test_fashion_portfolio as v608
import test_hypebeast_layout as v6011
import test_sea_source_portfolio as v6012

PINS={
 "60.4":("52712565924","60f7fdfbc235a106b725855b108dcea8c75e6971","d346607cc7d69597fdf9254565bfbc145f77b596"),
 "60.5":("52716765306","b920049e8f88a093d093209381c99b24c388f28b","9f027e28c82f9b7f7229a8c6814c46bd37a59aae"),
 "60.6":("52719413016","2cf538011719724a8ee11ff064fc41a9b528429b","ac1b6fcb7b7d7d0ac4972bae2046fc77dc45fb88"),
 "60.8":("52724708891","62762c6d5dd68a86a359f77cd10395ae37c8dfbc","24072d2b982ec68d0f6b074f58ff3c52df6ea359"),
 "60.11":("52730972317","f48574d4651f65004be5594265d7c701224b1357","8c19e9c11937a64fbde3037093ee75357a778657"),
 "60.12":("52733260976","912f9b955582845af6d7559baff7051af432ee25","ad80aff89561fb003a6bd955c26fdc9a56d3d43a"),
}
ROUTES={v:{r[0]:r[1] for r in rs} for v,rs in [
 ("60.4",v604.ROUTES),("60.5",v605.ROUTES),("60.6",v606.ROUTES),("60.8",v608.ROUTES),
 ("60.11",(v6011.ROUTE,)),("60.12",v6012.ROUTES)]}
LANES=("fresh_candidate","context_candidate","unknown","outside_window")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def checked(folder,name,run,summary_pin,manifest_pin):
    b=(folder/name).read_bytes();mraw=(folder/"manifest.json").read_bytes()
    require(baseline.git_blob(mraw)==manifest_pin and baseline.git_blob(b)==summary_pin,"archive pin")
    m=json.loads(mraw);s=json.loads(b)
    require(str(m["run_id"])==run and str(s.get("run_id",run))==run,"run binding")
    if "head_sha" in s:require(s["head_sha"]==m["head_sha"],"head binding")
    require(m["files"][name]=={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()},"summary hash")
    return s,m
def member(folder,name,m):
    b=(folder/name).read_bytes()
    require(m["files"][name]=={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()},"member hash")
    return json.loads(b)
def lanes_for(v,r):
    c=r.get("counts",{});n=r["retained"];d=dict.fromkeys(LANES,0)
    if v in ("60.4","60.5"):
        require(c.get("date_missing",0)==n,"unexpected historic date states")
        d["unknown"]=n
    elif v=="60.6":
        d["context_candidate"]=c.get("recent_calendar_7d",0);d["outside_window"]=c.get("older_calendar_label",0)
    elif v=="60.11":
        d["context_candidate"]=c.get("precision_calendar_label_only",0)
        d["unknown"]=c.get("precision_zoned_display_time",0)
    elif v=="60.12":
        require(c.get("all_unconfirmed",0)>=n,"unexpected historic date states")
        d["unknown"]=n
    else:require(n==0,"unexpected historical yield")
    require(sum(d.values())==n,"lane census")
    return d
def action(o):
    # No scalar score and no automatic promotion. An unsuccessful observation is not permanent disqualification.
    if o["collection"]=="held":return "park_until_new_evidence"
    if o["collection"]=="parsed_empty":return "monitor_only"
    if o["dates"]["fresh_candidate"]+o["dates"]["context_candidate"]>0:return "candidate_editorial_review"
    return "candidate_metadata_only"
def observation(v,s,r):
    n=r["retained"]
    require(isinstance(n,int) and 0<=n<=30,"retained limit")
    collection=("parsed_nonempty" if n else "parsed_empty") if r["status"] in ("parsed","parsed_empty") else "held"
    require(collection!="held" or n==0,"held retained")
    access=("allowed_at_observation" if r.get("robots_status")=="allowed" else
        "robots_not_found_at_observation" if r.get("robots_status")=="not_found_404" else
        "not_admitted" if r.get("listing_requests")==0 else "unknown")
    o=dict(version=v,run_id=s["run_id"],route_id=r["route_id"],role_hint=r.get("role_hint",v6011.ROLE if v=="60.11" else None),
        coverage_hint=r.get("coverage_hint",r.get("geography_hint","fashion_candidate" if v in ("60.8","60.11") else None)),
        access=access,collection=collection,status=r["status"],reason=r.get("reason"),phase=r.get("phase"),
        http_status=r.get("http_status"),retained=n,dates=lanes_for(v,r),
        publication_time_verified=False,editorial_value="not_assessed",source_ready=False)
    o["research_disposition"]=action(o);return o
def specialist(root):
    dossiers=defaultdict(list);run_census=[]
    for v,(run,sp,mp) in PINS.items():
        s,_=checked(root/v,"summary.json",run,sp,mp)
        require(s["version"]==v and all(s[k]==0 for k in ("article_requests","media_requests","model_calls","source_ready")) and s["publication_authorized"] is False,"pilot authorization")
        require(len(s["routes"])==len(ROUTES[v]) and {r["route_id"] for r in s["routes"]}==set(ROUTES[v]),"route census")
        require(s["retained"]==sum(r["retained"] for r in s["routes"]) and s["requests"]==sum(r["robots_requests"]+r["listing_requests"] for r in s["routes"]),"pilot census")
        for r in s["routes"]:
            o=observation(v,s,r);dossiers[ROUTES[v][r["route_id"]]].append(o)
        run_census.append(dict(version=v,run_id=run,route_observations=len(s["routes"]),retained=s["retained"],requests=s["requests"],summary_blob=sp,manifest_blob=mp))
    # Latest observation shown distinctly, history never overwritten; not independent events.
    rows=[dict(endpoint=k,observations=hist,latest=hist[-1],historically_parsed=any(x["collection"]!="held" for x in hist),enabled=False) for k,hist in sorted(dossiers.items())]
    allobs=[x for r in rows for x in r["observations"]]
    return dict(runs=run_census,endpoint_count=len(rows),route_observations=len(allobs),historically_parsed_endpoints=sum(r["historically_parsed"] for r in rows),
        latest_dispositions=dict(Counter(r["latest"]["research_disposition"] for r in rows)),
        retained_observations=sum(x["retained"] for x in allobs),date_observation_counts={k:sum(x["dates"][k] for x in allobs) for k in LANES},dossiers=rows)
def ordinary(root):
    # Re-verify raw/log manifests, but publish only source-label/category aggregate; no endpoint guess.
    r=baseline.run(root);d=defaultdict(lambda:dict(retained_observations=0,runs_with_retained=0))
    for run in r["runs"]:
        for label,n in run["direct_source_labels"].items():
            d[label]["retained_observations"]+=n;d[label]["runs_with_retained"]+=bool(n)
    require(sum(x["retained_observations"] for x in d.values())==r["total_rows"]-r["total_google"],"ordinary census")
    failures=Counter()
    for folder,(run,pin) in baseline.PINS.items():
        _,log=baseline.read_input(root/folder/"actual",run,pin)
        for label,source in re.findall(r"^WARNING ([^\n]+?) / ([^:\n]+):",log,re.M):failures[(label,source)]+=1
    require(sum(failures.values())==sum(s["failed_routes"] for s in r["runs"]),"failure census")
    return dict(scope="publisher labels, not exact acquisition routes; legacy collector filters, not verified dates",runs=len(r["runs"]),retained_observations=r["total_rows"],google_observations=r["total_google"],direct_observations=r["total_rows"]-r["total_google"],
        publishers=dict(sorted(d.items())),failure_labels=[dict(collection_label=a,publisher=b,observations=n) for (a,b),n in sorted(failures.items())],first_collection_labels=r["first_collection_labels"])
def expansion(folder,body_folder):
    s,m=checked(folder,"fresh-summary.json","50442304207","9ab3a20e8c12908dbc540b9793f6b56cd9fedab4","db4cba7887407d8083259df98cf7851b7ed9700c")
    a=member(body_folder,"fresh-acquisition.json",m)
    require(len(a["rows"])==s["observed_candidates"] and Counter(x["status"] for x in a["rows"])==s["status_counts"],"body status census")
    counts=defaultdict(Counter)
    for x in a["rows"]:
        require(x["source_evidence_authorized"] is False and x["publication_authorized"] is False,"historical body flags")
        counts[x["article"]["source"]][x["status"]]+=1
    return dict(run_id=m["run_id"],scope="historical matched metadata sidecar; body outcomes selected sample separate from endpoints",
        sidecar_feeds=[{k:x[k] for k in ("publisher","feed","status","accepted","http_status") if k in x} for x in s["sidecar_feeds"]],
        baseline_direct=s["comparison"]["baseline"]["direct_pool"],expanded_direct=s["comparison"]["expanded"]["direct_pool"],
        added_direct=s["comparison"]["added_direct_urls"],new_group_signatures=s["comparison"]["new_group_signatures"],
        selected_body_statuses={k:dict(v) for k,v in sorted(counts.items())},publication_authorized=False)
def previous_portfolio(folder):
    s,m=checked(folder,"discovery-summary.json","52476573127","4b0f0a1468ec5c45a67f03c8fae4e08fd495b62a","6434c2ac34a46eda84298f162c0972053f4fefa6")
    p=member(folder,"discovery-private.json",m);rows=p["leads"]
    require(s["retained"]==len(rows)==len({x["link"] for x in rows}) and Counter(x["age_bucket"] for x in rows)==s["retained_by_age_bucket"],"portfolio census")
    out=[]
    for c in s["channels"]:
        leads=[x for x in rows if x["channel"]==c["channel"]]
        require(len(leads)==c["retained"] and all(x["publication_time_verified"] is False and x["original_text_ready"] is False for x in leads),"portfolio channel flags")
        dates=dict.fromkeys(LANES,0)
        for x in leads:
            dates["fresh_candidate" if x["age_bucket"]=="within_36h_declared_only" else "context_candidate" if x["age_bucket"]=="over_36h_within_7d_declared_only" else "unknown"]+=1
        o=dict(channel=c["channel"],family_hint=c["family_hint"],role_hint=c["role"],coverage_hints=c["coverage_dimensions"],retained=len(leads),dates=dates,collection="parsed_nonempty" if leads else "parsed_empty",access="historical_transport_context_only",editorial_value="not_assessed_by_this_census",source_ready=False,enabled=False)
        o["research_disposition"]=action(o);out.append(o)
    require(sum(x["retained"] for x in out)==len(rows),"channel census")
    return dict(run_id=s["run_id"],scope="historical channel IDs; exact endpoint not reconstructed",retained=len(rows),channels=out)
def run(root,archive,body,prior):
    return dict(version="60.13",scope="separate evidence populations; no addition of article counts across cohorts; no source ranking or adoption",
        ordinary=ordinary(root),v58_expansion=expansion(archive/"58.4.5",body),v59_portfolio=previous_portfolio(prior),v60_specialist=specialist(archive),
        source_requests=0,model_calls=0,registry_adopted=False,publication_authorized=False,rank_authorized=False,writer_authorized=False)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("root","archive","body","prior","output"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();r=run(a.root,a.archive,a.body,a.prior)
    with a.output.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2,sort_keys=True);f.write("\n")
