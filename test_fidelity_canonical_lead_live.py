"""V59.5.2 one matched live canonical lead request, held for manual review."""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
import test_fidelity_canonical_lead as contract

writer,focused=contract.writer,contract.focused
NEED,SHA,CANON,strict_json=contract.NEED,contract.SHA,contract.CANON,contract.strict_json
adapter,compat,budget_model=writer.adapter,writer.compat,writer.budget_model
VERSION="59.5.2"
PREP_RUN="51795909481"
PREP_HEAD="4df7a04d72c9bda7bd4230e166a251c7b243a0eb"
MANIFEST="a11e767fb837b607c471190bb39eb9b6fb6940d93d0572b3d21acbda5524cfc8"
FILES={"canonical-packet-private.json":("4ae0edf3c3821a17e38748fecc620113da66c19dae5ca4dfbe332a2b966e7c84",13979),
       "canonical-summary.json":("23ba83a38830ab1758c290f8b716d13315bbcceadaefd0ffa262ffe099337ca5",1306)}
PINS={"test_fidelity_canonical_lead.py":"51bc672e3092d23f5980923d2e2182a14a546401"}
RESERVE=writer.RESERVE
validate_budget=writer.validate_budget

def exact(b,baseline):
    contract.exact(b)
    NEED(isinstance(baseline,dict) and SHA(CANON(baseline))==focused.DRAFT and baseline["id"]==b.event,"Exact baseline draft")
    return b

def preflight(root,source,prepared,actual,assessment,prior,replay,canonical_actual,canonical_replay):
    NEED(all(writer.anchors.capture.discovery.git_blob(root/p)==v for p,v in PINS.items()),"Reviewed canonical dependency drift")
    b,scope=contract.preflight(root,source,prepared,actual,assessment,prior,replay)
    m,d=writer.pinned(canonical_actual,MANIFEST,FILES)
    NEED(m["run_id"]==PREP_RUN and m["head_sha"]==PREP_HEAD and m["publication_authorized"] is False and
         (canonical_actual/"run-id.txt").read_text()==PREP_RUN+"\n","Actual preparation identity")
    NEED(all((canonical_actual/f).read_bytes()==(canonical_replay/f).read_bytes() for f in FILES),"Exact preparation replay")
    s,p=contract.assemble(b,scope)
    NEED(d["canonical-summary.json"]==s and d["canonical-packet-private.json"]==p and
         s["writer_authorized"] is False and p["writer_authorized"] is False and
         s["source_requests"]==s["model_requests"]==0 and p["candidate_payload"].encode()==b.payload,"Prepared candidate match")
    # Prior exact raw/normalized draft replay has already been checked by contract.preflight.
    baseline=strict_json((actual/"reader-drafts.json").read_text())["drafts"][0]["draft"]
    NEED(SHA(CANON(baseline))==focused.DRAFT,"Frozen comparison baseline")
    return exact(b,baseline),scope,baseline

