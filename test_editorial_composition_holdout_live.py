"""V60.33 isolated paired observation: acquire once, two independent bounded arms."""
import argparse,json,os,re,secrets
from pathlib import Path
from urllib.parse import urljoin
from urllib.error import HTTPError,URLError
import test_editorial_composition_holdout as s
p,d,w,h,require=s.p,s.d,s.w,s.h,s.require
VERSION=s.VERSION
IDS,ARMS=s.IDS,s.ARMS
KEYS=("plan33","plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30","actual30b","actual30c","actual30d","actual31","actual32")
FILES=("drafts.json","summary.json","masked-drafts.json","arm-key.json")
HASH=re.compile(r"[a-f0-9]{64}")
def freeze(*args):return s.freeze(*args)
def acquire(plan,get):
    rows=[];materials=[];bindings={}
    for c in plan["cases"]:
        row=dict(id=c["id"],source_ref=p.digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",status="held",reason="unknown")
        try:
            allowed=p.net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
            row["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:
                row["page_requests"]=1
                material,binding=s.bind(c,get(c["url"]))
                row.update(status="evidence_review_candidate",reason=None,**binding)
                materials.append(material);bindings[c["id"]]=binding
            else:row["reason"]="robots_disallowed"
        except HTTPError as e:row.update(reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):row["reason"]="network_failure"
        except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):row["reason"]="scope_or_identity_unconfirmed"
        rows.append(row)
    return rows,materials,bindings
def arm(raw,materials,request):
    r=dict(status="held",payload_sha256=p.digest(raw),payload_bytes=len(raw),usage={},rows={})
    try:
        response=request(raw);r["response_sha256"]=p.digest(response)
        diag,usage,rows=d.diagnose(response,materials)
        r.update(diagnostics=diag,usage=usage,rows=rows)
        if diag["stage"]=="accepted":
            r["status"]="complete" if all(x["draft_status"] in ("research_draft_candidate","editorial_hold") for x in rows.values()) else "row_contract_held"
        else:r["reason"]="response_or_contract_hold"
    except HTTPError as e:r["reason"]="http_"+str(e.code)
    except (URLError,OSError,TimeoutError):r["reason"]="transport_failure"
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):r["reason"]="diagnostic_or_transport_contract_hold"
    return r
def observe(plan,get,request,run,head):
    rows,m,b=acquire(plan,get)
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=s.PLAN_PIN,parent_drafts_blob=s.PINS32["drafts.json"],schema_sha256=p.digest(p.encoded(s.SCHEMA)),common_prompt_sha256=p.digest(s.COMMON.encode()),model=h.provider.MODEL,cases=rows,arms={},robots_requests=3,page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False,pair_status="cohort_incomplete",**h.FLAGS)
    if len(m)==3:
        try:raw_a,raw_b=s.pair(plan,m,b)
        except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError):r["pair_status"]="payload_held"
        else:
            r["arms"][ARMS[0]]=arm(raw_a,m,request);r["model_calls"]=1
            if r["arms"][ARMS[0]]["status"]=="complete":
                r["arms"][ARMS[1]]=arm(raw_b,m,request);r["model_calls"]=2
                r["pair_status"]="complete" if r["arms"][ARMS[1]]["status"]=="complete" else "second_arm_held"
            else:r["pair_status"]="first_arm_held"
    validate(r,plan);return r
def validate_arm(r,b):
    require(set(r)<={"status","payload_sha256","payload_bytes","usage","rows","response_sha256","diagnostics","reason"} and 0<r["payload_bytes"]<=100000 and bool(HASH.fullmatch(r["payload_sha256"])),"arm fields")
    require(r["status"] in ("held","complete","row_contract_held") and set(r["usage"])<=d.USAGE and all(type(v) is int and v>=0 for v in r["usage"].values()),"arm state")
    if "diagnostics" in r:
        diag=dict(r["diagnostics"]);reasons=diag.pop("row_reasons",None)
        d.check_diag(diag)
        if reasons is not None:require(type(reasons) is dict and set(reasons)==set(IDS) and all(x in d.ROW_REASONS for x in reasons.values()),"diagnostic scope")
        require(bool(HASH.fullmatch(r["response_sha256"])),"response hash")
        if diag["stage"]=="accepted":
            require(set(r["rows"])==set(IDS) and reasons is not None and "reason" not in r,"decoded scope")
            complete=True
            for i,x in r["rows"].items():
                require(x["draft_status"] in ("research_draft_candidate","editorial_hold","draft_contract_held"),"row status")
                if x["draft_status"]=="draft_contract_held":
                    require(set(x)=={"draft_status"} and reasons[i]!="accepted","held row");complete=False
                else:
                    require(set(x)=={"draft_status","draft"} and x["draft"]["id"]==i and x["draft"]["decision"]==("draft" if x["draft_status"]=="research_draft_candidate" else "hold") and reasons[i]=="accepted","draft")
                    w.check(x["draft"],b[i]["body_paragraphs"])
            require(r["status"]==("complete" if complete else "row_contract_held"),"arm completeness")
            return
    require(r["status"]=="held" and not r["rows"] and (r.get("reason") in ("response_or_contract_hold","transport_failure","diagnostic_or_transport_contract_hold") or re.fullmatch("http_[1-5][0-9]{2}",r.get("reason",""))),"held arm")
