"""V59.7.3b: actual two-lane Writer trial; exact prior bindings, private held outputs."""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import test_source_editorial_bridge as bridge

u2=bridge.u2
adapter=u2.adapter
compat=u2.compat
budget_model=u2.budget_model
need=bridge.need
sha=bridge.sha
VERSION="59.7.3b"
PARENT_RUN="52484217698"
PARENT_HEAD="e528e0d22ad38b4d8e3fabbeedc2b5797fc7c616"
PARENT_PINS={"discovery-private.json":"da49f17ccae1661a3facbe0cc301a7a3c8d5cfd5",
             "discovery-summary.json":"ebe7061fece9f97d7baed7003dd7739800086f82",
             "manifest.json":"7e7484811f6910eb2d2dffdbb26ad12a6e56f141"}
REVIEW_PIN="7209788e85e57443766e5ff3134ad97911d6cf52"
RESERVE=5000

def pin_code(root):
    u2.pin_code(root)
    for n,h in {"test_source_editorial_bridge.py":"ecaac25191c746917ef5e6f4dbb5052bd6ed5a5a",
                "test_editorial_intelligence_u2.py":"cd25be6da47ec529d63b18152c5f5d8262770477",
                "test_source_department_handoff.py":"1fbc32692778286885c3247476bdac178e0c78b0"}.items():
        need(bridge.base.blob((root/n).read_bytes())==h,"Dependency drift: "+n)

def freeze(folder):
    cases,ref=bridge.freeze(folder)
    for n,h in PARENT_PINS.items():
        need(bridge.base.blob((folder/"parent"/n).read_bytes())==h,"Parent archive pin mismatch")
    p,_=bridge.verify_outputs(folder/"parent")
    need(p["run_id"]==PARENT_RUN and p["head_sha"]==PARENT_HEAD and p["prepared_payloads"]==2,"Parent run mismatch")
    raw=(folder/"semantic-review.json").read_bytes()
    need(bridge.base.blob(raw)==REVIEW_PIN,"Semantic review pin")
    review=adapter.contract.strict_json(raw.decode())
    need(review["version"]==VERSION and review["parent_run"]==PARENT_RUN and review["parent_manifest_blob"]==PARENT_PINS["manifest.json"] and review["publication_authorized"] is False,"Review identity")
    # Return only source inputs and prior metadata. Review-only criteria never enter binder.
    return cases,ref,p["cases"]

def bind(c,ref,expected,get):
    sink=[]
    if c["case"]=="E1":
        raw,h=get(c["link"].replace("www.gov.uk/","www.gov.uk/api/content/"))
        meta=bridge.original(c,ref,raw,h,sink.append)
    else:
        meta=bridge.factual(c,ref,sink.append)
    b=sink[0]
    need(len(sink)==1 and b.original.event==c["case"] and b.arm=="baseline","Candidate identity")
    need(meta=={k:v for k,v in expected.items() if k not in ("case","lane","target","source_requests","model_authorized")},"Exact prior metadata mismatch")
    need(b.payload_sha256==expected["payload_sha256"] and b.binding_id==expected["binding_id"] and len(b.payload)==expected["payload_bytes"] and b==adapter.from_original(b.arm,b.original),"Candidate binding drift")
    return b

