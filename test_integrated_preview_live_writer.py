"""V58.13.4: single owner-approved unchanged D/Qwen Writer request.
Private frozen source/reference replay; one exact payload, no refetch/retry/reviewer/publication.
"""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch

import test_integrated_preview_fact_anchors as anchors
import test_writer_cloudflare_context_pair as adapter
import test_writer_cloudflare_context_resume as compat
import test_writer_real_event_batch_live as budget_model

VERSION="58.13.4"
PREP_RUN="51740169928"
PREP_HEAD="1a19129dbe9c0d2e5574e1e2ec016e6463e5040f"
RESERVE=5000
PAYLOAD_BYTES=11601
PAYLOAD_SHA="7b3929cf12087fb7ea1b06b59ecf53d3a946761616315943b805e49420af7bea"
BINDING="2c66f80e94e7f7946704994ef06851e69f0b2cc5ad063dc40d7afd1d5eb85728"
PACKET_SHA="bcc2055dd4f15bb0b38376b56724e152d5b0afad3711c7211ab2b2081cc6a990"
REFERENCE_SHA="56526c9bc81c0fd058f44f9a0d34baf4506f11d11c774147e1cfe0e4105b7d1f"
FILES={
 "writer-packet-private.json":("b661dc25e1eb9918da2c59597ac69cbc7cd45950fd3e0909c66982d52945cc46",8660),
 "critical-reference-private.json":("b39807701582e81788502043fd5579c6318ba80f8226b1d633b9a49e611008d2",4685),
 "fact-anchor-summary.json":("b9ff279cb55275a5f77c2f2526dc4048a92ca44dd117c68ef5a4b104b23ddc86",2657)
}
CODE_PINS={**anchors.PINS,
 "test_integrated_preview_fact_anchors.py":"132c467a558f052c4f2c996aa3e378d2d1809c4d",
 "test_writer_cloudflare_context_resume.py":"dbfc3894cdc58731a6abbfeca7377ced25f52b19",
 "test_writer_real_event_batch_live.py":"0213fb98caf03e363d27f74b786654d35dd5e121",
 "test_writer_single_event_contract.py":"db10ad18bced69cfb702ae575708e03804c24eb9"}
NEED,SHA,CANON,strict_json=anchors.NEED,anchors.SHA,anchors.CANON,anchors.strict_json

def validate_budget(value):
    NEED(isinstance(value,str) and re.fullmatch(r"(?:[5-9][0-9]{3}|10000)",value) is not None,"Confirm 5000–10000 remaining free Neurons")
    return int(value)

def exact_binding(b):
    NEED(b.arm=="baseline" and b.original.event==anchors.EVENT and adapter.from_original(b.arm,b.original)==b and
         len(b.payload)==PAYLOAD_BYTES and SHA(b.payload)==b.payload_sha256==PAYLOAD_SHA and b.binding_id==BINDING,
         "Exact authorized single request required")
    return b

def load_prepared(folder):
    NEED((folder/"run-id.txt").read_text()==PREP_RUN+"\n","Preparation reservation")
    m=strict_json((folder/"manifest.json").read_text())
    NEED(m.get("version")=="58.13.3" and m.get("run_id")==PREP_RUN and m.get("head_sha")==PREP_HEAD and
         m.get("source_run")==anchors.RUN and m.get("publication_authorized") is False,"Preparation manifest")
    NEED(m.get("files")=={k:{"sha256":v[0],"bytes":v[1]} for k,v in FILES.items()},"Manifest file census")
    d={}
    for f,(digest,size) in FILES.items():
        raw=(folder/f).read_bytes();NEED(len(raw)==size and SHA(raw)==digest,"Frozen preparation file mismatch")
        d[f]=strict_json(raw.decode("utf-8"))
    return d["fact-anchor-summary.json"],d["writer-packet-private.json"],d["critical-reference-private.json"]

