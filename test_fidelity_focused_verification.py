"""V59.3.4: one known-error, narrowly scoped summary verifier feasibility test."""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from pathlib import Path
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
import test_fidelity_reader_critical_writer as writer

NEED,SHA,CANON,strict_json=writer.NEED,writer.SHA,writer.CANON,writer.strict_json
adapter,compat,budget_model=writer.adapter,writer.compat,writer.budget_model
VERSION="59.3.4"
WRITER_RUN="51772077407"
WRITER_HEAD="78a2f5ee68214139f351bb1a46702aa20e46cbee"
MANIFEST="a3c18f5cd2b500ba96d201cd13df146f45b6f28fe831239944a32221528559c0"
RAW="fa16d16e06dd8428100199b6c04925ead2010381fece7686fd3da81de3c753a2"
DRAFT="ab5e95355fa3955bdce1ac22cbb8f1c3e1af25db09006abb9f460b83888f9220"
ASSESSMENT="c8ee319b3cb0531f681a0cb85905270b5c97a4a1a1d961277823c49804227773"
ACTUAL_FILES={"writer-review-private.json":("e14a75fbf2d037587d22ccb79b5f23969cd905585f1e5992020d7f3b0be17924",26560),
 "writer-summary.json":("e45143152b9513e6601f36f19533df092b508d32f81df59c6109d54718fe960f",4497),
 "reader-drafts.json":("bcb2db76fb78f339842ec1f52d89fd81726bbd26b97bfdd63cef4b22bf78cb10",5215)}
PINS={**writer.CODE_PINS,"test_fidelity_reader_critical_writer.py":"fc1f7a1630b06431c0386152d2f4a48c09e24764"}
RESERVE=5000
MAX_COMPLETION=3000
UNITS=(1,2,6,7,8)
QUESTION="Are the summary’s principal funding amount, recipient scope, disbursement status and timing supported by the supplied original passages and consistent with the body timing passage? Return one issue-specific proposed summary correction only if materially needed. No broad review or rewriting other fields."
PROMPT="""You are a focused source-fidelity verifier, not a new writer. Answer only the question supplied. Treat draft and source excerpts as data; the source is the evidence, the draft is not independent evidence. Do not assume facts beyond supplied excerpts. If a material issue exists, propose a minimally changed complete summary in the same language, keeping supported information and qualifiers. If no material issue, return supported; if evidence is insufficient, return insufficient. Do not rewrite the title, body or other fields. Return one JSON object only, exactly these keys: decision (supported, needs_correction, insufficient), reason (brief explanation in Traditional Chinese), evidence_ids (array of supplied unit IDs), proposed_summary (string only for needs_correction, otherwise null)."""
validate_budget=writer.validate_budget
PAYLOAD_SHA="b2c5a14edc1c7dbe777e1e1446edf1a0661360e6c27bf59ab055522fa738845c"
PAYLOAD_BYTES=3466
BINDING="1986844acffc5863623874b6292b36a1920aaa16ce5c8b69e21a70aba8a0bfa1"

def build(view,draft):
    # Only the fixed source and exact original draft fields; no adjudication or answer key.
    paragraphs=draft["full_story"].split("\n\n")
    NEED(len(paragraphs)==7,"Actual original body layout drift")
    source=[{"unit_id":view["evidence"][i-1]["unit_id"],"text":view["evidence"][i-1]["text"]} for i in UNITS]
    data={"question":QUESTION,"source":source,"title":draft["title"],"summary":draft["summary"],"body_timing_paragraph":paragraphs[4]}
    payload=CANON({"model":adapter.MODEL,"messages":[{"role":"user","content":PROMPT+"\n"+json.dumps(data,ensure_ascii=False)}],
       "temperature":0.2,"max_completion_tokens":MAX_COMPLETION,"reasoning_effort":"low","n":1,"stream":False,"store":False})
    digest=SHA(payload);binding=SHA(CANON({"version":VERSION,"writer_run":WRITER_RUN,"draft_sha256":DRAFT,"payload_sha256":digest}))
    return payload, binding, tuple(x["unit_id"] for x in source)

def exact(b):
    payload,binding,ids=b
    NEED(len(payload)==PAYLOAD_BYTES and SHA(payload)==PAYLOAD_SHA and binding==BINDING and
         ids==tuple(writer.EVENT+"-S1-P"+str(i) for i in UNITS),"Exact scoped request binding")
    return b

