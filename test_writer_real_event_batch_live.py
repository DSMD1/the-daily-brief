"""V58.10.3: one bounded Writer call per frozen KU71 event.
Use the exact Cloudflare D adapter and KU70 narrow JSON-fence compatibility.
No source fetching, retries, fallback, automatic continuation or publication.
"""
import argparse
import base64
import copy
import json
import math
import os
import re
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import test_writer_real_event_batch_recovery as source
import test_writer_cloudflare_context_pair as candidate
import test_writer_cloudflare_context_resume as compat

VERSION="58.10.3"
SOURCE_RUN="51626911301"
SOURCE_HEAD="b83433581beeaf673e48039f0c346374be2b3f55"
PINS={
    "manifest.json":"69d9e5b634f8d9fa0b1f848152859b534a49c08090ac369444955ba47d3021da",
    "summary.json":"670c1e0d55537c18276283b558b5d3a6b0270c878d6121c01d6f38a72a5c56c9",
    "source-batch-private.json":"b16a1174749b978c56ebbe69c327749d05e8d0c55572bae7777d43263d4b6b98",
}
CANDIDATE_PINS=(
    ("f814dbc319eb68d2145a9b0959e73aed1807822b91d876901cedad41d1a5736b","e80b55033a1a9cce941a32fc9085125f0d9a19742e017199477948fa3dc795c6"),
    ("d5fe9943c6b8b1ea9e3be832fa35228f52a4aba3fa32cb9aefadf1c5be0eb717","795c9ab910fa6324f12f406716a17605032dabce2c3b39887f77c0b7575ba437"),
    ("4f7a5ee823bf8907242314c21d334c29ab4592e300e5396037a85b3c1421b17f","3c988dea0323bc854483e74fa705524b344ea6d977e67348c726b5226f8b3e1f"),
)
EVENTS=tuple(c["event"] for c in source.CASES)
LIMIT=3
FREE_DAILY=10000
# Planning guard, not a guarantee of exact provider billing. 12k output at
# published rate ~3491 neurons plus conservatively padded input (~<540) and buffer.
PER_CALL_RESERVE=4500
USAGE_BUFFER=100
MAX_PAYLOAD_BYTES=9000
NEED,SHA,CANON=source.NEED,source.SHA,source.CANON
strict_json=candidate.contract.strict_json

def preflight(root):
    docs={}
    for n,pin in PINS.items():
        raw=(root/n).read_bytes()
        NEED(SHA(raw)==pin,"Frozen source pin mismatch: "+n)
        docs[n]=(raw,strict_json(raw.decode("utf-8")))
    m=docs["manifest.json"][1];s=docs["summary.json"][1];p=docs["source-batch-private.json"][1]
    NEED(m["version"]==source.VERSION and m["run_id"]==SOURCE_RUN and m["head_sha"]==SOURCE_HEAD and
         m["previous_run"]==source.PREVIOUS_RUN and m["model_requests"]==0 and m["publication_authorized"] is False and
         set(m["files"])==set(PINS)-{"manifest.json"},"Frozen manifest identity")
    for n,v in m["files"].items():
        raw=docs[n][0];NEED(v=={"sha256":SHA(raw),"bytes":len(raw)},"Manifest file mismatch")
    NEED(p["summary"]==s and s["version"]==source.VERSION and s["previous_run"]==source.PREVIOUS_RUN and
         s["model"]==candidate.MODEL and s["provider"]==candidate.PROVIDER and s["source_acquisition_complete"] is True and
         s["finished"] is True and s["workload_order_valid"] is True and
         s["source_requests_attempted"]==s["documents_received"]==s["selected_sources"]==4 and s["complete_cases"]==3 and
         s["model_requests"]==0 and s["model_requests_authorized"] is False and s["publication_authorized"] is False,
         "Frozen packet scope")
    NEED(tuple(c["event"] for c in p["cases"])==EVENTS and len(p["selected_sources"])==4 and
         [(i["event"],i["source_slot"]) for i in p["selected_sources"]]==
         [(c["event"],spec["id"]) for c in source.CASES for spec in c["sources"]],"Frozen source/case census")
    bindings=[]
    for c,archived,row in zip(source.CASES,p["cases"],s["cases"]):
        items=[x for x in p["selected_sources"] if x["event"]==c["event"]]
        for spec,item in zip(c["sources"],items):
            units={u["unit_id"]:u for u in item["units"]}
            NEED(len(units)==len(item["units"]) and all(
                all(x.casefold() in units[item["marker_units"][k]]["text"].casefold() for x in group)
                for k,group in spec["markers"]),"Frozen marker replay")
        now=source.build_case(c,items)
        NEED(now==archived and now["binding"]==row,"Frozen case/reference replay")
        b=candidate.from_original(now["arm"],candidate.contract.build(now["event"],"D_star",now["view"]))
        NEED(all(row[k]==v for k,v in candidate.row_metadata(b).items()) and len(b.payload)<=MAX_PAYLOAD_BYTES,
             "Frozen candidate binding replay")
        bindings.append(b)
    NEED(tuple((b.payload_sha256,b.binding_id) for b in bindings)==CANDIDATE_PINS,"Candidate request pin mismatch")
    return tuple(bindings)