def validate(r,plan):
    require(set(r)=={"version","run_id","head_sha","plan_blob","parent_drafts_blob","schema_sha256","common_prompt_sha256","model","cases","arms","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","pair_status"}|set(h.FLAGS),"result fields")
    require(r["version"]==VERSION and r["plan_blob"]==s.PLAN_PIN and r["parent_drafts_blob"]==s.PINS32["drafts.json"] and r["schema_sha256"]==p.digest(p.encoded(s.SCHEMA)) and r["common_prompt_sha256"]==p.digest(s.COMMON.encode()) and r["model"]==h.provider.MODEL,"binding")
    require(tuple(x["id"] for x in r["cases"])==IDS and r["robots_requests"]==3 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=3 and r["media_requests"]==0 and r["raw_body_archived"] is False and all(r[k] is False for k in h.FLAGS),"budget/grants")
    b={}
    for x,c in zip(r["cases"],plan["cases"]):
        base={"id","source_ref","robots_requests","page_requests","robots_status","status","reason"}
        require(x["source_ref"]==p.digest(c["url"].encode()) and x["robots_requests"]==1 and x["page_requests"] in (0,1) and x["robots_status"] in ("allowed","disallowed","unconfirmed") and (not x["page_requests"] or x["robots_status"]=="allowed"),"source")
        if x["status"]=="evidence_review_candidate":
            require(set(x)==base|{"body_sha256","paragraph_fingerprints","body_characters","body_paragraphs"} and x["page_requests"]==1 and x["reason"] is None and 200<=x["body_characters"]<=12000 and 2<=x["body_paragraphs"]<=100 and len(x["paragraph_fingerprints"])==x["body_paragraphs"] and all(HASH.fullmatch(v) for v in [x["body_sha256"]]+x["paragraph_fingerprints"]),"body")
            b[x["id"]]=x
        else:
            require(x["status"]=="held" and set(x)<=base|{"http_status"} and x["reason"] in ("robots_disallowed","http_error","network_failure","scope_or_identity_unconfirmed"),"source hold")
            if "http_status" in x:require(x["reason"]=="http_error" and type(x["http_status"]) is int and 100<=x["http_status"]<=599,"http")
    arms=r["arms"];require(set(arms)==set(ARMS[:r["model_calls"]]) and type(r["model_calls"]) is int and 0<=r["model_calls"]<=2,"request census")
    if len(b)!=3:
        require(not arms and r["pair_status"]=="cohort_incomplete","incomplete cohort");return
    if not arms:
        require(r["pair_status"]=="payload_held","payload hold");return
    for a in arms.values():validate_arm(a,b)
    if arms[ARMS[0]]["status"]!="complete":
        require(r["model_calls"]==1 and r["pair_status"]=="first_arm_held","first hold");return
    require(r["model_calls"]==2 and arms[ARMS[0]]["payload_sha256"]!=arms[ARMS[1]]["payload_sha256"],"paired input")
    require(r["pair_status"]==("complete" if arms[ARMS[1]]["status"]=="complete" else "second_arm_held"),"pair state")
def mask(r,shuffle=secrets.SystemRandom().shuffle):
    masked=dict(version=VERSION,run_id=r["run_id"],pair_status=r["pair_status"],cases={})
    key=dict(version=VERSION,run_id=r["run_id"],cases={})
    if r["pair_status"]=="complete":
        for i in IDS:
            order=list(ARMS);shuffle(order);key["cases"][i]=dict(zip(("X","Y"),order))
            masked["cases"][i]={label:r["arms"][a]["rows"][i] for label,a in key["cases"][i].items()}
    verify_mask(r,masked,key);return masked,key
def verify_mask(r,masked,key):
    require(set(masked)=={"version","run_id","pair_status","cases"} and set(key)=={"version","run_id","cases"} and masked["version"]==key["version"]==VERSION and masked["run_id"]==key["run_id"]==r["run_id"] and masked["pair_status"]==r["pair_status"],"mask binding")
    require(set(masked["cases"])==set(key["cases"])==(set(IDS) if r["pair_status"]=="complete" else set()),"mask census")
    for i,options in key["cases"].items():
        require(set(options)=={"X","Y"} and set(options.values())==set(ARMS) and masked["cases"][i]=={label:r["arms"][a]["rows"][i] for label,a in options.items()},"mask mapping")
def summary(r):
    return {k:r[k] for k in ("version","run_id","head_sha","plan_blob","parent_drafts_blob","schema_sha256","common_prompt_sha256","model","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","pair_status")}|{"sources":{x["id"]:x["status"] for x in r["cases"]},"arms":{a:{k:v[k] for k in ("status","usage","payload_sha256","payload_bytes")}|({"reason":v["reason"]} if "reason" in v else {})|{"row_statuses":{i:x["draft_status"] for i,x in v["rows"].items()}} for a,v in r["arms"].items()},"writer_grants":0,"publication_grants":0}
def verify(folder,plan):
    m=h.unique_json((folder/"manifest.json").read_bytes());docs={}
    require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])==set(FILES),"manifest")
    for n in FILES:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"manifest");docs[n]=h.unique_json(raw)
    r=docs["drafts.json"];validate(r,plan);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and docs["summary.json"]==summary(r),"binding");verify_mask(r,docs["masked-drafts.json"],docs["arm-key.json"]);return r
def main():
    q=argparse.ArgumentParser()
    for k in KEYS+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args();plan=freeze(*(getattr(z,k) for k in KEYS))
    if z.preflight:print("3 sealed originals, same process, two independent requests maximum");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(plan,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    masked,arm_key=mask(r);docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r)),"masked-drafts.json":p.encoded(masked),"arm-key.json":p.encoded(arm_key)}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for n,raw in docs.items():(z.output/n).write_bytes(raw)
    verify(z.output,plan);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