def execute(cases,ref,expected,get,request,save,budget):
    need(type(budget) is int and budget==10000,"Two-lane trial requires 10000 confirmed free neurons")
    need(tuple(c["case"] for c in cases)==("E1","E2") and tuple(r["case"] for r in expected)==("E1","E2"),"Case order")
    state={"source_requests":0,"model_attempts_reserved":0,"remaining_planning_estimate":budget,
           "status":"not_started","rows":[]}
    save(state)
    for c,p in zip(cases,expected):
        if state["remaining_planning_estimate"] is None or state["remaining_planning_estimate"]<RESERVE:
            state["status"]="budget_hold";break
        row={"case":c["case"],"lane":c["lane"],"status":"binding_reserved","remaining_planning_before":state["remaining_planning_estimate"]}
        state["rows"].append(row);state["status"]="binding_reserved"
        if c["case"]=="E1":state["source_requests"]+=1
        save(state)
        try:
            b=bind(c,ref[c["case"]],p,get)
        except (ValueError,KeyError,TypeError,UnicodeError,IndexError,URLError,TimeoutError,OSError,u2.source.FeedError):
            row["status"]="held_binding";state["status"]="held_binding";break
        row.update(adapter.row_metadata(b),status="attempt_reserved",reserve_neurons=RESERVE)
        state["model_attempts_reserved"]+=1
        state["status"]="attempt_reserved";save(state)
        usage={};start=time.monotonic()
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row["outcome"]="response_bound"
            else:
                row.update(raw_response_base64=base64.b64encode(raw).decode("ascii"),raw_response_sha256=sha(raw))
                response=adapter.contract.strict_json(raw.decode("utf-8"))
                usage=compat.response_usage(response);row["usage"]=usage
                row.update(compat.assess(b,response,b.binding_id))
        except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        debit=budget_model.debit_for(usage)
        row.update(seconds=round(time.monotonic()-start,3),planning_debit=debit)
        state["remaining_planning_estimate"]=None if debit is None else max(0,state["remaining_planning_estimate"]-debit)
        row["status"]=(row["outcome"] if row["outcome"]!="structurally_accepted" else
                       "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review")
        state["status"]=row["status"];save(state)
        if row["status"]!="held_for_semantic_review":break
    if len(state["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in state["rows"]):
        state["status"]="both_held_for_semantic_review"
    save(state)
    return state

def summary(state,rid,head,budget):
    return {**{k:v for k,v in state.items() if k!="rows"},"rows":[compat.public_row(r) for r in state["rows"]],
        "version":VERSION,"run_id":rid,"head_sha":head,"parent_run":PARENT_RUN,"parent_pins":PARENT_PINS,
        "semantic_review_blob":REVIEW_PIN,"provider":adapter.PROVIDER,"model":adapter.MODEL,
        "initial_confirmed_planning_budget":budget,"reserve_neurons":RESERVE,"billing_verified":False,
        "semantic_evaluation_complete":False,"publication_authorized":False,"rank_authorized":False,
        "raw_source_archived":False,"raw_payload_archived":False,"production_changed":False,"reviewer_requests":0}

def verify_outputs(folder):
    names=("writer-summary.json","writer-private.json")
    raws={n:(folder/n).read_bytes() for n in names}
    s,p=(json.loads(raws[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m==dict(version=VERSION,run_id=s["run_id"],head_sha=s["head_sha"],files={n:dict(bytes=len(x),sha256=sha(x)) for n,x in raws.items()},publication_authorized=False),"Manifest mismatch")
    need(p["summary"]==s and s["rows"]==[compat.public_row(r) for r in p["rows"]],"Private projection mismatch")
    need(s["version"]==VERSION and s["parent_run"]==PARENT_RUN and s["parent_pins"]==PARENT_PINS and s["semantic_review_blob"]==REVIEW_PIN,"Run lineage mismatch")
    need(tuple(r["case"] for r in s["rows"]) in ((),("E1",),("E1","E2")) and 0<=s["model_attempts_reserved"]<=len(s["rows"])<=2 and s["source_requests"]==int(bool(s["rows"])),"Request census")
    need(s["model_attempts_reserved"]==sum("candidate_binding_id" in r for r in s["rows"]),"Model reservation census")
    need(not any(s[k] for k in ("billing_verified","semantic_evaluation_complete","publication_authorized","rank_authorized","raw_source_archived","raw_payload_archived","production_changed")) and s["reviewer_requests"]==0,"Authorization drift")
    for r in p["rows"]:
        if "raw_response_base64" in r:
            raw=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(raw)<=adapter.MAX_RESPONSE and sha(raw)==r["raw_response_sha256"],"Response digest")
    return s,p

def main():
    a=argparse.ArgumentParser();a.add_argument("--self-test",action="store_true");a.add_argument("--input",type=Path);a.add_argument("--verify",type=Path)
    a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    if x.self_test:unittest.main(argv=[__file__]);return
    pin_code(Path(__file__).resolve().parent)
    if x.verify:verify_outputs(x.verify);return
    cases,ref,expected=freeze(x.input)
    if not x.reservation and not x.output:return
    need(x.confirmed and x.available_neurons=="10000","Confirm Workers AI Free (not Paid) and actual 10000 remaining")
    rid,head=u2.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        s=summary(state,rid,head,10000)
        files={"writer-summary.json":s,"writer-private.json":{"summary":s,"rows":state["rows"]}}
        for n,v in files.items():adapter.atomic(x.output/n,v)
        adapter.atomic(x.output/"manifest.json",dict(version=VERSION,run_id=rid,head_sha=head,publication_authorized=False,
            files={n:dict(sha256=sha((x.output/n).read_bytes()),bytes=(x.output/n).stat().st_size) for n in files}))
    end=execute(cases,ref,expected,u2.source.fetch,lambda b:adapter.request_once(b,account,token),save,10000)
    verify_outputs(x.output)
    print("Reserved model attempts:",end["model_attempts_reserved"],"status:",end["status"])
    if end["status"]!="both_held_for_semantic_review":raise SystemExit(1)

class Tests(unittest.TestCase):
    def candidate(self,event):
        v=bridge.view(dict(case=event,title="Synthetic",family_hint="test",link="https://example.com",declared_date_utc="2026-12-29"),["Synthetic fact"])
        return bridge.make_candidate(v)
    def simulate(self,responses,fail=False,budget=10000):
        cs=[dict(case=e,lane=l) for e,l in (("E1","original_narrative"),("E2","factual_reference"))]
        calls=[];snapshots=[]
        def binder(c,*args):
            if fail:raise ValueError("gate")
            return self.candidate(c["case"])
        def request(b):
            calls.append(b.original.event);r=responses[len(calls)-1]
            if isinstance(r,Exception):raise r
            return json.dumps(r).encode()
        with patch(__name__+".bind",side_effect=binder):
            state=execute(cs,{"E1":{},"E2":{}},cs,lambda _:None,request,lambda s:snapshots.append(copy.deepcopy(s)),budget)
        return state,calls,snapshots
    def response(self,neurons=500):
        d={"title":"測試標題","summary":"測試摘要。","full_story":"測試內容。","importance":"測試分析。","watch":["後續測試"],"relevance_days":1}
        r={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":json.dumps(d)}}]}
        if neurons is not None:r["usage"]={"neurons":neurons}
        return r
    def test_two_calls(self):
        s,c,snaps=self.simulate([self.response(),self.response()])
        self.assertEqual((s["status"],c,s["remaining_planning_estimate"]),("both_held_for_semantic_review",["E1","E2"],8800))
        self.assertEqual([x["model_attempts_reserved"] for x in snaps if x["status"]=="attempt_reserved"],[1,2])
        self.assertNotIn("draft",summary(s,"1","a"*40,10000)["rows"][0])
    def test_drift_no_call(self):
        s,c,_=self.simulate([],fail=True);self.assertEqual((s["status"],c),("held_binding",[]))
    def test_unknown_usage_stops(self):
        s,c,_=self.simulate([self.response(None)]);self.assertEqual((s["status"],c),("usage_unverified",["E1"]))
    def test_above_reserve_stops(self):
        s,c,_=self.simulate([self.response(5000)]);self.assertEqual((s["status"],c),("usage_above_reserve",["E1"]))
    def test_failure_stops(self):
        s,c,_=self.simulate([URLError("error")]);self.assertEqual((s["status"],c),("transport_failure",["E1"]))
    def test_budget_reject(self):
        with self.assertRaises(ValueError):self.simulate([],budget=9999)
    def test_factual_exact_and_drift(self):
        c=dict(case="E2",title="Synthetic",family_hint="test",link="https://example.com",declared_date_utc="2026-12-29")
        ref={"notes":[dict(id=f"E2-S1-P{i}",role="detail_candidate",locator="pressrelease paragraph 1",text=f"Fact {i}") for i in range(1,6)]}
        meta=bridge.factual(c,ref)
        self.assertEqual(bind(c,ref,meta,lambda _:self.fail("unexpected source request")).payload_sha256,meta["payload_sha256"])
        with self.assertRaises(ValueError):bind(c,ref,dict(meta,payload_bytes=1),lambda _:None)

if __name__=="__main__":main()
