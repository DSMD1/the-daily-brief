"""V59.3.3 single prospective D/Qwen Writer request; no second reviewer or retry."""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_integrated_preview_live_writer as prior
import test_fidelity_reader_critical_screen as screen
anchors,adapter,compat,budget_model=prior.anchors,prior.adapter,prior.compat,prior.budget_model
NEED,SHA,CANON,strict_json=prior.NEED,prior.SHA,prior.CANON,prior.strict_json
VERSION="59.3.3"
SOURCE_RUN="51769009147"
SOURCE_HEAD="6632efd741942f200da340a078f5e626053c7bc1"
EVENT="UK-DERELICT-BUILDINGS-FUND"
RESERVE=5000
PAYLOAD_BYTES=12155
PAYLOAD_SHA="daf6afbb48a5cf3245d4370d8f412644909c367a4dea3ddc52fc52940b107918"
BINDING="7c431aa49d4c3a639f6484a273aad8145214a2490e039c97684e45bee25f803e"
BODY="485f8427b9242dc4b2dff21550b876a738c0ed09c4f166c63bc07e3820451d0e"
SOURCE_MANIFEST="a1f4a1fdbc8b1f0ae299f77cb93376bba1fb4786b0acd6e42b35f49ff5998365"
REFERENCE_MANIFEST="90c02a3b67cc78dfbd52928dd9d6b9e73304eadfa84c60b1481c57b32499b05e"
FILES={"writer-packet-private.json":("abdeb2669ec36c7daef90eaed377bc9a2caaa7f663e540c351e913261f529efe",12222),
       "critical-reference-private.json":("47ccd0740184469b791cc20c03560dd78e39165928b9a23525a44eae4681e568",7080)}
SOURCE_FILES={"source-private.json":("7365ebdb73479147f3fd77bc761701f907404633d0ecb26a20ab1a04b9b2b936",13311),
              "source-summary.json":("74c9500d6241975397e171d6e03b2a4be581e32e39d61d439ce28994c436e88a",2290)}
CODE_PINS={**prior.CODE_PINS,**screen.PINS,
 "test_fidelity_reader_critical_screen.py":"28da8e61ca02489ab94a163adfa8b33122be8a73",
 "test_integrated_preview_live_writer.py":"ce04dec0aea2ded382e9320420a1533a1ee7d069"}
validate_budget=prior.validate_budget

def exact_binding(b):
    NEED(b.arm=="baseline" and b.original.event==EVENT and adapter.from_original(b.arm,b.original)==b and
         len(b.payload)==PAYLOAD_BYTES and SHA(b.payload)==b.payload_sha256==PAYLOAD_SHA and b.binding_id==BINDING,
         "Exact prospective single request required")
    return b

def pinned(folder,manifest_sha,files):
    raw=(folder/"manifest.json").read_bytes();NEED(SHA(raw)==manifest_sha,"Manifest hash mismatch")
    m=strict_json(raw.decode())
    NEED(m["files"]=={k:{"sha256":v[0],"bytes":v[1]} for k,v in files.items()},"Manifest file census")
    data={}
    for f,(digest,size) in files.items():
        b=(folder/f).read_bytes();NEED(len(b)==size and SHA(b)==digest,"Frozen file mismatch")
        data[f]=strict_json(b.decode())
    return m,data

def rebuild_view(c):
    inv=anchors.capture.prior.ParagraphInventory();inv.feed(c["body_html"]);inv.close()
    NEED(inv.current is None and c["paragraphs"]==[{"unit_id":f'vacant_shops_fund-P{i}',"text":t,"quoted":q} for i,(t,q) in enumerate(inv.rows,1)],"Original paragraph replay")
    root=ET.fromstring(c["body_html"]);sid=EVENT+"-S1";units=[];mapping={}
    txt=lambda e:" ".join("".join(e.itertext()).split())
    by_text={r["text"]:r["unit_id"] for r in c["paragraphs"] if not r["quoted"]}
    def add(label,text):
        uid=f"{sid}-P{len(units)+1}";units.append({"source_id":sid,"unit_id":uid,"text":text});mapping[label]=uid
    for child in root:
        if child.tag=="p":add(by_text[txt(child)],txt(child))
        elif child.tag=="h3" and "60-authorities-in-line" in child.attrib.get("id",""):add("authority-list-heading",txt(child))
        elif child.tag=="ul" and "authority-list-heading" in mapping and not any(k.startswith("authority-list-item") for k in mapping):
            for i,li in enumerate(child,1):add(f"authority-list-item-{i}",txt(li))
    NEED(len(units)==len(mapping)==20 and sum(len(u["text"]) for u in units)==3627,"Frozen evidence census")
    source={"source_id":sid,"publisher":c["linked_organisation_titles"][0],"title":c["source_title"],
            "published_at":c["first_published_at"],"url":c["url"]}
    return anchors.fresh.make_view({"event":EVENT,"title":"UK Derelict Buildings Fund announcement","sources":[source],"units":units}),mapping

