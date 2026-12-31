"""V60.32 bounded two-case editorial assignment feasibility; no production grants."""
import argparse,json,os,re
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_editorial_composition_refinement as v
u,d,w,h,p,require=v.u,v.d,v.w,v.h,v.p,v.require
VERSION="60.32"
IDS=("H01","H03")
PINS31={"run-id.txt":"6c4ad5363beae2953490f4f4b6c4b61fe8110e3d","summary.json":"bf6c5a1ad2397343793e0a6ede7e5db02251e9bb","drafts.json":"40dcedbd4bc35f6db3570cb7341dbf20806ec282","manifest.json":"7932b201a7c85979e806227d87d5dea596bb9567"}
BRIEFS={
"H01":{"role":"contextual_culture","reader_question":"這篇文化觀察有甚麼具體動態與背景值得音樂讀者了解？","task":"按文化觀察撰寫有原文支持的內容，區分作者觀點、事實與未確認推測。"},
"H03":{"role":"reported_interview","reader_question":"受訪者的產品策略及市場背景有甚麼值得讀者了解？","task":"按訪談報道選取最能解釋策略的實質資訊，保留數據來源與時點，勿將發言者觀點寫成已證實成效。"}}
ADDENDUM="\n上游 Editorial Brief 提供文章任務及讀者問題，不是新事實或必須撰寫的命令。根據各 ID 原文回答其問題，證據或讀者價值不足仍可 hold。不要為填滿任務而推測、增加分析或尋找不存在的答案。只輸出本次提供的 ID。"
BRIEF_SHA=p.digest(p.encoded(BRIEFS))
def freeze(*args):
    cases,prior=v.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==pin for k,pin in PINS31.items()),"V60.31 pins")
    r=v.verify(folder,cases,prior)
    require(r["run_id"]=="52920524678" and r["head_sha"]=="cdb5c0d8387f2a930bb7863795df77e76e70c1cb" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n","prior identity")
    require(r["model_status"]=="response_reviewed" and all(x["prior_body_match"] for x in r["cases"]) and {x["id"]:x["draft_status"] for x in r["cases"]}=={"B01":"research_draft_candidate","H01":"editorial_hold","H02":"research_draft_candidate","H03":"research_draft_candidate"},"prior results")
    return [(c,x) for c,x in cases if c["id"] in IDS],{i:prior[i] for i in IDS}
def payload(materials):
    require(tuple(m["id"] for m in materials)==IDS,"cohort")
    raw=p.encoded({"contents":[{"parts":[{"text":w.PROMPT+v.REFINEMENT+ADDENDUM+"\n"+json.dumps(materials,ensure_ascii=False,separators=(",",":"))}]}],"generationConfig":{"responseMimeType":"application/json","maxOutputTokens":6144,"temperature":0.2,"responseJsonSchema":u.SCHEMA}})
    require(len(raw)<=100000,"wire cap");return raw
def observe(cases,prior,get,request,run,head):
    require(tuple(c["id"] for c,x in cases)==IDS,"scope")
    rows,materials=h.acquire(cases,get);by={m["id"]:m for m in materials};selected=[]
    for row in rows:
        i=row["id"];row["prior_body_match"]=w.matching(row,prior[i]);row["draft_status"]="acquisition_held"
        if i in by:
            if not row["prior_body_match"]:row["draft_status"]="changed_body_held";continue
            m=dict(by[i]);m.pop("questions");m.update(editorial_guard=w.GUARD[i],editorial_brief=BRIEFS[i]);selected.append(m);row["draft_status"]="assignment_held"
    r=dict(version=VERSION,run_id=run,head_sha=head,prior_composition_blob=PINS31["drafts.json"],brief_sha256=BRIEF_SHA,schema_sha256=u.SCHEMA_SHA,cases=rows,robots_requests=2,page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False,model=h.provider.MODEL,model_status="not_requested",usage={},**h.FLAGS)
    if len(selected)==2:
        raw=payload(selected);r.update(model_calls=1,model_status="held",payload_sha256=p.digest(raw),payload_bytes=len(raw))
        for row in rows:row["draft_status"]="model_held"
        try:
            response=request(raw);r["response_sha256"]=p.digest(response)
            diag,usage,drafts=d.diagnose(response,selected);r.update(diagnostics=diag,usage=usage)
            if diag["stage"]=="accepted":
                r["model_status"]="response_reviewed"
                for row in rows:row.update(drafts[row["id"]])
            else:r["model_reason"]="response_or_contract_hold"
        except HTTPError as e:r["model_reason"]="http_"+str(e.code)
        except (URLError,OSError,TimeoutError):r["model_reason"]="transport_failure"
        except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):r["model_reason"]="diagnostic_or_transport_contract_hold"
    validate(r,cases,prior);return r
