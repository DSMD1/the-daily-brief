"""V60.33d: bounded source-only qualification, no Writer or provider path."""
import argparse,json,os,re
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from urllib.error import HTTPError,URLError
import test_editorial_source_qualification_refinement as q
p,h,require=q.p,q.h,q.require
VERSION="60.33d"
PLAN_PIN="d1484a46d6df62215d1f8067925d322f4ac769ab"
OLD_PIN="7c989eb1178d77f4b047f42ed81495591a65d5d3"
DIAG_PIN="79055b5ec3a298892fb561a4ab4ec3dad2b27cfa"
PARENT_RUN="52931152438"
PARENT_HEAD="ff31841585b14867bbd2bbf48851abd7b93b6abb"
IDS=("J01","Q01","Q02","Q03","J03","Q04")
SLOTS=("society","fashion","korean_music")
HASH=re.compile(r"[a-f0-9]{64}")
REASONS={None,"prior_guard_not_passed","publisher_alias_unconfirmed","title_unconfirmed","desk_title_unconfirmed","date_unconfirmed","body_unconfirmed","body_size_unconfirmed","parse_or_guard_hold","robots_or_response_unconfirmed"}
STAGES={"robots_fetch","robots_policy","page_fetch","qualification"}
TRANSPORT={"ok","disallowed","http_error","network_failure","guard_or_parse_failure"}
BIND={"body_sha256","paragraph_fingerprints","body_paragraphs","body_characters"}
def cases(plan):return [c for slot in plan["slots"] for c in slot["cases"]]
def freeze(plan,old,diag):
    vals=[]
    for path,pin in ((plan,PLAN_PIN),(old,OLD_PIN),(diag,DIAG_PIN)):
        raw=path.read_bytes();require(p.blob(raw)==pin,"private input pin");vals.append(json.loads(raw))
    plan,old,diag=vals
    require(plan["version"]==VERSION and plan["parent_run"]==PARENT_RUN and plan["parent_head"]==PARENT_HEAD and plan["source_plan_blob"]==OLD_PIN and plan["diagnostic_run"]==diag["run_id"]=="52928794110" and diag["plan_blob"]==OLD_PIN and diag["model_calls"]==0,"lineage")
    require([(x["id"],x["stage"],x["status"]) for x in diag["cases"]]==[("J01","title","held"),("J02","date","held"),("J03","publisher","held")],"prior contrast")
    require(tuple(x["slot"] for x in plan["slots"])==SLOTS and all(len(x["cases"])==2 for x in plan["slots"]) and tuple(x["id"] for x in cases(plan))==IDS,"fixed scope")
    oldcases={x["id"]:x for x in old["cases"]}
    for c in cases(plan):
        require(c["scope_groups"]=={} and bool(c.get("declared_date_utc"))!=bool(c.get("declared_calendar_date")),"source fields")
        if c["id"] in ("J01","J03"):require(all(oldcases[c["id"]].get(k)==v for k,v in c.items()),"contrast binding")
        else:require(c["url"] not in {x["url"] for x in old["cases"]},"fresh alternative")
    q.preflight(plan["slots"],{i:(False,None) for i in IDS},p.digest(p.encoded(plan["slots"])))
    return plan
def observe(plan,get,run,head):
    transports={};observations={}
    for c in cases(plan):
        i=c["id"];raw=None;allowed=False
        row=dict(robots_requests=1,page_requests=0,robots_status="unconfirmed",stage="robots_fetch",reason="guard_or_parse_failure")
        try:
            robot=get(urljoin(c["url"],"/robots.txt"));row["stage"]="robots_policy"
            allowed=p.net.robot_policy(robot,c["url"],False);row["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:
                row.update(stage="page_fetch",page_requests=1);raw=get(c["url"])
                require(type(raw) is bytes,"response")
                row.update(stage="qualification",reason="ok")
            else:row["reason"]="disallowed"
        except HTTPError as e:row.update(reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):row["reason"]="network_failure"
        except (p.net.Hold,ValueError,UnicodeError,TypeError,KeyError,AttributeError,IndexError,RecursionError):row["reason"]="guard_or_parse_failure"
        observations[i]=(allowed,raw if row["stage"]=="qualification" else None);transports[i]=row
    result=q.preflight(plan["slots"],observations,p.digest(p.encoded(plan["slots"])))
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=PLAN_PIN,parent_run=PARENT_RUN,plan_sha256=result["plan_sha256"],audit=result["audit"],transport=transports,cohort=result["cohort"],cohort_sha256=result["cohort_sha256"],status="cohort_qualification_candidate" if result["cohort"] else "cohort_held",robots_requests=sum(x["robots_requests"] for x in transports.values()),page_requests=sum(x["page_requests"] for x in transports.values()),model_calls=0,media_requests=0,raw_body_archived=False,**q.previous.FLAGS)
    validate(r,plan);return r
