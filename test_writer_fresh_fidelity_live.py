"""V58.5.3: two fresh immutable D drafts, reuse V58.4.8 Fidelity unchanged."""
import argparse
import copy
import json
import os
import secrets
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_writer_fresh_direct_writing as writer
import test_writer_fidelity_live as fidelity
import test_writer_fidelity_preparation as prep
import test_writer_single_event_contract as contract

VERSION = "58.5.3"
EVENTS = list(writer.EVENTS)
MODEL = fidelity.MODEL
LIMIT = 2
engine = fidelity.engine
need, sha = fidelity.need, fidelity.sha
PINS = {
    "manifest.json": "7cdf7183f69aa537514fd2717e4aeabedfc4d88015b04a506739454eb2d0d857",
    "fresh-writer-review.json": "d46500b2da85f8720dff97f2e90f4f8adae10b8fe08f3b055ab505e6f8cc067a",
    "provenance.json": "ee1bfc3ce13b86dda0745d9066cf0ed8bb80a51d00d8939a6327b2a4da62ca7c",
    "writer-inputs.json": "43d920b78622ee714fb025e5c89c27237b3fe8ff4fe75421c867741db6237a07",
    "writer-original-drafts.json": "42a1004e162aba6f676145d47beac2443c423dc43e3223233e4096c08ebfb949",
    "baseline-assessment.json": "99075a6dff4de7f7bf262c36479957400ccbeab0497bd44f52b4401c9de207d0",
}
BASE_TOTAL = {"M04":4666,"M06":4508}

def make_case(task,draft):
    need(task["event"]==draft["id"],"Draft identity")
    return {"event":task["event"],"arm":"D_star","draft":copy.deepcopy(draft),
            "evidence":copy.deepcopy(task["units"]),
            "writer_unit_ids":[u["unit_id"] for u in task["units"]]}

def load_cases(acquisition,reference,results,baseline):
    files={}
    for n,pin in PINS.items():
        raw=(Path(baseline) if n=="baseline-assessment.json" else Path(results)/n).read_bytes()
        need(sha(raw)==pin,"Frozen input pin")
        files[n]=json.loads(raw)
    m,r,g,v,d,b=(files[n] for n in PINS)
    need(m["run_id"]==b["source_run"]=="51063015798" and b["acquisition_run"]==r["source_run"]=="51058723821","Run identity")
    need(all(m["files"][n]["sha256"]==PINS[n] for n in list(PINS)[1:-1]),"Manifest identity")
    need(b["original_drafts_sha256"]==PINS["writer-original-drafts.json"] and
         b["reference_sha256"]==writer.PINS["editorial-reference.json"],"Baseline binding")
    need(all(x["publication_authorized"] is False for x in (m,r,v,d,b)) and
         r["fidelity_executed"] is False and b["fidelity_executed"] is False and
         r["stop"]=="complete" and sum(r["attempts"].values())==2,"Authority/run state")
    cs=writer.load_cases(acquisition,reference)
    need(writer.gate_pass(cs,g) and r["eligible"]==EVENTS and v["views"]==[x["view"] for x in cs],"Writer input/provenance")
    need([x["event"] for x in r["rows"]]==[x["event"] for x in d["drafts"]]==[x["event"] for x in b["cases"]]==EVENTS,"Case order")
    cases=[];bindings={}
    for c,row,original,assessment in zip(cs,r["rows"],d["drafts"],b["cases"]):
        task=c["task"];e=task["event"];wb=contract.build(e,writer.ARM,c["view"])
        need(row["stage"]==writer.ARM and row["request_attempts"]==1 and row["binding_id"]==wb.binding_id and
             row["payload_sha256"]==wb.payload_sha256 and row["payload_bytes"]==len(wb.payload),"Writer binding")
        result=contract.evaluate(wb,row["response"],row["binding_id"])
        need(result["outcome"]=="structurally_accepted" and all(row[k]==x for k,x in result.items()),"Writer replay")
        ds=sha(contract.canonical(result["draft"]))
        need(result["draft"]==original["draft"] and ds==original["draft_sha256"]==assessment["original_draft_sha256"],"Immutable draft")
        need(row["usage"]["totalTokenCount"]==BASE_TOTAL[e],"Prior cost")
        case=make_case(task,result["draft"])
        # Deliberately use only the original source scope and draft, no baseline/ref/reader questions.
        bindings[e]=fidelity.build(case,task)
        cases.append(case)
    need([len(c["evidence"]) for c in cases]==[30,27],"Frozen scope census")
    return cases,bindings