def validate(r,cases,prior):
    require(r["version"]==VERSION and r["prior_composition_blob"]==PINS31["drafts.json"] and r["brief_sha256"]==BRIEF_SHA and r["schema_sha256"]==u.SCHEMA_SHA,"binding")
    require(tuple(x["id"] for x in r["cases"])==tuple(c["id"] for c,x in cases)==IDS,"scope")
    require(set(r)<={"version","run_id","head_sha","prior_composition_blob","brief_sha256","schema_sha256","cases","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","model","model_status","usage","payload_sha256","payload_bytes","response_sha256","diagnostics","model_reason"}|set(h.FLAGS),"result fields")
    require(r["robots_requests"]==2 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=2 and r["media_requests"]==0 and r["raw_body_archived"] is False and all(r[k] is False for k in h.FLAGS) and r["model"]==h.provider.MODEL,"budget/grants")
    count=sum(w.matching(x,prior[x["id"]]) for x in r["cases"])
    require(r["model_calls"]==int(count==2),"request census")
    for x,(c,ref) in zip(r["cases"],cases):
        require(set(x)<={"id","source_ref","robots_requests","page_requests","robots_status","acquisition_status","acquisition_reason","canonical_status","body_sha256","prior_body_sha256","body_relation","body_characters","body_paragraphs","paragraph_fingerprints","date_status","title_match","anchor_positions","lexical_scope_signals","http_status","draft_status","prior_body_match","draft"}|set(h.FLAGS),"row fields")
        require(x["source_ref"]==ref["source_ref"] and x["robots_requests"]==1 and x["page_requests"] in (0,1) and (not x["page_requests"] or x["robots_status"]=="allowed") and all(x[k] is False for k in h.FLAGS),"row")
        match=w.matching(x,prior[x["id"]]);require(x["prior_body_match"] is match,"match")
        status=x["draft_status"]
        if match:
            require(x["page_requests"]==1 and x["canonical_status"]=="matched" and x["title_match"] is True and x["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"),"identity")
            require(status in (("research_draft_candidate","editorial_hold","draft_contract_held","model_held") if count==2 else ("assignment_held",)),"status")
            if status in ("research_draft_candidate","editorial_hold"):
                require(r["model_status"]=="response_reviewed" and x["draft"]["id"]==x["id"] and x["draft"]["decision"]==("draft" if status=="research_draft_candidate" else "hold"),"draft binding");w.check(x["draft"],x["body_paragraphs"])
            else:require("draft" not in x,"invalid draft")
        else:require("draft" not in x and status==("changed_body_held" if x["acquisition_status"]=="evidence_review_candidate" else "acquisition_held"),"withheld")
    require(set(r["usage"])<=d.USAGE and all(type(x) is int and x>=0 for x in r["usage"].values()),"usage")
    if count!=2:
        require(r["model_status"]=="not_requested" and not r["usage"] and not ({"payload_bytes","payload_sha256","response_sha256","diagnostics","model_reason"}&set(r)),"no request");return
    require(0<r["payload_bytes"]<=100000 and re.fullmatch("[a-f0-9]{64}",r["payload_sha256"]) and r["model_status"] in ("held","response_reviewed"),"payload")
    if "diagnostics" in r:
        diag=dict(r["diagnostics"])
        if "row_reasons" in diag:
            require(set(diag["row_reasons"])==set(IDS),"diagnostic cohort")
            diag["row_reasons"]={**{i:"missing_id" for i in h.IDS},**diag["row_reasons"]}
        d.check_diag(diag)
        require(re.fullmatch("[a-f0-9]{64}",r["response_sha256"]) and (diag["stage"]=="accepted")==(r["model_status"]=="response_reviewed"),"diagnostic binding")
    else:require(r["model_status"]=="held" and "model_reason" in r,"transport hold")
    if r["model_status"]=="response_reviewed":
        require(all(x["draft_status"] in ("research_draft_candidate","editorial_hold","draft_contract_held") for x in r["cases"]),"decoded statuses")
    else:require(all(x["draft_status"]=="model_held" for x in r["cases"]),"held statuses")
def summary(r):
    s={k:r[k] for k in ("version","run_id","head_sha","prior_composition_blob","brief_sha256","schema_sha256","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","model","model_status","usage")}
    s.update(same_body_count=sum(x["prior_body_match"] for x in r["cases"]),writer_grants=0,publication_grants=0,decision_comparison={x["id"]:{"baseline":"hold" if x["id"]=="H01" else "draft","assignment":x.get("draft",{}).get("decision","unavailable")} for x in r["cases"]},draft_statuses={x["id"]:x["draft_status"] for x in r["cases"]})
    for k in ("payload_sha256","payload_bytes","diagnostics","model_reason"):
        if k in r:s[k]=r[k]
    return s
def verify(folder,cases,prior):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"drafts.json").read_bytes())
    for n in ("drafts.json","summary.json"):
        b=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases,prior);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser();keys=("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30","actual30b","actual30c","actual30d","actual31")
    for k in keys+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args()
    cases,prior=freeze(*(getattr(z,k) for k in keys))
    if z.preflight:print("2 sealed originals; editorial assignment feasibility, up to 1 Gemini call");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"model key")
    os.umask(0o077);r=observe(cases,prior,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for k,b in docs.items():(z.output/k).write_bytes(b)
    verify(z.output,cases,prior);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