def validate(r,plan):
    require(set(r)=={"version","run_id","head_sha","plan_blob","parent_run","plan_sha256","audit","transport","cohort","cohort_sha256","status","robots_requests","page_requests","model_calls","media_requests","raw_body_archived"}|set(q.previous.FLAGS),"result fields")
    require(r["version"]==VERSION and r["plan_blob"]==PLAN_PIN and r["parent_run"]==PARENT_RUN and r["plan_sha256"]==p.digest(p.encoded(plan["slots"])) and all(r[k] is False for k in q.previous.FLAGS) and r["raw_body_archived"] is False and r["model_calls"]==r["media_requests"]==0,"scope")
    require(tuple(x["id"] for x in r["audit"])==IDS and set(r["transport"])==set(IDS),"census")
    chosen=[]
    for slot in plan["slots"]:
        for c in slot["cases"]:
            i=c["id"];a=next(x for x in r["audit"] if x["id"]==i);t=r["transport"][i]
            require(set(t)<={"robots_requests","page_requests","robots_status","stage","reason","http_status"} and t["robots_requests"]==1 and t["page_requests"] in (0,1) and t["robots_status"] in ("allowed","disallowed","unconfirmed") and t["stage"] in STAGES and t["reason"] in TRANSPORT,"transport")
            require(bool(t["page_requests"])==(t["stage"] in ("page_fetch","qualification")) and (not t["page_requests"] or t["robots_status"]=="allowed") and (t["stage"]=="qualification")== (t["reason"]=="ok"),"transport bind")
            if "http_status" in t:require(t["reason"]=="http_error" and type(t["http_status"]) is int and 100<=t["http_status"]<=599,"http")
            base={"id","slot","source_ref","status","reason"}
            extras={"prior_status","tagline_fields","typography_comparison"}
            require(a["slot"]==slot["slot"] and a["source_ref"]==p.digest(c["url"].encode()) and a["status"] in ("held","qualification_candidate") and a["reason"] in REASONS,"audit")
            if "prior_status" in a:require(a["prior_status"] in ("held","identity_candidate","evidence_review_candidate") and type(a["tagline_fields"]) is int and a["tagline_fields"]>=0 and type(a["typography_comparison"]) is bool,"contrast")
            if a["status"]=="qualification_candidate":
                require(set(a)==base|extras|BIND and t["stage"]=="qualification" and a["reason"] is None and 200<=a["body_characters"]<=12000 and 2<=a["body_paragraphs"]<=100 and len(a["paragraph_fingerprints"])==a["body_paragraphs"] and all(HASH.fullmatch(v) for v in [a["body_sha256"]]+a["paragraph_fingerprints"]),"binding")
                if not any(x["slot"]==slot["slot"] for x in chosen):chosen.append(a)
            else:require(set(a) in (base,base|extras) and a["reason"] is not None and (t["stage"]=="qualification" or a["reason"]=="robots_or_response_unconfirmed"),"held")
    require(r["robots_requests"]==6 and r["page_requests"]==sum(x["page_requests"] for x in r["transport"].values())<=6,"budget")
    hosts={urlsplit(c["url"]).netloc for c in cases(plan) if any(x["id"]==c["id"] for x in chosen)}
    expect=chosen if len(chosen)==3 and len(hosts)==3 else []
    require(r["cohort"]==expect and r["cohort_sha256"]==(p.digest(p.encoded(expect)) if expect else None) and r["status"]==("cohort_qualification_candidate" if expect else "cohort_held"),"deterministic cohort")
def summary(r):
    return {k:r[k] for k in ("version","run_id","head_sha","plan_blob","parent_run","plan_sha256","status","cohort_sha256","robots_requests","page_requests","model_calls","media_requests","raw_body_archived")}|{"candidates":{x["id"]:dict(status=x["status"],reason=x["reason"],prior_status=x.get("prior_status"),transport=r["transport"][x["id"]]) for x in r["audit"]},"selected":[x["id"] for x in r["cohort"]],"writer_grants":0,"publication_grants":0}
def verify(folder,plan):
    r=json.loads((folder/"review.json").read_bytes());m=json.loads((folder/"manifest.json").read_bytes())
    require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])=={"review.json","summary.json"},"manifest")
    for n in m["files"]:
        raw=(folder/n).read_bytes();require(m["files"][n]==dict(bytes=len(raw),sha256=p.digest(raw)),"manifest hash")
    validate(r,plan);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"summary bind");return r
def main():
    a=argparse.ArgumentParser()
    for k in ("plan","old","diag","reservation","output"):a.add_argument("--"+k,type=Path)
    a.add_argument("--preflight",action="store_true");args=a.parse_args()
    plan=freeze(args.plan,args.old,args.diag)
    if args.preflight:print("Sealed six candidates and parent diagnostic verified; no requests");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and args.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not args.output.exists(),"dispatch")
    os.umask(0o077);r=observe(plan,p.net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    files={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    manifest=dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:dict(bytes=len(v),sha256=p.digest(v)) for k,v in files.items()})
    args.output.mkdir(mode=0o700)
    for k,v in files.items():(args.output/k).write_bytes(v)
    (args.output/"manifest.json").write_bytes(p.encoded(manifest));verify(args.output,plan);print("Source qualification complete; no model or publication grants")
if __name__=="__main__":main()