def execute(cases,bindings,request,save,attempts):
    need([c["event"] for c in cases]==EVENTS and set(bindings)==set(EVENTS),"Frozen cases")
    rows=[];stop="complete";strikes=0
    for c in cases:
        if stop!="complete":break
        if attempts()>=LIMIT or len(rows)>=LIMIT:stop="request_ceiling";break
        e=c["event"];b=bindings[e]
        need(b.case_binding==prep.binding(c),"Case binding")
        row={"event":e,"arm":"D_star","model":MODEL,"binding_id":b.binding_id,
             "payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload)}
        before=attempts();start=time.monotonic()
        try:
            response=request(MODEL,b.payload,"fidelity_"+e)
            row["response"]=response
            row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in writer.held.live.USAGE and type(v) is int}
            row.update(fidelity.evaluate(c,b,response,b.binding_id));strikes=0
        except HTTPError as err:
            row.update(outcome="http",status=err.code)
            if err.code==503:
                strikes+=1
                if strikes>=2:stop="two_consecutive_503"
            else:stop="http_"+str(err.code)
        except (URLError,TimeoutError):row["outcome"]="transport_failure";stop="transport_failure"
        except Exception as err:row.update(outcome="local_error",error_type=type(err).__name__);stop="local_error"
        finally:
            row["seconds"]=round(time.monotonic()-start,2)
            row["request_attempts"]=attempts()-before;rows.append(row);save(rows,stop)
    return rows,stop

def pair_output(cases,rows,key):
    by={r["event"]:r for r in rows}
    out=[]
    for c in cases:
        e=c["event"];r=by.get(e,{})
        valid=r.get("outcome") in ("proposed_local_edits","no_edits_proposed") and r.get("untouched_spans_verified") is True
        values={"original":c["draft"],"candidate":r["result"]["draft"] if valid else None}
        out.append({"event":e,"matched":valid,"outcome":r.get("outcome","not_started"),
                    "drafts":{label:values[variant] for label,variant in key[e].items()}})
    return out

def summary(cases,rows,stop,attempts):
    by={r["event"]:r for r in rows};brief=[]
    for c in cases:
        e=c["event"];r=by.get(e,{});usage=r.get("usage",{});n=usage.get("totalTokenCount")
        review=r.get("review")
        brief.append({"event":e,"outcome":r.get("outcome","not_started"),"usage":usage,
                      "proposed_edits":len(review["edits"]) if isinstance(review,dict) and isinstance(review.get("edits"),list) else None,
                      "applied_edits":len(r.get("result",{}).get("applied",[])),
                      "untouched_spans_verified":r.get("untouched_spans_verified",False),
                      "prior_tokens":BASE_TOTAL[e],"prior_calls":1,"combined_tokens":BASE_TOTAL[e]+n if type(n) is int else None,
                      "combined_calls":1+r.get("request_attempts",0),"seconds":r.get("seconds")})
    return {"version":VERSION,"source_run":"51063015798","model":MODEL,"request_ceiling":LIMIT,
            "attempts":attempts,"gemini_api_requests":sum(attempts.values()),"stop":stop,
            "rows":brief,"semantic_evaluation_complete":False,"publication_authorized":False}