def preflight(root,source,prepared):
    NEED(all(anchors.capture.discovery.git_blob(root/p)==v for p,v in CODE_PINS.items()),"Reviewed code changed")
    s,w,r=load_prepared(prepared)
    rebuild,writer,reference=anchors.prepare(*anchors.load_source(source),anchors.preflight(root))
    NEED(s=={**rebuild,"run_id":PREP_RUN,"head_sha":PREP_HEAD} and w==writer and r==reference,"Actual source/packet/reference replay")
    NEED(s["writer_packet_sha256"]==SHA(CANON(w))==PACKET_SHA and s["reference_sha256"]==SHA(CANON(r))==REFERENCE_SHA and
         s["critical_fact_reference_frozen"] is True and s["model_requests"]==0 and s["writer_authorized"] is False and
         s["semantic_evaluation_complete"] is False and s["publication_authorized"] is False,"Frozen authority/reference")
    b=exact_binding(adapter.from_original("baseline",anchors.contract.build(anchors.EVENT,"D_star",w["view"])))
    NEED(adapter.row_metadata(b)==s["binding"]==w["binding"] and b.binding_id==r["binding_id"],"Binding replay")
    NEED("assessment_hint" not in b.payload.decode() and "support_unit_ids" not in b.payload.decode() and
         anchors.capture.PLAN[1]["candidate_id"] not in b.payload.decode(),"Reference/held leakage")
    return b,s["held_case"]