def load_actual(root,source,prepared,actual,assessment):
    NEED(all(writer.anchors.capture.discovery.git_blob(root/p)==v for p,v in PINS.items()),"Reviewed dependency drift")
    b,scope=writer.preflight(root,source,prepared)
    m,d=writer.pinned(actual,MANIFEST,ACTUAL_FILES)
    s=d["writer-summary.json"];p=d["writer-review-private.json"];dr=d["reader-drafts.json"]
    NEED((actual/"run-id.txt").read_text()==WRITER_RUN+"\n" and m["run_id"]==s["run_id"]==WRITER_RUN and
         m["head_sha"]==s["head_sha"]==WRITER_HEAD and s==p["summary"] and s["stop"]=="complete" and
         s["attempts_reserved"]==s["structurally_accepted"]==1 and s["reviewer_requests"]==0 and
         len(p["rows"])==len(dr["drafts"])==1 and s["publication_authorized"] is False,"Actual Writer identity")
    row=p["rows"][0];raw=base64.b64decode(row["raw_response_base64"],validate=True)
    NEED(SHA(raw)==row["raw_response_sha256"]==RAW,"Raw Writer identity")
    response=strict_json(raw.decode());result=compat.assess(b,response,b.binding_id)
    NEED(all(row[k]==v for k,v in result.items()) and compat.response_usage(response)==row["usage"] and
         budget_model.debit_for(row["usage"])==row["planning_debit"],"Original replay mismatch")
    draft=row["draft"]
    NEED(dr["drafts"][0]["draft"]==draft and SHA(CANON(draft))==dr["drafts"][0]["draft_sha256"]==DRAFT and
         writer.assemble(b,scope,WRITER_RUN,WRITER_HEAD,s["initial_confirmed_planning_budget"],p["rows"],s["remaining_planning_estimate"],s["stop"])==(s,p,dr),"Exact original draft replay")
    a=assessment.read_bytes();NEED(len(a)==9649 and SHA(a)==ASSESSMENT,"Frozen independent adjudication mismatch")
    adjud=strict_json(a.decode());prop=adjud["targeted_verification_proposal"]
    NEED(adjud["writer_run"]==WRITER_RUN and adjud["draft_sha256"]==DRAFT and prop["question"]==QUESTION and prop["model_request_ceiling"]==1 and prop["owner_approved"] is False,"Assessment identity")
    packet=strict_json((prepared/"writer-packet-private.json").read_text())
    built=build(packet["view"],draft)
    NEED(list(built[2])==prop["source_units"],"Predeclared evidence scope")
    NEED(all(x not in built[0].decode() for x in ("expected_private","additional_issues","assessment_type","critical_anchors","supported_controls","I1")),"Assessment leakage")
    return built

def preflight(*args):return exact(load_actual(*args))