def request_once(b,account,token):
    contract.exact(b)
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing Workers AI credentials")
    url=f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
    req=Request(url,data=b.payload,headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with build_opener(adapter.NoRedirect()).open(req,timeout=150) as response:
        return response.read(adapter.MAX_RESPONSE+1)

def execute(b,baseline,budget,request,save):
    exact(b,baseline)
    NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,"Confirmed planning budget")
    rows=[];save(rows,budget,"not_started")
    row={"attempt":1,"outcome":"attempt_reserved","reserve_neurons":RESERVE,"remaining_planning_before":budget,
         "candidate_binding_id":b.binding_id,"candidate_payload_sha256":b.payload_sha256}
    rows.append(row);save(rows,budget,"attempt_reserved")
    start=time.monotonic();usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:
            row["outcome"]="response_bound"
            if isinstance(raw,bytes):row["bounded_response_bytes"]=len(raw)
        else:
            row["raw_response_base64"]=base64.b64encode(raw).decode("ascii");row["raw_response_sha256"]=SHA(raw)
            response=strict_json(raw.decode("utf-8"))
            usage=compat.response_usage(response);row["usage"]=usage
            row.update(contract.assess(b,response,b.binding_id))
            if row["outcome"]=="structurally_accepted":
                # Actual candidate shadow check; this is not browser or production acceptance.
                home,story=contract.render_shadow(row)
                NEED(contract.ReadLead(home).leads==contract.ReadLead(story).leads==[row["draft"]["summary"]],"Actual shadow lead identity")
                row["shadow_lead_identity_verified"]=True
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    row["seconds"]=round(time.monotonic()-start,3)
    debit=budget_model.debit_for(usage);left=None if debit is None else max(0,budget-debit)
    row.update(planning_debit=debit,remaining_planning_after=left)
    stop=row["outcome"] if row["outcome"]!="structurally_accepted" else (
         "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "complete")
    save(rows,left,stop);return rows,left,stop

def assemble(b,scope,baseline,rid,head,budget,rows,left,stop):
    exact(b,baseline);NEED(len(rows)<=1,"One attempt ceiling")
    accepted=[r for r in rows if r["outcome"]=="structurally_accepted"]
    pair={"version":VERSION,"event":b.event,"baseline":{"run_id":focused.WRITER_RUN,"draft_sha256":focused.DRAFT,"draft":baseline},
          "candidate":None,"publication_authorized":False,"semantic_evaluation_complete":False}
    if accepted:
        r=accepted[0];NEED(r["publication_authorized"] is False and r["shadow_lead_identity_verified"] is True,"Held candidate only")
        pair["candidate"]={"draft_sha256":SHA(CANON(r["draft"])),"draft":r["draft"],"canonical_output":r["decoded"],"disposition":r["disposition"]}
    # Explicit allowlist: no raw, source, decoded, original or candidate prose in public artifact.
    safe_keys=("attempt","outcome","reserve_neurons","remaining_planning_before","candidate_binding_id","candidate_payload_sha256",
               "http_status","error_type","normalization","usage","seconds","planning_debit","remaining_planning_after","bounded_response_bytes",
               "lead_sha256","continuation_sha256","exact_lead_repeated_in_continuation","continuation_present","disposition","shadow_lead_identity_verified")
    s={"version":VERSION,"run_id":rid,"head_sha":head,**scope,"event":b.event,"preparation_run":PREP_RUN,"baseline_writer_run":focused.WRITER_RUN,
       "baseline_draft_sha256":focused.DRAFT,"baseline_binding_id":b.baseline_binding_id,"baseline_payload_sha256":b.baseline_payload_sha256,
       "candidate_binding_id":b.binding_id,"candidate_payload_sha256":b.payload_sha256,"candidate_payload_bytes":len(b.payload),
       "model":adapter.MODEL,"provider":adapter.PROVIDER,"request_ceiling":1,"attempts_reserved":len(rows),"structurally_accepted":len(accepted),
       "stop":stop,"initial_confirmed_planning_budget":budget,"per_call_planning_reserve":RESERVE,
       "usage_buffer_neurons":budget_model.USAGE_BUFFER,"remaining_planning_estimate":left,"billing_verified":False,
       "source_requests":0,"publisher_requests":0,"baseline_requests":0,"reviewer_requests":0,"semantic_evaluation_complete":False,
       "publication_authorized":False,"rank_authorized":False,"catchup_authorized":False,"original_held":True,"production_changed":False,
       "code_pins":PINS,"rows":[{k:r[k] for k in safe_keys if k in r} for r in rows]}
    return s,{"summary":s,"rows":rows},pair

def run(args,b,scope,baseline):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(args.confirmed and rid.isdigit() and rid not in (PREP_RUN,focused.WRITER_RUN) and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         args.reservation is not None and args.reservation.read_text()==rid+"\n","Confirmed first-attempt reservation")
    budget=validate_budget(args.available_neurons)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing Workers AI credentials")
    NEED(args.output is not None,"Private output required")
    args.output.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        s,p,pair=assemble(b,scope,baseline,rid,head,budget,rows,left,stop)
        adapter.atomic(args.output/"canonical-live-private.json",p)
        adapter.atomic(args.output/"canonical-live-summary.json",s)
        adapter.atomic(args.output/"canonical-reader-pair.json",pair)
    rows,left,stop=execute(b,baseline,budget,lambda b:request_once(b,account,token),save)
    print("Canonical Writer attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    b=None;scope=None;baseline=None
    def response(self,usage=True,wrapped=False,change=None):
        p=contract.Tests().fixture()
        if change:p.update(change)
        raw=json.dumps(p,ensure_ascii=False)
        if wrapped:raw="\x60\x60\x60json\n"+raw+"\n\x60\x60\x60"
        x={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":raw}}]}
        if usage:x["usage"]={"prompt_tokens":1000,"completion_tokens":500,"neurons":700}
        return x
    def go(self,raw,budget=5000):
        calls=[];saved=[]
        def req(b):calls.append(b);return raw
        rows,left,stop=execute(self.b,self.baseline,budget,req,lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual(calls,[self.b]);self.assertEqual([x[2] for x in saved],["not_started","attempt_reserved",stop])
        return rows,left,stop
    def test_exact_prepared(self):self.assertEqual(exact(self.b,self.baseline),self.b)
    def test_budget_range(self):
        self.assertEqual(validate_budget("5000"),5000);self.assertEqual(validate_budget("10000"),10000)
        for v in ("4999","10001"," 5000","5000.0","",5000):
            with self.assertRaises(ValueError):validate_budget(v)
    def test_one_native(self):
        rows,left,stop=self.go(CANON(self.response()))
        self.assertEqual((rows[0]["outcome"],left,stop),("structurally_accepted",4200,"complete"))
        self.assertTrue(rows[0]["shadow_lead_identity_verified"]);self.assertFalse(rows[0]["publication_authorized"])
        self.assertEqual(SHA(base64.b64decode(rows[0]["raw_response_base64"])),rows[0]["raw_response_sha256"])
    def test_fenced(self):
        rows,_,stop=self.go(CANON(self.response(wrapped=True)))
        self.assertEqual((stop,rows[0]["normalization"]),("complete","single_json_markdown_fence"))
    def test_missing_usage(self):
        _,left,stop=self.go(CANON(self.response(False)));self.assertEqual((left,stop),(None,"usage_unverified"))
    def test_over_reserve(self):
        r=self.response();r["usage"]["neurons"]=6000
        _,left,stop=self.go(CANON(r));self.assertEqual((left,stop),(0,"usage_above_reserve"))
    def test_invalid_json_retained(self):
        rows,left,stop=self.go(b"{no json");self.assertEqual((left,stop),(None,"invalid_response"))
        self.assertEqual(base64.b64decode(rows[0]["raw_response_base64"]),b"{no json")
    def test_invalid_schema_retained(self):
        rows,_,stop=self.go(CANON(self.response(change={"summary":"extra"})))
        self.assertEqual(stop,"invalid_response");self.assertIn("raw_response_base64",rows[0])
    def test_exact_duplicate_held(self):
        rows,_,stop=self.go(CANON(self.response(change={"lead":"甲。","body_continuation":"甲。"})))
        self.assertEqual((stop,rows[0]["disposition"]),("complete","held_exact_duplicate"))
    def test_lead_only_held(self):
        rows,_,stop=self.go(CANON(self.response(change={"body_continuation":""})))
        self.assertEqual((stop,rows[0]["disposition"]),("complete","held_lead_only"))
    def test_response_bound(self):
        rows,_,stop=self.go(b"x"*(adapter.MAX_RESPONSE+1));self.assertEqual(stop,"response_bound");self.assertNotIn("raw_response_base64",rows[0])
    def test_http_no_retry(self):
        calls=[]
        def req(b):calls.append(b);raise HTTPError("fixture",429,"",{},None)
        rows,left,stop=execute(self.b,self.baseline,5000,req,lambda *a:None)
        self.assertEqual((len(calls),rows[0]["http_status"],left,stop),(1,429,None,"http_error"))
    def test_transport_no_retry(self):
        calls=[]
        def req(b):calls.append(b);raise URLError("fixture")
        _,left,stop=execute(self.b,self.baseline,5000,req,lambda *a:None)
        self.assertEqual((len(calls),left,stop),(1,None,"transport_failure"))
    def test_save_failure_no_call(self):
        def save(rows,left,stop):
            if stop=="attempt_reserved":raise OSError("fixture")
        with self.assertRaises(OSError):execute(self.b,self.baseline,5000,lambda b:self.fail(),save)
    def test_bad_budget_no_call(self):
        with self.assertRaises(ValueError):execute(self.b,self.baseline,4999,lambda b:self.fail(),lambda *a:None)
    def test_changed_candidate_no_call(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):execute(replace(self.b,payload=b"changed"),self.baseline,5000,lambda b:self.fail(),lambda *a:None)
    def test_changed_baseline_no_call(self):
        bad=copy.deepcopy(self.baseline);bad["summary"]="changed"
        with self.assertRaises(ValueError):execute(self.b,bad,5000,lambda b:self.fail(),lambda *a:None)
    def test_redaction_and_pair(self):
        rows,left,stop=self.go(CANON(self.response()))
        s,p,pair=assemble(self.b,self.scope,self.baseline,"1","a"*40,5000,rows,left,stop)
        for k in ("raw_response_base64","raw_response_sha256","draft","decoded"):
            self.assertNotIn(k,s["rows"][0])
        self.assertIn("raw_response_base64",p["rows"][0]);self.assertEqual(pair["baseline"]["draft"],self.baseline)
        self.assertEqual(pair["candidate"]["draft"]["summary"],pair["candidate"]["canonical_output"]["lead"])
        self.assertFalse(s["publication_authorized"]);self.assertFalse(s["semantic_evaluation_complete"])
        self.assertEqual((s["source_requests"],s["baseline_requests"],s["reviewer_requests"]),(0,0,0))
    def test_failed_pair_no_candidate(self):
        rows,left,stop=self.go(b"bad")
        s,_,p=assemble(self.b,self.scope,self.baseline,"1","a"*40,5000,rows,left,stop)
        self.assertIsNone(p["candidate"]);self.assertEqual(s["structurally_accepted"],0)

def main():
    p=argparse.ArgumentParser()
    for name in ("source","prepared","actual","assessment","prior","replay","canonical-actual","canonical-replay"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons");p.add_argument("--reservation",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    NEED(not(a.self_test and a.preflight),"Choose offline mode")
    b,scope,baseline=preflight(Path("."),a.source,a.prepared,a.actual,a.assessment,a.prior,a.replay,a.canonical_actual,a.canonical_replay)
    if a.self_test:
        Tests.b,Tests.scope,Tests.baseline=b,scope,baseline
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        if not result.wasSuccessful():raise SystemExit(1)
    elif a.preflight:print(json.dumps({"version":VERSION,"candidate_binding_id":b.binding_id,"candidate_payload_bytes":len(b.payload),"baseline_draft_sha256":focused.DRAFT,"model_requests":0,"publication_authorized":False}))
    else:run(a,b,scope,baseline)
if __name__=="__main__":main()