def execute(b,budget,request,save):
    exact_binding(b)
    NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,"Confirmed planning budget")
    rows=[];save(rows,budget,"not_started")
    row={**adapter.row_metadata(b),"attempt":1,"outcome":"attempt_reserved","reserve_neurons":RESERVE,
         "remaining_planning_before":budget}
    rows.append(row);save(rows,budget,"attempt_reserved")
    start=time.monotonic();usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:
            row["outcome"]="response_bound"
        else:
            row["raw_response_base64"]=base64.b64encode(raw).decode("ascii")
            row["raw_response_sha256"]=SHA(raw)
            response=strict_json(raw.decode("utf-8"))
            usage=compat.response_usage(response);row["usage"]=usage
            row.update(compat.assess(b,response,b.binding_id))
    except HTTPError as err:row.update(outcome="http_error",http_status=err.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    row["seconds"]=round(time.monotonic()-start,3)
    debit=budget_model.debit_for(usage);row["planning_debit"]=debit
    left=None if debit is None else max(0,budget-debit)
    row["remaining_planning_after"]=left
    stop=row["outcome"] if row["outcome"]!="structurally_accepted" else (
        "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "complete")
    save(rows,left,stop);return rows,left,stop

def assemble(b,held,rid,head,budget,rows,left,stop):
    NEED(len(rows)<=1,"Single attempt ceiling")
    drafts=[{"event":r["event"],"draft":r["draft"],"draft_sha256":SHA(CANON(r["draft"]))} for r in rows if r["outcome"]=="structurally_accepted"]
    s={"version":VERSION,"run_id":rid,"head_sha":head,"preparation_run":PREP_RUN,"source_run":anchors.RUN,
       "model":adapter.MODEL,"provider":adapter.PROVIDER,"binding":adapter.row_metadata(b),
       "writer_packet_sha256":PACKET_SHA,"reference_sha256":REFERENCE_SHA,
       "request_ceiling":1,"attempts_reserved":len(rows),"structurally_accepted":len(drafts),"stop":stop,
       "initial_confirmed_planning_budget":budget,"per_call_planning_reserve":RESERVE,"usage_buffer_neurons":budget_model.USAGE_BUFFER,
       "remaining_planning_estimate":left,"billing_verified":False,"publisher_requests":0,"gemini_requests":0,"reviewer_requests":0,
       "held_case":held,"other_candidates_unselected":45,"semantic_evaluation_complete":False,"publication_authorized":False,
       "edition_preview_created":False,"code_pins":CODE_PINS,"rows":[compat.public_row(r) for r in rows]}
    return s,{"summary":s,"rows":rows},{"version":VERSION,"drafts":drafts,"held_case":held,"publication_authorized":False}

def run(root,source,prepared,out,reservation,confirmed,available):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and rid!=PREP_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text()==rid+"\n","Confirmed first-attempt reservation")
    budget=validate_budget(available)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    b,held=preflight(root,source,prepared);out.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        s,r,d=assemble(b,held,rid,head,budget,rows,left,stop)
        adapter.atomic(out/"reader-drafts.json",d)
        adapter.atomic(out/"writer-review-private.json",r)
        adapter.atomic(out/"writer-summary.json",s)
    rows,left,stop=execute(b,budget,lambda b:adapter.request_once(b,account,token),save)
    print("Writer attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    source=None;prepared=None;root=None
    @classmethod
    def setUpClass(cls):cls.b,cls.held=preflight(cls.root,cls.source,cls.prepared)
    def good(self,usage=True,wrapped=False):
        content=json.dumps(anchors.contract.Tests().draft())
        if wrapped:content="```json\n"+content+"\n```"
        x={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":content}}]}
        if usage:x["usage"]={"prompt_tokens":1000,"completion_tokens":500,"neurons":700}
        return x
    def go(self,raw,budget=5000):
        calls=[];saved=[]
        def req(b):calls.append(b);return raw
        rows,left,stop=execute(self.b,budget,req,lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual(calls,[self.b]);self.assertEqual([x[2] for x in saved],["not_started","attempt_reserved",stop])
        return rows,left,stop
    def test_exact_frozen_binding(self):self.assertEqual((self.b.binding_id,len(self.b.payload)),(BINDING,PAYLOAD_BYTES))
    def test_budget_range(self):
        self.assertEqual(validate_budget("5000"),5000);self.assertEqual(validate_budget("10000"),10000)
        for v in ("4500","4999","10001"," 5000","5000.0","",5000):
            with self.assertRaises(ValueError):validate_budget(v)
    def test_one_call_native(self):
        rows,left,stop=self.go(CANON(self.good()))
        self.assertEqual((rows[0]["outcome"],left,stop),("structurally_accepted",4200,"complete"))
        self.assertEqual(SHA(base64.b64decode(rows[0]["raw_response_base64"])),rows[0]["raw_response_sha256"])
    def test_exact_fence_compat(self):
        rows,_,stop=self.go(CANON(self.good(wrapped=True)))
        self.assertEqual((stop,rows[0]["normalization"]),("complete","single_json_markdown_fence"))
    def test_unverified_usage(self):
        rows,left,stop=self.go(CANON(self.good(False)))
        self.assertEqual((left,stop),(None,"usage_unverified"))
    def test_over_reserve(self):
        x=self.good();x["usage"]["neurons"]=6000
        _,left,stop=self.go(CANON(x));self.assertEqual((left,stop),(0,"usage_above_reserve"))
    def test_invalid_response_preserves_raw(self):
        rows,left,stop=self.go(b"{not json");self.assertEqual((left,stop),(None,"invalid_response"))
        self.assertEqual(base64.b64decode(rows[0]["raw_response_base64"]),b"{not json")
    def test_http_no_retry(self):
        calls=[]
        def req(b):calls.append(b);raise HTTPError("",408,"",{},None)
        rows,left,stop=execute(self.b,5000,req,lambda *a:None)
        self.assertEqual((len(calls),rows[0]["http_status"],left,stop),(1,408,None,"http_error"))
    def test_save_failure_prevents_request(self):
        def save(rows,left,stop):
            if stop=="attempt_reserved":raise OSError("archive")
        with self.assertRaises(OSError):execute(self.b,5000,lambda b:self.fail(),save)
    def test_exact_payload_required(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):execute(replace(self.b,payload=b"changed"),5000,lambda b:self.fail(),lambda *a:None)
    def test_below_reserve_no_call(self):
        with self.assertRaises(ValueError):execute(self.b,4999,lambda b:self.fail(),lambda *a:None)
    def test_public_redaction_and_held(self):
        rows,left,stop=self.go(CANON(self.good()))
        s,p,d=assemble(self.b,self.held,"1","a"*40,5000,rows,left,stop)
        self.assertNotIn("draft",s["rows"][0]);self.assertNotIn("raw_response_base64",s["rows"][0]);self.assertIn("raw_response_base64",p["rows"][0])
        self.assertEqual(len(d["drafts"]),1);self.assertEqual(s["held_case"]["registry_id"],47)
        self.assertFalse(s["semantic_evaluation_complete"]);self.assertFalse(s["publication_authorized"])
    def test_response_bound(self):
        rows,left,stop=self.go(b"x"*(adapter.MAX_RESPONSE+1));self.assertEqual((left,stop),(None,"response_bound"))

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--source",type=Path,required=True);p.add_argument("--prepared",type=Path,required=True)
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    a=p.parse_args()
    if a.self_test:
        Tests.root=a.root;Tests.source=a.source;Tests.prepared=a.prepared;unittest.main(argv=[__file__]);return
    if a.preflight:
        b,held=preflight(a.root,a.source,a.prepared)
        print(json.dumps({"binding":adapter.row_metadata(b),"reference_sha256":REFERENCE_SHA,"held_registry_id":held["registry_id"],
                          "per_call_planning_reserve":RESERVE,"model_requests":0}),flush=True);return
    NEED(a.output is not None and a.reservation is not None,"Output/reservation")
    run(a.root,a.source,a.prepared,a.output,a.reservation,a.confirmed,a.available_neurons)
if __name__=="__main__":main()