def preflight(root,source,prepared):
    NEED(all(anchors.capture.discovery.git_blob(root/p)==v for p,v in CODE_PINS.items()),"Reviewed code drift")
    m,d=pinned(source,SOURCE_MANIFEST,SOURCE_FILES)
    s=d["source-summary.json"];p=d["source-private.json"]
    NEED((source/"run-id.txt").read_text()==SOURCE_RUN+"\n" and m["run_id"]==s["run_id"]==SOURCE_RUN and
         m["head_sha"]==s["head_sha"]==SOURCE_HEAD and s==p["summary"] and s["source_attempts_reserved"]==1 and
         s["selected_registry_id"]==12 and s["status"]=="captured_pending_review" and s["model_requests"]==0 and
         s["publication_authorized"] is False and s["writer_authorized"] is False and len(p["captures"])==1,"Actual source identity")
    c=p["captures"][0]
    NEED(c["body_sha256"]==SHA(c["body_html"].encode())==BODY and c["candidate_id"]==screen.PLAN[0]["candidate_id"] and
         c["url"]=="https://www.gov.uk"+screen.PLAN[0]["path"] and c["linked_organisation_titles"]==["Ministry of Housing, Communities and Local Government"] and
         c["first_published_at"]==c["public_updated_at"]==c["metadata_timestamp"]=="2026-12-23T00:03:05+00:00","Reviewed source identity")
    fm,d=pinned(prepared,REFERENCE_MANIFEST,FILES);w=d["writer-packet-private.json"];r=d["critical-reference-private.json"]
    NEED(fm["source_manifest_sha256"]==SOURCE_MANIFEST and all(x["source_run"]==SOURCE_RUN and x["body_sha256"]==BODY and
         x["writer_authorized"] is False and x["publication_authorized"] is False for x in (fm,w,r)) and
         fm["model_requests"]==0 and r["critical_fact_reference_frozen"] is True and r["semantic_evaluation_complete"] is False,"Frozen reference scope")
    v,mp=rebuild_view(c)
    NEED(w["view"]==v and w["unit_map"]==mp and w["event"]==r["event"]==EVENT and w["source_candidate_id"]==c["candidate_id"],"Writer source view replay")
    b=exact_binding(adapter.from_original("baseline",anchors.contract.build(EVENT,"D_star",v)))
    NEED(adapter.row_metadata(b)==fm["binding"]==w["binding"] and b.binding_id==r["binding_id"],"Frozen request binding")
    valid={u["unit_id"] for u in v["evidence"]}
    NEED(len(r["critical_anchors"])==7 and len(r["supported_controls"])==4 and all(set(x["support_unit_ids"])<=valid for x in r["critical_anchors"]+r["supported_controls"]),"Reference links")
    NEED(all(x not in b.payload.decode() for x in ("critical_anchors","supported_controls","assessment_scope","support_unit_ids","critical_fact_reference")),"Reference leakage")
    return b,{"source_run":SOURCE_RUN,"source_manifest_sha256":SOURCE_MANIFEST,"reference_manifest_sha256":REFERENCE_MANIFEST,
              "body_sha256":BODY,"reference_sha256":FILES["critical-reference-private.json"][0],"other_screen_leads_not_attempted":[25,31]}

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

