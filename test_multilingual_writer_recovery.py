"""V60.35a: one separately authorized recovery of interrupted translation arm."""
import argparse,copy,json,os
from pathlib import Path
import test_multilingual_writer_comparison as v
p,q,h,require=v.p,v.q,v.h,v.require
VERSION="60.35a"
PARENT_RUN="52997983464"
PARENT_HEAD="38fca190adb820616d47a48a533339180b10af8f"
PINS={"run-id.txt":"98e37acb071ed96728942921d278e70cf0966752","summary.json":"913eb189f80d67e68f75d7b235d7bbe11d069490","manifest.json":"a3ca746159941abbcb3a5c93ffe6e519aaa710be","drafts.json":"79a0321c25c34842f096766c398db024a16ba0c4","masked-drafts.json":"cab9aa4c22c0dd228e7f3175f3aa5a3304968ebd","arm-key.json":"cc87817e864118959a86d1070f3b1ee11d7c36c8"}
RECOVERY_PIN="89ce95397d61dccf8154583af70fe501589c5e37"
FILES=("recovery.json","summary.json","masked-drafts.json","arm-key.json")
ORDER=("translation","translated")
def freeze(plan,original,parent,review,prior,recovery):
    cases=v.freeze(plan,original,parent,review)
    require(all(q.blob((prior/n).read_bytes())==pin for n,pin in PINS.items()),"prior archive pins")
    old=v.verify(prior,cases)
    require(old["run_id"]==PARENT_RUN and old["head_sha"]==PARENT_HEAD and (prior/"run-id.txt").read_text()==PARENT_RUN+"\n","prior lineage")
    require(old["pair_status"]=="translation_held" and old["model_calls"]==2 and old["stages"]["translation"]["reason"]=="http_503" and old["stages"]["translation"]["usage"]=={} and all(x["draft_status"]=="research_draft_candidate" for x in old["stages"]["direct"]["rows"].values()),"prior interruption")
    require(old["stages"]["direct"]["payload_bytes"]==49147 and old["stages"]["direct"]["payload_sha256"]=="07ef4fd56bb1eb2e3de6edb51df44a9cecf1d421e7ecf47436193b0cb367d25a" and old["stages"]["translation"]["payload_bytes"]==41531 and old["stages"]["translation"]["payload_sha256"]=="d117f3040dcb5660cb7a7b87d06244e38cbc0a2822c13b5c7f4aa058dab698b2","exact prior payload pins")
    raw=recovery.read_bytes();require(q.blob(raw)==RECOVERY_PIN,"recovery plan pin")
    z=h.unique_json(raw);require(z["version"]==VERSION and z["parent_run"]==PARENT_RUN and z["parent_head"]==PARENT_HEAD and z["prior_drafts_blob"]==PINS["drafts.json"],"recovery plan")
    return cases,old
def fingerprint(raw):return dict(payload_bytes=len(raw),payload_sha256=p.digest(raw))
def prior_wire(old):return {k:{n:old["stages"][k][n] for n in ("payload_bytes","payload_sha256")} for k in ("direct","translation")}
def observe(cases,old,get,request,run,head):
    rows,m=v.acquire(cases,get)
    r=dict(version=VERSION,run_id=run,head_sha=head,parent_run=old["run_id"],parent_head=old["head_sha"],parent_drafts_blob=PINS["drafts.json"],recovery_plan_blob=RECOVERY_PIN,model=old["model"],cases=rows,wire={},stages={},new_model_calls=0,reused_direct_calls=0,robots_requests=2,page_requests=sum(x["page_requests"] for x in rows),media_requests=0,pair_status="cohort_incomplete",raw_body_archived=False,translated_body_archived=False,**h.FLAGS)
    if len(m)==2:
        if rows!=old["cases"]:r["pair_status"]="source_binding_held"
        else:
            try:a,t=v.writer(m),v.translate(m)
            except (ValueError,p.net.Hold):r["pair_status"]="payload_held"
            else:
                r["wire"]={"direct":fingerprint(a),"translation":fingerprint(t)}
                if r["wire"]!=prior_wire(old):r["pair_status"]="payload_mismatch"
                else:
                    r["reused_direct_calls"]=1
                    stages=r["stages"];stages["translation"],translated=v.translation_arm(t,m,request);r["pair_status"]="translation_held"
                    if translated is not None:
                        try:b=v.writer(translated);require(a!=b,"representation unchanged")
                        except (ValueError,p.net.Hold):r["pair_status"]="translated_payload_held"
                        else:
                            stages["translated"]=v.paired.arm(b,translated,request)
                            r["pair_status"]="complete" if stages["translated"]["status"]=="complete" else "translated_held"
                    r["new_model_calls"]=len(stages)
    validate(r,cases,old);return r
def composite(r,old):
    # A logical cross-run pair for validation/masking only, never a new-run call count.
    z=copy.deepcopy(old);z.update(run_id=r["run_id"],head_sha=r["head_sha"],cases=r["cases"],page_requests=r["page_requests"],robots_requests=r["robots_requests"])
    if r["new_model_calls"]:
        z.update(stages={"direct":copy.deepcopy(old["stages"]["direct"]),**copy.deepcopy(r["stages"])},model_calls=1+r["new_model_calls"],pair_status=r["pair_status"])
    else:z.update(stages={},model_calls=0,pair_status="cohort_incomplete" if r["pair_status"]=="cohort_incomplete" else "payload_held")
    return z