def run(args,cases,bindings):
    need(args.free_tier_confirmed,"Explicit free-tier confirmation required")
    key=os.environ.get("GEMINI_API_KEY");need(bool(key),"Missing key")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    engine.CACHE=out/"budget";engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,"Existing attempts")
    engine.BUDGET[MODEL]=LIMIT
    engine.log_error=lambda m,e,s,b,t,k:print(json.dumps({"model":m,"stage":s,"http":e.code,"bytes":b}),flush=True)
    labels={}
    for e in EVENTS:
        order=["original","candidate"]
        if secrets.randbelow(2):order.reverse()
        labels[e]=dict(zip(("甲","乙"),order))
    engine.atomic_json(out/"fidelity-label-key.json",{"version":VERSION,"mapping":labels})
    def save(rows,stop):
        common=summary(cases,rows,stop,dict(engine.ATTEMPTS))
        engine.atomic_json(out/"fresh-fidelity-summary.json",common)
        engine.atomic_json(out/"fresh-fidelity-review.json",{**common,"rows":rows,"input_pins":PINS,
            "bindings":{e:{"binding_id":b.binding_id,"case_binding":b.case_binding,"payload_sha256":b.payload_sha256} for e,b in bindings.items()}})
        engine.atomic_json(out/"fidelity-blind-pairs.json",{"version":VERSION,"publication_authorized":False,"pairs":pair_output(cases,rows,labels)})
    save([],"started")
    rows,stop=execute(cases,bindings,lambda m,p,s:engine.request_model(m,p,key,s),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop)
    print("Fresh Fidelity:",len(rows),"attempts",sum(engine.ATTEMPTS.values()),"stop",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def fixture(self):
        cs=[];bs={}
        for e in EVENTS:
            c=prep.Tests().fixture();c["event"]=e;c["draft"]["id"]=e
            c["arm"]="D_star"
            s={"event":e,"title":"Harbor plans","sources":[{"source_id":"X-S1","publisher":"One","title":"Harbor plans","published_at":"2026-12-22"}],
               "units":c["evidence"],"reference":["PRIVATE GOLD"],"reader_questions":["PRIVATE GOLD"]}
            cs.append(c);bs[e]=fidelity.build(c,s)
        return cs,bs
    def call(self,response=None,start=0):
        cs,bs=self.fixture();calls=[];n=start
        def request(*a):
            nonlocal n
            n+=1;calls.append(a)
            if isinstance(response,Exception):raise response
            return response or fidelity.Tests().response()
        r=execute(cs,bs,request,lambda *a:None,lambda:n)
        return cs,r,calls
    def test_isolation(self):
        cs,bs=self.fixture()
        for b in bs.values():
            p=json.loads(b.payload)["contents"][0]["parts"][0]["text"]
            self.assertNotIn("PRIVATE GOLD",p);self.assertNotIn("D_star",p);self.assertNotIn("writer_unit_ids",p)
            self.assertTrue(p.startswith(fidelity.prompt()))
    def test_two_requests(self):
        cs,(r,s),q=self.call();self.assertEqual([x[2] for x in q],["fidelity_M04","fidelity_M06"])
        self.assertEqual([x["outcome"] for x in r],["no_edits_proposed"]*2)
    def test_local_edit(self):
        cs,(r,s),q=self.call(fidelity.Tests().response({"event_identity":"aligned","edits":[prep.Tests().edit()],"notes":[]}))
        self.assertTrue(all(x["outcome"]=="proposed_local_edits" and x["untouched_spans_verified"] for x in r))
    def test_atomic_hold(self):
        bad=prep.Tests().edit(old="wrong")
        cs,(r,s),q=self.call(fidelity.Tests().response({"event_identity":"aligned","edits":[prep.Tests().edit(),bad],"notes":[]}))
        self.assertTrue(all(x["outcome"]=="held" and not x["result"]["applied"] for x in r))
    def test_malformed(self):
        _,(r,s),q=self.call(fidelity.Tests().response(finish="MAX_TOKENS"));self.assertEqual(len(q),2)
        self.assertTrue(all(x["outcome"]=="invalid_response" for x in r))
    def test_503(self):
        _,(r,s),q=self.call(HTTPError("https://example.invalid",503,"",{},None));self.assertEqual((len(q),s),(2,"two_consecutive_503"))
    def test_429(self):
        _,(r,s),q=self.call(HTTPError("https://example.invalid",429,"",{},None));self.assertEqual((len(q),s),(1,"http_429"))
    def test_transport(self):
        _,(r,s),q=self.call(URLError("timeout"));self.assertEqual((len(q),s),(1,"transport_failure"))
    def test_budget(self):
        _,(r,s),q=self.call(start=2);self.assertEqual((len(q),s),(0,"request_ceiling"))
    def test_label_order(self):
        cs,(r,s),q=self.call()
        pairs=pair_output(cs,r,{"M04":{"甲":"candidate","乙":"original"},"M06":{"甲":"original","乙":"candidate"}})
        self.assertTrue(all(x["matched"] for x in pairs));self.assertNotIn("candidate",pairs[0]["drafts"])
    def test_held_not_pair(self):
        cs,(r,s),q=self.call(fidelity.Tests().response({"event_identity":"uncertain","edits":[],"notes":["uncertain"]}))
        pairs=pair_output(cs,r,{e:{"甲":"candidate","乙":"original"} for e in EVENTS})
        self.assertTrue(all(not x["matched"] and x["drafts"]["甲"] is None for x in pairs))
    def test_missing_usage(self):
        cs,(r,s),q=self.call();out=summary(cs,r,s,{MODEL:2})
        self.assertIsNone(out["rows"][0]["combined_tokens"]);self.assertEqual(out["rows"][0]["combined_calls"],2)
        self.assertFalse(out["publication_authorized"])
    def test_swap_binding(self):
        cs,bs=self.fixture();bs["M04"]=bs["M06"]
        with self.assertRaises(ValueError):execute(cs,bs,lambda *a:self.fail("request"),lambda *a:None,lambda:0)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--free-tier-confirmed",action="store_true")
    for n in ("acquisition","reference","results","baseline","output"):p.add_argument("--"+n)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        cs,bs=load_cases(a.acquisition,a.reference,a.results,a.baseline)
        if a.preflight:print("Two immutable fresh D originals; 30/27 original units; baseline pinned; zero API.")
        else:run(a,cs,bs)
