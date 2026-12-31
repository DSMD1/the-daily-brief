"""V60.30b exact-payload repeat, diagnostic-only response observation."""
import argparse,json,os,re
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_editorial_composition_pilot as w
h=w.h
p=w.p
require=w.require
VERSION="60.30b"
PINS30={"run-id.txt":"fe43929467c73a69975aa331e707016490bf1a02","summary.json":"70fb19270668aa536309b50213d747f278cc91fc","manifest.json":"fbb8ea212beb741dc03df018393bf09cd03d5ea3","drafts.json":"883a24ffeacd27e9450045fafdb195e7f16435a5"}
PAYLOAD_SHA="f501ccbc723757dcb1232634fe0fbe7e207debcc63b3af13567bf8b90cba6f9e"
PAYLOAD_BYTES=20753
USAGE={"promptTokenCount","candidatesTokenCount","totalTokenCount","thoughtsTokenCount"}
FINISH={"STOP","MAX_TOKENS","SAFETY","RECITATION","LANGUAGE","OTHER","BLOCKLIST","PROHIBITED_CONTENT","SPII","MALFORMED_FUNCTION_CALL","UNEXPECTED_TOOL_CALL","TOO_MANY_TOOL_CALLS","NO_IMAGE","IMAGE_SAFETY","IMAGE_OTHER","IMAGE_PROHIBITED_CONTENT","IMAGE_RECITATION"}
STAGES={"outer_json","envelope","candidate_count","candidate_shape","finish_reason","parts_shape","parts_count","text_shape","inner_json","inner_schema","item_shape","foreign_id","duplicate_id","usage_shape","decoder_hold","accepted"}
ROW_REASONS={"accepted","missing_id","invalid_fields","invalid_decision","invalid_text","invalid_block","invalid_references","invalid_sections","long_copy","other_contract"}
def freeze(*args):
    cases,prior=w.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==v for k,v in PINS30.items()),"V60.30 pins")
    r=w.verify(folder,cases,prior)
    require(r["run_id"]=="52911509816" and r["head_sha"]=="fc05109903f33648003d87491877c64c6c33820d" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n","prior identity")
    require(r["model_status"]=="held" and r["model_reason"]=="response_or_contract_hold" and r["payload_sha256"]==PAYLOAD_SHA and r["payload_bytes"]==PAYLOAD_BYTES and all(x["prior_body_match"] for x in r["cases"]),"prior result")
    return cases,prior
def json_failure(e):
    return "duplicate_key" if isinstance(e,p.net.Hold) else "invalid_json"
def classify_row(x,m):
    if x is None:return "missing_id"
    try:w.check(x,len(m["paragraphs"]));w.no_copy(x,m)
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError) as e:
        # Only map fixed programmer-authored exception strings; never persist exception text.
        return {"identity":"invalid_fields","hold fields":"invalid_fields","draft fields":"invalid_fields","text":"invalid_text","block":"invalid_block","references":"invalid_references","sections":"invalid_sections","long verbatim passage":"long_copy"}.get(str(e),"other_contract")
    return "accepted"