def validate(r,cases,old):
    v.validate(old,cases)
    require(old["pair_status"]=="translation_held" and old["stages"]["translation"]["reason"]=="http_503","prior state")
    require(set(r)=={"version","run_id","head_sha","parent_run","parent_head","parent_drafts_blob","recovery_plan_blob","model","cases","wire","stages","new_model_calls","reused_direct_calls","robots_requests","page_requests","media_requests","pair_status","raw_body_archived","translated_body_archived"}|set(h.FLAGS),"fields")
    require(r["version"]==VERSION and r["parent_run"]==old["run_id"] and r["parent_head"]==old["head_sha"] and r["run_id"]!=old["run_id"] and r["parent_drafts_blob"]==PINS["drafts.json"] and r["recovery_plan_blob"]==RECOVERY_PIN and r["model"]==old["model"],"identity")
    require(r["robots_requests"]==2 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=2 and r["media_requests"]==0 and all(r[k] is False for k in set(h.FLAGS)|{"raw_body_archived","translated_body_archived"}),"scope")
    n=r["new_model_calls"];require(type(n) is int and 0<=n<=2 and set(r["stages"])==set(ORDER[:n]) and r["reused_direct_calls"]==int(n>0),"new request census")
    bound=all(x["status"]=="bound" for x in r["cases"])
    if r["wire"]:
        require(set(r["wire"])=={"direct","translation"} and all(set(x)=={"payload_bytes","payload_sha256"} and type(x["payload_bytes"]) is int and 0<x["payload_bytes"]<=100000 and v.HASH.fullmatch(x["payload_sha256"]) for x in r["wire"].values()),"wire shape")
    if n:
        require(bound and r["cases"]==old["cases"] and r["wire"]==prior_wire(old) and all(r["stages"]["translation"][k]==r["wire"]["translation"][k] for k in r["wire"]["translation"]),"exact recovery binding")
        require(r["pair_status"] in ("translation_held","translated_payload_held","translated_held","complete"),"execution state")
    elif not bound:require(r["pair_status"]=="cohort_incomplete" and not r["wire"],"cohort")
    elif r["cases"]!=old["cases"]:require(r["pair_status"]=="source_binding_held" and not r["wire"],"source hold")
    elif r["wire"]:require(r["pair_status"]=="payload_mismatch" and r["wire"]!=prior_wire(old),"payload mismatch")
    else:require(r["pair_status"]=="payload_held","payload hold")
    v.validate(composite(r,old),cases)
def mask(r,old):
    m,k=v.mask(composite(r,old))
    for x in (m,k):x.update(version=VERSION,parent_run=old["run_id"])
    m["pair_status"]=r["pair_status"]
    return m,k
def verify_mask(r,old,m,k):
    require(m["version"]==k["version"]==VERSION and m["parent_run"]==k["parent_run"]==old["run_id"] and m["pair_status"]==r["pair_status"],"cross-run mask")
    x,y=copy.deepcopy(m),copy.deepcopy(k)
    for z in (x,y):del z["parent_run"];z["version"]=v.VERSION
    c=composite(r,old);x["pair_status"]=c["pair_status"];v.verify_mask(c,x,y)
def summary(r,old):
    s={k:r[k] for k in ("version","run_id","head_sha","parent_run","parent_head","parent_drafts_blob","recovery_plan_blob","model","new_model_calls","reused_direct_calls","robots_requests","page_requests","media_requests","pair_status")}
    s.update(sources={x["id"]:x["status"] for x in r["cases"]},prior_model_calls=old["model_calls"],prior_direct_usage=old["stages"]["direct"]["usage"],prior_translation_failed_usage_unknown=True,wire_match=r["wire"]==prior_wire(old),stages={k:{n:a[n] for n in ("status","usage","payload_bytes","payload_sha256")} | ({"reason":a["reason"]} if "reason" in a else {}) for k,a in r["stages"].items()},raw_body_archived=False,translated_body_archived=False,writer_grants=0,publication_grants=0)
    return s
def write(folder,r,old):
    m,k=mask(r,old)
    docs={"recovery.json":p.encoded(r),"summary.json":p.encoded(summary(r,old)),"masked-drafts.json":p.encoded(m),"arm-key.json":p.encoded(k)}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],parent_run=old["run_id"],files={k:{"bytes":len(b),"sha256":p.digest(b)} for k,b in docs.items()}))
    folder.mkdir(mode=0o700)
    for n,raw in docs.items():(folder/n).write_bytes(raw)
def verify(folder,cases,old):
    m=h.unique_json((folder/"manifest.json").read_bytes());docs={}
    require(set(m)=={"version","run_id","head_sha","parent_run","files"} and set(m["files"])==set(FILES),"manifest")
    for n in FILES:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"manifest");docs[n]=h.unique_json(raw)
    r=docs["recovery.json"];validate(r,cases,old)
    require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and m["parent_run"]==old["run_id"] and docs["summary.json"]==summary(r,old),"binding")
    verify_mask(r,old,docs["masked-drafts.json"],docs["arm-key.json"]);return r
def main():
    a=argparse.ArgumentParser()
    for k in ("plan","original","parent","review","prior","recovery","reservation","output"):a.add_argument("--"+k,type=Path)
    a.add_argument("--preflight",action="store_true");z=a.parse_args();cases,old=freeze(z.plan,z.original,z.parent,z.review,z.prior,z.recovery)
    if z.preflight:print("Sealed incomplete run verified; max two new requests, no direct repeat");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(cases,old,q.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    write(z.output,r,old);verify(z.output,cases,old);print(json.dumps(summary(r,old),sort_keys=True))
if __name__=="__main__":main()