def assemble(b,scope,rid,head,budget,rows,left,stop):
    NEED(len(rows)<=1,"Single attempt ceiling")
    drafts=[{"event":r["event"],"draft":r["draft"],"draft_sha256":SHA(CANON(r["draft"]))} for r in rows if r["outcome"]=="structurally_accepted"]
    s={"version":VERSION,"run_id":rid,"head_sha":head,**scope,"model":adapter.MODEL,"provider":adapter.PROVIDER,
       "binding":adapter.row_metadata(b),"request_ceiling":1,"attempts_reserved":len(rows),"structurally_accepted":len(drafts),
       "stop":stop,"initial_confirmed_planning_budget":budget,"per_call_planning_reserve":RESERVE,
       "usage_buffer_neurons":budget_model.USAGE_BUFFER,"remaining_planning_estimate":left,"billing_verified":False,
       "publisher_requests":0,"gemini_requests":0,"reviewer_requests":0,"semantic_evaluation_complete":False,
       "publication_authorized":False,"edition_preview_created":False,"code_pins":CODE_PINS,
       "rows":[compat.public_row(r) for r in rows]}
    return s,{"summary":s,"rows":rows},{"version":VERSION,"drafts":drafts,"source_run":SOURCE_RUN,"publication_authorized":False}

def run(root,source,prepared,out,reservation,confirmed,available):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and rid!=SOURCE_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text()==rid+"\n","Confirmed first-attempt reservation")
    budget=validate_budget(available)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    b,scope=preflight(root,source,prepared);out.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        s,r,d=assemble(b,scope,rid,head,budget,rows,left,stop)
        adapter.atomic(out/"reader-drafts.json",d)
        adapter.atomic(out/"writer-review-private.json",r)
        adapter.atomic(out/"writer-summary.json",s)
    rows,left,stop=execute(b,budget,lambda b:adapter.request_once(b,account,token),save)
    print("Writer attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    source=None;prepared=None;root=None
    @classmethod
    def setUpClass(cls):cls.b,cls.scope=preflight(cls.root,cls.source,cls.prepared)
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
    def test_public_redaction_and_scope(self):
        rows,left,stop=self.go(CANON(self.good()))
        s,p,d=assemble(self.b,self.scope,"1","a"*40,5000,rows,left,stop)
        self.assertNotIn("draft",s["rows"][0]);self.assertNotIn("raw_response_base64",s["rows"][0]);self.assertIn("raw_response_base64",p["rows"][0])
        self.assertEqual(len(d["drafts"]),1);self.assertEqual(s["other_screen_leads_not_attempted"],[25,31]);self.assertEqual(s["reviewer_requests"],0)
        self.assertFalse(s["semantic_evaluation_complete"]);self.assertFalse(s["publication_authorized"])
    def test_response_bound(self):
        rows,left,stop=self.go(b"x"*(adapter.MAX_RESPONSE+1));self.assertEqual((left,stop),(None,"response_bound"))

    def test_frozen_manifest_tamper(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            path=Path(td);path.joinpath("manifest.json").write_text("{}")
            with self.assertRaises(ValueError):pinned(path,REFERENCE_MANIFEST,FILES)
    def test_reference_not_in_request(self):
        self.assertNotIn("critical_anchors",self.b.payload.decode());self.assertNotIn("supported_controls",self.b.payload.decode())
    def test_transport_no_retry(self):
        calls=[]
        def req(b):calls.append(b);raise URLError("fixture")
        rows,left,stop=execute(self.b,5000,req,lambda *a:None)
        self.assertEqual((len(calls),left,stop),(1,None,"transport_failure"))

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--source",type=Path,required=True);p.add_argument("--prepared",type=Path,required=True)
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    a=p.parse_args()
    if a.self_test:
        Tests.root=a.root;Tests.source=a.source;Tests.prepared=a.prepared;unittest.main(argv=[__file__]);return
    if a.preflight:
        b,scope=preflight(a.root,a.source,a.prepared)
        print(json.dumps({"binding":adapter.row_metadata(b),"reference_sha256":scope["reference_sha256"],"source_run":SOURCE_RUN,
                          "per_call_planning_reserve":RESERVE,"model_requests":0}),flush=True);return
    NEED(a.output is not None and a.reservation is not None,"Output/reservation")
    run(a.root,a.source,a.prepared,a.output,a.reservation,a.confirmed,a.available_neurons)
if __name__=="__main__":main()