def diagnose(raw,materials):
    diag={"stage":"outer_json","response_bytes":len(raw),"usage_shape":"unobserved"};usage={};out={}
    def finish(stage,**extra):
        diag.update(stage=stage,**extra);return diag,usage,out
    try:d=h.unique_json(raw)
    except (ValueError,p.net.Hold,TypeError,UnicodeError,RecursionError) as e:return finish("outer_json",json_issue=json_failure(e))
    if type(d) is not dict:return finish("envelope")
    u=d.get("usageMetadata",{})
    diag["usage_shape"]="absent" if "usageMetadata" not in d else "valid" if type(u) is dict else "invalid"
    if type(u) is dict:usage.update({k:v for k,v in u.items() if k in USAGE and type(v) is int and v>=0})
    feedback=d.get("promptFeedback")
    if type(feedback) is dict and "blockReason" in feedback:
        b=feedback["blockReason"];diag["prompt_block_reason"]=b if type(b) is str and b in {"SAFETY","OTHER","BLOCKLIST","PROHIBITED_CONTENT","IMAGE_SAFETY"} else "other_or_unknown"
    c=d.get("candidates")
    if type(c) is not list:return finish("envelope")
    diag["candidate_count"]=len(c)
    if len(c)!=1:return finish("candidate_count")
    if type(c[0]) is not dict:return finish("candidate_shape")
    candidate=c[0];fr=candidate.get("finishReason")
    diag["finish_reason"]=fr if type(fr) is str and fr in FINISH else "missing" if "finishReason" not in candidate else "other_or_unknown"
    content=candidate.get("content");parts=content.get("parts") if type(content) is dict else None
    if type(parts) is list:
        diag["part_count"]=len(parts)
        diag["text_part_count"]=sum(type(v) is dict and type(v.get("text")) is str for v in parts)
        diag["thought_part_count"]=sum(type(v) is dict and v.get("thought") is True for v in parts)
        diag["text_characters"]=sum(len(v["text"]) for v in parts if type(v) is dict and type(v.get("text")) is str)
    if fr!="STOP":return finish("finish_reason")
    if type(parts) is not list:return finish("parts_shape")
    if len(parts)!=1:return finish("parts_count")
    if type(parts[0]) is not dict or type(parts[0].get("text")) is not str:return finish("text_shape")
    try:obj=h.unique_json(parts[0]["text"])
    except (ValueError,p.net.Hold,TypeError,UnicodeError,RecursionError) as e:return finish("inner_json",json_issue=json_failure(e))
    if type(obj) is not dict or set(obj)!={"drafts"} or type(obj["drafts"]) is not list:return finish("inner_schema")
    diag["item_count"]=len(obj["drafts"]);by={m["id"]:m for m in materials};seen={}
    for x in obj["drafts"]:
        if type(x) is not dict or type(x.get("id")) is not str:return finish("item_shape")
        if x["id"] not in by:return finish("foreign_id")
        if x["id"] in seen:return finish("duplicate_id")
        seen[x["id"]]=x
    diag["row_reasons"]={i:classify_row(seen.get(i),m) for i,m in by.items()}
    if type(u) is not dict:return finish("usage_shape")
    # Canonical V60.30 decoder remains the authority; no new acceptance path.
    try:out,original_usage=w.decode(raw,materials)
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):return finish("decoder_hold")
    require(original_usage==usage,"usage parity")
    return finish("accepted")
def observe(cases,prior,get,request,run,head):
    rows,materials=h.acquire(cases,get);by={m["id"]:m for m in materials};selected=[]
    for r in rows:
        i=r["id"];r["draft_status"]="acquisition_held";r["prior_body_match"]=w.matching(r,prior[i])
        if i in by:
            if not r["prior_body_match"]:r["draft_status"]="changed_body_held";continue
            m=by[i];m.pop("questions");m["editorial_guard"]=w.GUARD[i];selected.append(m);r["draft_status"]="replay_held"
    result=dict(version=VERSION,run_id=run,head_sha=head,prior_review_blob=w.PINS29["review.json"],prior_composition_blob=PINS30["drafts.json"],cases=rows,robots_requests=4,page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False,model=h.provider.MODEL,model_status="not_requested",usage={},**h.FLAGS)
    if len(selected)!=4:result["replay_status"]="cohort_incomplete"
    else:
        raw=w.payload(selected);result.update(payload_sha256=p.digest(raw),payload_bytes=len(raw))
        if result["payload_sha256"]!=PAYLOAD_SHA or len(raw)!=PAYLOAD_BYTES:result["replay_status"]="payload_mismatch"
        else:
            result.update(replay_status="exact_payload",model_calls=1,model_status="held")
            for r in rows:r["draft_status"]="model_held"
            try:
                response=request(raw);result["response_sha256"]=p.digest(response)
                diag,usage,drafts=diagnose(response,selected);result.update(diagnostics=diag,usage=usage)
                if diag["stage"]=="accepted":
                    result["model_status"]="response_reviewed"
                    for row in rows:row.update(drafts[row["id"]])
                else:result["model_reason"]="response_or_contract_hold"
            except HTTPError as e:result["model_reason"]="http_"+str(e.code)
            except (URLError,OSError,TimeoutError):result["model_reason"]="transport_failure"
            except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):result["model_reason"]="diagnostic_or_transport_contract_hold"
    validate(result,cases,prior);return result