def validate_budget(value):
    NEED(isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{3,4}",value) is not None,"Enter conservative available free neurons")
    budget=int(value)
    NEED(PER_CALL_RESERVE<=budget<=FREE_DAILY,"Need 4500–10000 confirmed remaining neurons")
    return budget

def debit_for(usage):
    # Both provider-reported usage and rate-derived estimate are informative but
    # neither independently verifies account billing. Never treat absent usage as zero.
    observed=[usage.get("provider_reported_neurons"),usage.get("estimated_neurons")]
    observed=[x for x in observed if type(x) in (int,float) and math.isfinite(x) and x>=0]
    if not observed:return None
    return math.ceil(max(observed))+USAGE_BUFFER

def safe_row(row):
    return compat.public_row(row)

def accepted_rows(rows):
    return [r for r in rows if r["outcome"]=="structurally_accepted"]

def execute(bindings,budget,request,save):
    NEED(len(bindings)==LIMIT and tuple(b.original.event for b in bindings)==EVENTS and
         tuple(b.arm for b in bindings)==tuple(c["arm"] for c in source.CASES) and
         all(candidate.from_original(b.arm,b.original)==b and len(b.payload)<=MAX_PAYLOAD_BYTES for b in bindings),
         "Bound case order/identity")
    NEED(type(budget) is int and PER_CALL_RESERVE<=budget<=FREE_DAILY,"Unconfirmed budget")
    rows=[];remaining=budget;save(rows,remaining,"not_started")
    stop="complete"
    for i,b in enumerate(bindings):
        if remaining is None or remaining<PER_CALL_RESERVE:
            stop="budget_hold";break
        row={**candidate.row_metadata(b),"stratum":source.CASES[i]["stratum"],"attempt":i+1,
             "outcome":"attempt_reserved","remaining_planning_before":remaining,"reserve_neurons":PER_CALL_RESERVE}
        rows.append(row)
        # Write attempt reservation before making the actual request.
        save(rows,remaining,"attempt_reserved")
        start=time.monotonic();usage={}
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>candidate.MAX_RESPONSE:
                row["outcome"]="response_bound"
            else:
                row["raw_response_base64"]=base64.b64encode(raw).decode("ascii")
                row["raw_response_sha256"]=SHA(raw)
                response=strict_json(raw.decode("utf-8"))
                usage=compat.response_usage(response);row["usage"]=usage
                row.update(compat.assess(b,response,b.binding_id))
        except HTTPError as err:row.update(outcome="http_error",http_status=err.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,TypeError,AttributeError,UnicodeError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        row["seconds"]=round(time.monotonic()-start,3)
        debit=debit_for(usage);row["planning_debit"]=debit
        if debit is None:
            remaining=None
        else:
            remaining=max(0,remaining-debit)
        row["remaining_planning_after"]=remaining
        if row["outcome"]!="structurally_accepted":
            stop=row["outcome"];save(rows,remaining,stop);break
        if debit is None:
            stop="usage_unverified";save(rows,remaining,stop);break
        if debit>PER_CALL_RESERVE:
            stop="usage_above_reserve";save(rows,remaining,stop);break
        # One request per event; success alone does not authorize the next if budget is low.
        save(rows,remaining,"in_progress" if i<LIMIT-1 else "complete")
    save(rows,remaining,stop)
    return rows,remaining,stop

def run(root,out,reservation,confirmed,available):
    rid=os.environ.get("GITHUB_RUN_ID","");head=os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text()==rid+"\n","Confirmed first-attempt private reservation required")
    budget=validate_budget(available)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    bindings=preflight(root);out.mkdir(parents=True,exist_ok=False)
    def save(rows,remaining,stop):
        done=accepted_rows(rows)
        summary={"version":VERSION,"run_id":rid,"head_sha":head,"source_run":SOURCE_RUN,"source_head_sha":SOURCE_HEAD,
                 "source_packet_sha256":PINS["source-batch-private.json"],"model":candidate.MODEL,"provider":candidate.PROVIDER,
                 "request_ceiling":LIMIT,"attempts_reserved":len(rows),"complete_responses":len(done),
                 "batch_complete":len(done)==LIMIT,"stop":stop,"not_attempted_events":list(EVENTS[len(rows):]),
                 "initial_confirmed_planning_budget":budget,"per_call_planning_reserve":PER_CALL_RESERVE,
                 "usage_buffer_neurons":USAGE_BUFFER,"remaining_planning_estimate":remaining,
                 "billing_verified":False,"publisher_requests":0,"gemini_requests":0,
                 "semantic_evaluation_complete":False,"publication_authorized":False,
                 "rows":[safe_row(r) for r in rows]}
        candidate.atomic(out/"reader-drafts.json",{"version":VERSION,"drafts":[{"event":r["event"],"stratum":r["stratum"],
                  "draft":r["draft"],"draft_sha256":SHA(CANON(r["draft"]))} for r in done],"publication_authorized":False})
        candidate.atomic(out/"batch-review-private.json",{"summary":summary,"rows":rows})
        candidate.atomic(out/"batch-summary.json",summary)
    rows,remaining,stop=execute(bindings,budget,lambda b:candidate.request_once(b,account,token),save)
    print("Writer attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",remaining,flush=True)
    # A deliberate budget hold is not a workflow execution fault, but the batch is incomplete.
    if stop not in ("complete","budget_hold"):raise SystemExit(1)

class Tests(unittest.TestCase):
    def setUp(self):
        # Synthetic source-marker fixtures only (actual source pin replay separately).
        _,p=source.execute(lambda spec:source.fixture_docs()[spec["path"]],lambda *a:None)
        self.bindings=tuple(candidate.from_original(c["arm"],candidate.contract.build(c["event"],"D_star",c["view"])) for c in p["cases"])
        self.calls=[];self.saved=[]
    def good(self,neurons=700,usage=True,wrapped=False):
        c=json.dumps(candidate.contract.Tests().draft())
        if wrapped:c="```json\n"+c+"\n```"
        x={"model":candidate.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":c}}]}
        if usage:x["usage"]={"prompt_tokens":100,"completion_tokens":200,"total_tokens":300,"neurons":neurons}
        return CANON(x)
    def sim(self,budget,replies):
        def req(b):
            self.calls.append(b.original.event);r=replies[len(self.calls)-1]
            if isinstance(r,Exception):raise r
            return r
        return execute(self.bindings,budget,req,lambda r,n,s:self.saved.append((copy.deepcopy(r),n,s)))
    def test_three_calls_same_run(self):
        rows,remaining,stop=self.sim(8000,[self.good(),self.good(800,wrapped=True),self.good(1000)])
        self.assertEqual(stop,"complete");self.assertEqual(self.calls,list(EVENTS));self.assertEqual(len(rows),3)
        self.assertEqual(remaining,5200);self.assertEqual(rows[1]["normalization"],"single_json_markdown_fence")
        self.assertEqual(len(accepted_rows(rows)),3)
    def test_budget_hold_after_one(self):
        rows,remaining,stop=self.sim(5000,[self.good(700)])
        self.assertEqual((len(rows),remaining,stop),(1,4200,"budget_hold"))
        self.assertEqual(self.calls,[EVENTS[0]])
    def test_budget_exact_boundary(self):
        rows,remaining,stop=self.sim(5300,[self.good(700),self.good(700)])
        self.assertEqual(self.calls,list(EVENTS[:2]));self.assertEqual(stop,"budget_hold")
    def test_no_retry_http_error(self):
        rows,remaining,stop=self.sim(8000,[HTTPError("https://example.invalid",429,"",{},None)])
        self.assertEqual((len(rows),remaining,stop),(1,None,"http_error"))
        self.assertEqual(rows[0]["http_status"],429)
    def test_invalid_reply_preserves_first(self):
        rows,remaining,stop=self.sim(8000,[self.good(),b'{}'])
        self.assertEqual(stop,"invalid_response");self.assertEqual(len(rows),2);self.assertEqual(len(accepted_rows(rows)),1)
    def test_missing_usage_stops(self):
        rows,remaining,stop=self.sim(8000,[self.good(usage=False)])
        self.assertEqual(stop,"usage_unverified");self.assertIsNone(remaining);self.assertEqual(len(accepted_rows(rows)),1)
    def test_above_reserve(self):
        rows,remaining,stop=self.sim(10000,[self.good(4500)])
        self.assertEqual(stop,"usage_above_reserve");self.assertEqual(len(rows),1)
    def test_usage_guard(self):
        self.assertEqual(debit_for({"provider_reported_neurons":55.2,"estimated_neurons":60.1}),161)
        self.assertEqual(debit_for({"estimated_neurons":80.1}),181)
        self.assertIsNone(debit_for({}))
    def test_public_summary_redaction(self):
        rows,_,_=self.sim(5000,[self.good(700,wrapped=True)])
        row=safe_row(rows[0])
        for k in ("raw_response_base64","raw_response_sha256","inner_json_sha256","draft","decoded"):self.assertNotIn(k,row)
    def test_wrong_event_order(self):
        with self.assertRaises(ValueError):execute(self.bindings[::-1],8000,lambda _:None,lambda *a:None)
    def test_pre_save_failure_no_request(self):
        def save(rows,n,stop):
            if stop=="attempt_reserved":raise OSError("disk")
        with self.assertRaises(OSError):execute(self.bindings,8000,lambda b:self.calls.append(b),save)
        self.assertEqual(self.calls,[])
    def test_reservation_before_each_attempt(self):
        self.sim(8000,[self.good(),self.good(),self.good()])
        self.assertEqual([len(r) for r,_,s in self.saved if s=="attempt_reserved"],[1,2,3])
    def test_invalid_budget(self):
        for x in ("", "4499","10001","5000.1","05000","free"):
            with self.assertRaises(ValueError):validate_budget(x)
        self.assertEqual(validate_budget("4500"),4500);self.assertEqual(validate_budget("10000"),10000)
    def test_unconfirmed_no_call(self):
        with patch.object(candidate,"request_once") as req:
            with self.assertRaises(ValueError):run(Path("."),Path("unused"),Path("unused"),False,"8000")
            req.assert_not_called()
    def test_pin_failure(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for k in PINS:(p/k).write_bytes(b"{}")
            with self.assertRaises(ValueError):preflight(p)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    p.add_argument("--source",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.source is not None,"Frozen source required")
    if a.preflight:
        b=preflight(a.source)
        print(json.dumps({"source_run":SOURCE_RUN,"model_requests":0,"request_ceiling":LIMIT,
                          "bindings":[candidate.row_metadata(x) for x in b]},ensure_ascii=False),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output and private reservation required")
        run(a.source,a.output,a.reservation,a.confirmed,a.available_neurons)
if __name__=="__main__":main()
