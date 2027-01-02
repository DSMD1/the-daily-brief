"""V60.35b: isolated direct Writer output-language diagnostic, no production path."""
import argparse,copy,json,os,re
from pathlib import Path
import test_multilingual_writer_recovery as recovery
v,p,q,h,require=recovery.v,recovery.p,recovery.q,recovery.h,recovery.require
VERSION="60.35b"
PLAN_PIN="9c979a41f279d9abeacf3a6853996b872961530a"
COMPARISON_RUN="53279497145"
COMPARISON_HEAD="7e393385319a0911b38aedc7032053a03b836732"
COMPARISON_PINS={"run-id.txt":"cac065508d32fe86dd2fb66a6d5cc43646697401","summary.json":"8949c55cb5b4425c7964729da0342eaa4bde98db","manifest.json":"b38ba757602dd1bb089639ee4305c16380b1d949","masked-drafts.json":"19ebfd65e820dc65896964ba14cea287209e5170","recovery.json":"39d742dcd410bc16d5a42f523929791928007a00","arm-key.json":"549fae6783bbc9dd94d0eb9c7f9d893227e833ff"}
ASSESSMENT_PIN="314e7bb3ae53fa4a146afbbc8fe43c4bfb2953c7"
ADDENDUM="""\n最終輸出語言檢查（zh-Hant）：正文、標題、導語、小標題和 hold 原因均須以自然繁體中文撰寫，而不是韓文、簡體中文或英文敘事。韓文原文只作證據，不可沿用韓文句子作答案。必要的韓文姓名、專輯／歌曲名稱及其他專有名稱可以保留原名，不必杜撰譯名；正文敘述仍須為繁體中文。送出 JSON 前逐欄檢查並修正輸出語言，不增加、刪減或改寫既定編輯任務，不改動引用號。"""
DESCRIPTION="使用繁體中文（zh-Hant）敘述；必要的原文專有名稱可保留，不得使用韓文或其他非繁體中文敘事。"
# Deliberately limited signals, not general Chinese script detection; common or
# ambiguous characters cannot establish Traditional Chinese. Do not convert names.
SIMPLIFIED=set("发这们为国该说过关现体书术选经读见让还么进间录乐辑写实发与组从后点数对据传爱听节话场际权变动应钟开闭导评")
HAN=re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]")
HANGUL=re.compile(r"[\u1100-\u11ff\u3130-\u318f\ua960-\ua97f\uac00-\ud7ff]")
KANA=re.compile(r"[\u3040-\u30ff]")
LATIN=re.compile(r"[A-Za-z]")
FILES=("review.json","summary.json")
def field_screen(text):
    counts=dict(han=len(HAN.findall(text)),hangul=len(HANGUL.findall(text)),kana=len(KANA.findall(text)),latin=len(LATIN.findall(text)),simplified_signals=sum(ch in SIMPLIFIED for ch in text))
    han,ko,ja,la,si=(counts[k] for k in ("han","hangul","kana","latin","simplified_signals"))
    # Clear narrative dominance fails; smaller or mixed signals are held for
    # review rather than claiming a name/title/character necessarily is wrong.
    if (ko>=8 and han<2) or (ja>=8 and han<2) or (la>=24 and han<2 and ko+ja==0) or (ko+ja>=18 and ko+ja>=2*max(1,han)):
        status="wrong_language"
    elif han<2 or si or ko+ja>max(8,han//2) or la>max(24,4*han):
        status="review_needed"
    else:status="zh_script_candidate"
    return {"status":status,**counts}
def screen_row(row):
    if row["draft_status"]=="draft_contract_held":return {"status":"structural_hold","fields":{}}
    x=row["draft"];fields={}
    if x["decision"]=="hold":fields["reason"]=field_screen(x["reason"])
    else:
        for k in ("headline","lead"):fields[k]=field_screen(x[k]["text"])
        for i,s in enumerate(x["sections"],1):
            if s["heading"]:fields[f"section_{i}_heading"]=field_screen(s["heading"])
            fields[f"section_{i}_text"]=field_screen(s["text"])
    statuses={z["status"] for z in fields.values()}
    status="wrong_language" if "wrong_language" in statuses else "review_needed" if "review_needed" in statuses else "zh_script_candidate"
    return dict(status=status,fields=fields)
def screen_arm(arm):return {k:screen_row(x) for k,x in arm["rows"].items()}
def freeze(plan,original,parent,review,prior,recovery_plan,comparison,assessment,language_plan):
    cases,old=recovery.freeze(plan,original,parent,review,prior,recovery_plan)
    require(all(q.blob((comparison/n).read_bytes())==sha for n,sha in COMPARISON_PINS.items()),"comparison pins")
    r=recovery.verify(comparison,cases,old)
    require(r["run_id"]==COMPARISON_RUN and r["head_sha"]==COMPARISON_HEAD and (comparison/"run-id.txt").read_text()==COMPARISON_RUN+"\n" and r["pair_status"]=="complete","comparison lineage")
    raw=assessment.read_bytes();require(q.blob(raw)==ASSESSMENT_PIN,"masked assessment pin")
    raw=language_plan.read_bytes();require(q.blob(raw)==PLAN_PIN,"language plan pin")
    plan=h.unique_json(raw);require(plan["version"]==VERSION and plan["baseline_run"]==old["run_id"] and plan["comparison_run"]==COMPARISON_RUN and plan["assessment_blob"]==ASSESSMENT_PIN,"language plan")
    prior_screen=screen_arm(old["stages"]["direct"]);translated_screen=screen_arm(r["stages"]["translated"])
    require(set(prior_screen)==set(v.IDS)==set(translated_screen) and all(x["status"]=="wrong_language" for x in prior_screen.values()),"offline prior wrong-language observation")
    return cases,old,r
def schema():
    s=copy.deepcopy(v.SCHEMA)
    for b in s["properties"]["drafts"]["items"]["anyOf"]:
        props=b["properties"]
        if "reason" in props:props["reason"]["description"]=DESCRIPTION
        else:
            for k in ("headline","lead"):props[k]["properties"]["text"]["description"]=DESCRIPTION
            for k in ("heading","text"):props["sections"]["items"]["properties"][k]["description"]=DESCRIPTION
    return s
def treatment(materials):
    base=v.writer(materials);new=v.wire(materials,v.COMMON+ADDENDUM,schema(),6144)
    a,b=h.unique_json(base),h.unique_json(new)
    require(b["generationConfig"]["responseJsonSchema"]==schema(),"schema treatment")
    b["generationConfig"]["responseJsonSchema"]=v.SCHEMA
    t=b["contents"][0]["parts"][0]["text"];prefix=v.COMMON+ADDENDUM+"\n"
    require(t.startswith(prefix),"prompt prefix")
    b["contents"][0]["parts"][0]["text"]=v.COMMON+"\n"+t[len(prefix):]
    require(a==b and p.encoded(b)==base and new!=base,"only language guidance")
    return base,new
def observe(cases,old,comparison,get,request,run,head):
    rows,m=v.acquire(cases,get)
    r=dict(version=VERSION,run_id=run,head_sha=head,baseline_run=old["run_id"],comparison_run=comparison["run_id"],plan_blob=PLAN_PIN,model=old["model"],cases=rows,baseline_wire={},treatment_wire={},arm=None,screen={},baseline_screen=screen_arm(old["stages"]["direct"]),translated_screen=screen_arm(comparison["stages"]["translated"]),new_model_calls=0,robots_requests=2,page_requests=sum(x["page_requests"] for x in rows),media_requests=0,status="cohort_incomplete",raw_body_archived=False,**h.FLAGS)
    if len(m)==2:
        if rows!=old["cases"]:r["status"]="source_binding_held"
        else:
            try:a,b=treatment(m)
            except (ValueError,p.net.Hold):r["status"]="payload_held"
            else:
                r["baseline_wire"]=recovery.fingerprint(a);r["treatment_wire"]=recovery.fingerprint(b)
                if r["baseline_wire"]!=recovery.prior_wire(old)["direct"]:r["status"]="payload_mismatch"
                else:
                    r["arm"]=v.paired.arm(b,m,request);r["new_model_calls"]=1
                    r["screen"]=screen_arm(r["arm"])
                    r["status"]="response_reviewed" if r["arm"]["status"]=="complete" else "response_held"
    validate(r,cases,old,comparison);return r
def validate(r,cases,old,comparison):
    v.validate(old,cases);recovery.validate(comparison,cases,old)
    require(set(r)=={"version","run_id","head_sha","baseline_run","comparison_run","plan_blob","model","cases","baseline_wire","treatment_wire","arm","screen","baseline_screen","translated_screen","new_model_calls","robots_requests","page_requests","media_requests","status","raw_body_archived"}|set(h.FLAGS),"fields")
    require(r["version"]==VERSION and r["baseline_run"]==old["run_id"] and r["comparison_run"]==comparison["run_id"] and r["run_id"] not in (old["run_id"],comparison["run_id"]) and r["plan_blob"]==PLAN_PIN and r["model"]==old["model"],"identity")
    require(r["robots_requests"]==2 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=2 and r["media_requests"]==0 and all(r[k] is False for k in set(h.FLAGS)|{"raw_body_archived"}),"scope")
    require(r["baseline_screen"]==screen_arm(old["stages"]["direct"]) and r["translated_screen"]==screen_arm(comparison["stages"]["translated"]),"offline screen binding")
    proxy=copy.deepcopy(old);proxy.update(run_id=r["run_id"],head_sha=r["head_sha"],cases=r["cases"],page_requests=r["page_requests"],stages={},model_calls=0,pair_status="cohort_incomplete" if any(x["status"]!="bound" for x in r["cases"]) else "payload_held")
    v.validate(proxy,cases)
    n=r["new_model_calls"];require(type(n) is int and n in (0,1) and (r["arm"] is not None)==bool(n),"request census")
    for k in ("baseline_wire","treatment_wire"):
        x=r[k]
        if x:require(set(x)=={"payload_bytes","payload_sha256"} and type(x["payload_bytes"]) is int and 0<x["payload_bytes"]<=100000 and v.HASH.fullmatch(x["payload_sha256"]),"wire shape")
    require(bool(r["baseline_wire"])==bool(r["treatment_wire"]),"wire census")
    if n:
        require(r["cases"]==old["cases"] and r["baseline_wire"]==recovery.prior_wire(old)["direct"] and r["treatment_wire"]!=r["baseline_wire"] and all(r["arm"][k]==z for k,z in r["treatment_wire"].items()),"exact treatment binding")
        v.validate_arm(r["arm"],{x["id"]:x for x in r["cases"]})
        require(r["screen"]==screen_arm(r["arm"]) and r["status"]==("response_reviewed" if r["arm"]["status"]=="complete" else "response_held"),"response screen")
    else:
        require(r["screen"]=={},"no calls")
        if any(x["status"]!="bound" for x in r["cases"]):require(r["status"]=="cohort_incomplete" and not r["baseline_wire"],"cohort")
        elif r["cases"]!=old["cases"]:require(r["status"]=="source_binding_held" and not r["baseline_wire"],"source hold")
        elif r["baseline_wire"]:require(r["status"]=="payload_mismatch" and r["baseline_wire"]!=recovery.prior_wire(old)["direct"],"wire mismatch")
        else:require(r["status"]=="payload_held","payload hold")
def summary(r):
    s={k:r[k] for k in ("version","run_id","head_sha","baseline_run","comparison_run","plan_blob","model","new_model_calls","robots_requests","page_requests","media_requests","status","baseline_wire","treatment_wire")}
    s.update(sources={x["id"]:x["status"] for x in r["cases"]},baseline_screen={i:x["status"] for i,x in r["baseline_screen"].items()},translated_screen={i:x["status"] for i,x in r["translated_screen"].items()},screen={i:x["status"] for i,x in r["screen"].items()},row_statuses={i:x["draft_status"] for i,x in r["arm"]["rows"].items()} if r["arm"] else {},usage=r["arm"]["usage"] if r["arm"] else {},raw_body_archived=False,writer_grants=0,publication_grants=0)
    if r["arm"] and "reason" in r["arm"]:s["reason"]=r["arm"]["reason"]
    return s
def write(folder,r):
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(b),"sha256":p.digest(b)} for k,b in docs.items()}))
    folder.mkdir(mode=0o700)
    for n,raw in docs.items():(folder/n).write_bytes(raw)
def verify(folder,cases,old,comparison):
    m=h.unique_json((folder/"manifest.json").read_bytes());docs={}
    require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])==set(FILES),"manifest")
    for n in FILES:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"manifest");docs[n]=h.unique_json(raw)
    r=docs["review.json"];validate(r,cases,old,comparison);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and docs["summary.json"]==summary(r),"binding");return r
def main():
    a=argparse.ArgumentParser()
    keys=("plan","original","parent","review","prior","recovery-plan","comparison","assessment","language-plan")
    for k in keys+("reservation","output"):a.add_argument("--"+k,type=Path)
    a.add_argument("--preflight",action="store_true");z=a.parse_args();args=[getattr(z,k.replace("-","_")) for k in keys]
    cases,old,comparison=freeze(*args)
    if z.preflight:
        print(json.dumps({"baseline":{i:x["status"] for i,x in screen_arm(old["stages"]["direct"]).items()},"translated":{i:x["status"] for i,x in screen_arm(comparison["stages"]["translated"]).items()},"max_new_calls":1},sort_keys=True));return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(cases,old,comparison,q.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    write(z.output,r);verify(z.output,cases,old,comparison);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