def check_diag(d):
    require(type(d) is dict and set(d)<={"stage","response_bytes","usage_shape","prompt_block_reason","candidate_count","finish_reason","part_count","text_part_count","thought_part_count","text_characters","json_issue","item_count","row_reasons"},"diagnostic fields")
    require(d["stage"] in STAGES and d["usage_shape"] in {"unobserved","absent","valid","invalid"},"diagnostic stage")
    for k in ("response_bytes","candidate_count","part_count","text_part_count","thought_part_count","text_characters","item_count"):
        if k in d:require(type(d[k]) is int and 0<=d[k]<=300000,"diagnostic count")
    if "finish_reason" in d:require(d["finish_reason"] in FINISH|{"missing","other_or_unknown"},"finish")
    if "prompt_block_reason" in d:require(d["prompt_block_reason"] in {"SAFETY","OTHER","BLOCKLIST","PROHIBITED_CONTENT","IMAGE_SAFETY","other_or_unknown"},"block")
    if "json_issue" in d:require(d["json_issue"] in {"duplicate_key","invalid_json"},"json issue")
    if "row_reasons" in d:require(set(d["row_reasons"])==set(h.IDS) and all(v in ROW_REASONS for v in d["row_reasons"].values()),"rows")
def validate(r,cases,prior):
    require(r["version"]==VERSION and r["prior_composition_blob"]==PINS30["drafts.json"],"version")
    extra={"prior_composition_blob","replay_status","diagnostics"}
    base={k:v for k,v in r.items() if k not in extra};base["version"]=w.VERSION
    rs=r["replay_status"];require(rs in {"cohort_incomplete","payload_mismatch","exact_payload"},"replay")
    count=sum(x["prior_body_match"] for x in r["cases"])
    require(set(r["usage"])<=USAGE and all(type(v) is int and v>=0 for v in r["usage"].values()),"usage")
    if rs=="exact_payload":
        require(count==4 and r["model_calls"]==1 and r["payload_sha256"]==PAYLOAD_SHA and r["payload_bytes"]==PAYLOAD_BYTES,"exact request")
        if "diagnostics" in r:
            check_diag(r["diagnostics"]);require(re.fullmatch("[a-f0-9]{64}",r["response_sha256"]) and (r["diagnostics"]["stage"]=="accepted")==(r["model_status"]=="response_reviewed"),"diagnostic binding")
        else:require(r["model_status"]=="held" and "model_reason" in r,"transport hold")
        w.validate(base,cases,prior);return
    require(r["model_calls"]==0 and r["model_status"]=="not_requested" and not r["usage"] and not ({"response_sha256","diagnostics","model_reason"}&set(r)),"no call")
    require((rs=="cohort_incomplete" and count<4 and not ({"payload_bytes","payload_sha256"}&set(r))) or (rs=="payload_mismatch" and count==4 and (r["payload_sha256"]!=PAYLOAD_SHA or r["payload_bytes"]!=PAYLOAD_BYTES)),"withhold")
    # Use original acquisition/row validator on a private validation-only projection.
    # Actual result always preserves zero model calls and replay_held. No projected request is archived.
    base["cases"]=[dict(x) for x in r["cases"]]
    for x in base["cases"]:
        if x["prior_body_match"]:
            require(x["draft_status"]=="replay_held" and "draft" not in x,"replay held")
            x["draft_status"]="model_held"
    if count:
        base.update(model_calls=1,model_status="held",payload_bytes=r.get("payload_bytes",1),payload_sha256=r.get("payload_sha256","0"*64))
    w.validate(base,cases,prior)
def summary(r):
    base=w.summary(r);base.update(prior_composition_blob=r["prior_composition_blob"],replay_status=r["replay_status"])
    if "diagnostics" in r:base["diagnostics"]=r["diagnostics"]
    if "model_reason" in r:base["model_reason"]=r["model_reason"]
    return base
def verify(folder,cases,prior):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"drafts.json").read_bytes())
    for n in ("drafts.json","summary.json"):
        b=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases,prior);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser();keys=("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30")
    for k in keys+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args()
    cases,prior=freeze(*(getattr(z,k) for k in keys))
    if z.preflight:print("4 sealed originals; exact prior payload only, up to 1 Gemini call");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"model key")
    os.umask(0o077);r=observe(cases,prior,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for k,b in docs.items():(z.output/k).write_bytes(b)
    verify(z.output,cases,prior);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