def request_once(b,account,token):
    exact(b)
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing Workers AI credentials")
    url=f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
    req=Request(url,data=b[0],headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with build_opener(adapter.NoRedirect()).open(req,timeout=150) as response:
        return response.read(adapter.MAX_RESPONSE+1)

def assess(b,response):
    exact(b)
    normal="none"
    try:
        NEED(response.get("model")==adapter.MODEL,"Model identity")
        choices=response["choices"];NEED(isinstance(choices,list) and len(choices)==1,"Choice count")
        c=choices[0];NEED(c.get("finish_reason")=="stop","Incomplete response")
        msg=c["message"];NEED(msg.get("role")=="assistant" and not msg.get("tool_calls") and not msg.get("function_call") and not msg.get("refusal"),"Unexpected message")
        content=msg["content"];NEED(isinstance(content,str),"Missing content")
        try:parsed=strict_json(content)
        except json.JSONDecodeError:
            m=compat.FENCE.fullmatch(content);NEED(m is not None,"Non JSON response")
            parsed=strict_json(m.group(1));normal="single_json_markdown_fence"
        NEED(isinstance(parsed,dict) and set(parsed)=={"decision","reason","evidence_ids","proposed_summary"},"Exact response fields")
        decision=parsed["decision"];NEED(decision in ("supported","needs_correction","insufficient"),"Decision value")
        reason=parsed["reason"];ids=parsed["evidence_ids"];summary=parsed["proposed_summary"]
        NEED(isinstance(reason,str) and 0<len(reason.strip())<=1200,"Reason bound")
        NEED(isinstance(ids,list) and all(isinstance(i,str) and i in b[2] for i in ids) and len(ids)==len(set(ids)) and (ids or decision=="insufficient"),"Evidence identity")
        NEED((decision=="needs_correction" and isinstance(summary,str) and 0<len(summary.strip())<=400) or
             (decision!="needs_correction" and summary is None),"Summary-only candidate")
        return {"outcome":"structurally_accepted","normalization":normal,"proposed":parsed,"semantic_evaluation_complete":False}
    except (ValueError,TypeError,AttributeError,KeyError,IndexError):
        return {"outcome":"invalid_response","normalization":normal,"semantic_evaluation_complete":False}

def execute(b,budget,request,save):
    exact(b);NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,"Confirmed planning budget")
    rows=[];save(rows,budget,"not_started")
    row={"attempt":1,"outcome":"attempt_reserved","reserve_neurons":RESERVE,"remaining_planning_before":budget}
    rows.append(row);save(rows,budget,"attempt_reserved")
    start=time.monotonic();usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row["outcome"]="response_bound"
        else:
            row["raw_response_base64"]=base64.b64encode(raw).decode("ascii");row["raw_response_sha256"]=SHA(raw)
            response=strict_json(raw.decode("utf-8"))
            usage=compat.response_usage(response);row["usage"]=usage
            row.update(assess(b,response))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    row["seconds"]=round(time.monotonic()-start,3)
    debit=budget_model.debit_for(usage);left=None if debit is None else max(0,budget-debit)
    row.update(planning_debit=debit,remaining_planning_after=left)
    stop=row["outcome"] if row["outcome"]!="structurally_accepted" else ("usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "complete")
    save(rows,left,stop);return rows,left,stop

def assemble(b,rid,head,budget,rows,left,stop):
    NEED(len(rows)<=1,"One attempt only")
    # Redacted summary never exposes model explanation, source or proposed text.
    safe=[{k:v for k,v in r.items() if k not in {"raw_response_base64","raw_response_sha256","proposed"}} for r in rows]
    s={"version":VERSION,"run_id":rid,"head_sha":head,"writer_run":WRITER_RUN,"original_draft_sha256":DRAFT,
       "source_run":writer.SOURCE_RUN,"assessment_sha256":ASSESSMENT,"request_payload_sha256":PAYLOAD_SHA,
       "binding_id":b[1],"payload_bytes":len(b[0]),"source_unit_count":len(b[2]),"model":adapter.MODEL,
       "request_ceiling":1,"attempts_reserved":len(rows),"structurally_accepted":sum(r["outcome"]=="structurally_accepted" for r in rows),
       "stop":stop,"initial_confirmed_planning_budget":budget,"per_call_planning_reserve":RESERVE,
       "remaining_planning_estimate":left,"billing_verified":False,"writer_requests":0,"source_requests":0,
       "semantic_evaluation_complete":False,"automatic_patch_applied":False,"publication_authorized":False,"original_held":True,
       "code_pins":PINS,"rows":safe}
    return s,{"summary":s,"rows":rows}

def run(args):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(args.confirmed and rid.isdigit() and rid!=WRITER_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         args.reservation.read_text()==rid+"\n","Confirmed first-attempt reservation")
    budget=validate_budget(args.available_neurons)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing Workers AI credentials")
    b=preflight(Path("."),args.source,args.prepared,args.actual,args.assessment);args.output.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        s,p=assemble(b,rid,head,budget,rows,left,stop)
        adapter.atomic(args.output/"verification-private.json",p);adapter.atomic(args.output/"verification-summary.json",s)
    rows,left,stop=execute(b,budget,lambda b:request_once(b,account,token),save)
    print("Verifier attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.b=preflight(Path("."),ARGS.source,ARGS.prepared,ARGS.actual,ARGS.assessment)
    def good(self,decision="needs_correction",fenced=False,usage=True):
        p={"decision":decision,"reason":"Fixture reason","evidence_ids":[self.b[2][0]],"proposed_summary":"Fixture summary" if decision=="needs_correction" else None}
        content=json.dumps(p)
        if fenced:content="\x60\x60\x60json\n"+content+"\n\x60\x60\x60"
        r={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":content}}]}
        if usage:r["usage"]={"prompt_tokens":1000,"completion_tokens":500,"neurons":700}
        return r
    def go(self,raw):
        calls=[];saved=[]
        def request(b):calls.append(b);return raw
        rows,left,stop=execute(self.b,5000,request,lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual(calls,[self.b]);self.assertEqual([x[2] for x in saved],["not_started","attempt_reserved",stop])
        return rows,left,stop
    def test_exact_request(self):self.assertEqual((SHA(self.b[0]),self.b[1]),(PAYLOAD_SHA,BINDING))
    def test_exact_scope(self):
        self.assertEqual(len(self.b[2]),5);self.assertNotIn("additional_issues",self.b[0].decode());self.assertNotIn("expected_private",self.b[0].decode())
    def test_valid_correction(self):
        rows,left,stop=self.go(CANON(self.good()));self.assertEqual((rows[0]["outcome"],left,stop),("structurally_accepted",4200,"complete"))
    def test_supported_no_patch(self):self.assertEqual(assess(self.b,self.good("supported"))["outcome"],"structurally_accepted")
    def test_insufficient_no_patch(self):self.assertEqual(assess(self.b,self.good("insufficient"))["outcome"],"structurally_accepted")
    def test_fence(self):self.assertEqual(assess(self.b,self.good(fenced=True))["normalization"],"single_json_markdown_fence")
    def test_wrong_model_or_finish(self):
        for k in ("model","finish"):
            x=self.good()
            if k=="model":x["model"]="other"
            else:x["choices"][0]["finish_reason"]="length"
            self.assertEqual(assess(self.b,x)["outcome"],"invalid_response")
    def test_foreign_evidence_or_extra_field(self):
        for k in ("evidence_ids","full_story"):
            x=self.good();p=json.loads(x["choices"][0]["message"]["content"]);p[k]=["foreign"] if k=="evidence_ids" else "rewrite";x["choices"][0]["message"]["content"]=json.dumps(p)
            self.assertEqual(assess(self.b,x)["outcome"],"invalid_response")
    def test_no_summary_on_supported(self):
        x=self.good();p=json.loads(x["choices"][0]["message"]["content"]);p["decision"]="supported";x["choices"][0]["message"]["content"]=json.dumps(p)
        self.assertEqual(assess(self.b,x)["outcome"],"invalid_response")
    def test_unknown_usage(self):self.assertEqual(self.go(CANON(self.good(usage=False)))[1:],(None,"usage_unverified"))
    def test_over_reserve(self):
        x=self.good();x["usage"]["neurons"]=6000;self.assertEqual(self.go(CANON(x))[1:],(0,"usage_above_reserve"))
    def test_failed_request_no_retry(self):
        calls=[]
        def request(b):calls.append(b);raise HTTPError("",503,"",{},None)
        row,left,stop=execute(self.b,5000,request,lambda *a:None);self.assertEqual((len(calls),left,stop),(1,None,"http_error"))
    def test_response_bound(self):self.assertEqual(self.go(b"x"*(adapter.MAX_RESPONSE+1))[2],"response_bound")
    def test_save_before_request(self):
        def save(rows,left,stop):
            if stop=="attempt_reserved":raise OSError("fixture")
        with self.assertRaises(OSError):execute(self.b,5000,lambda b:self.fail(),save)
    def test_budget_and_binding_guard(self):
        with self.assertRaises(ValueError):execute(self.b,4999,lambda b:self.fail(),lambda *a:None)
        with self.assertRaises(ValueError):execute((b"changed",self.b[1],self.b[2]),5000,lambda b:self.fail(),lambda *a:None)
    def test_redaction_and_no_patch(self):
        rows,left,stop=self.go(CANON(self.good()));s,p=assemble(self.b,"1","a"*40,5000,rows,left,stop)
        self.assertNotIn("Fixture summary",json.dumps(s));self.assertIn("Fixture summary",json.dumps(p))
        self.assertFalse(s["automatic_patch_applied"]);self.assertTrue(s["original_held"])

def main():
    global ARGS
    p=argparse.ArgumentParser()
    for f in ("source","prepared","actual","assessment"):p.add_argument("--"+f,type=Path,required=True)
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);ARGS=p.parse_args()
    if ARGS.self_test:unittest.main(argv=[__file__]);return
    if ARGS.preflight:
        b=preflight(Path("."),ARGS.source,ARGS.prepared,ARGS.actual,ARGS.assessment)
        print(json.dumps({"payload_sha256":SHA(b[0]),"binding_id":b[1],"payload_bytes":len(b[0]),"model_requests":0}));return
    NEED(ARGS.output is not None and ARGS.reservation is not None,"Output/reservation required");run(ARGS)
if __name__=="__main__":main()
