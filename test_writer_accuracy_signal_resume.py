"""V58.12.2 one separately authorized continuation after actual HTTP408.
Reuse unchanged V58.12.1 request, transport, parser, source/Writer/reference pins.
Historical failure stays separate; no further retry, editing or publication.
"""
import argparse
import copy
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_writer_accuracy_signal as old

VERSION="58.12.2"
HISTORY_RUN="51730780320"
HISTORY_HEAD="de5b6c4169733780ec5b8a33ae02f6c2b88075e6"
PINS={
    "manifest.json":"e8a8c2deba8c53d76604c34a3e15332a73128e9ea693052ea8e907b55625dfd8",
    "accuracy-summary.json":"3b9e16d31eb50d7c2809a7a87693f933500a3c2da2e727d73c65134f7e9b40cf",
    "accuracy-review-private.json":"0f9be74d777dd81719e4a372efcb2103680f60f349fadc68eb66fcdda6acb2e0",
}
NEED,SHA,CANON,strict_json=old.NEED,old.SHA,old.CANON,old.strict_json
prior,candidate=old.prior,old.candidate


def replay_failure(root,b):
    NEED((root/"run-id.txt").read_bytes()==(HISTORY_RUN+"\n").encode(),"Historical reservation")
    docs={}
    for n,pin in PINS.items():
        raw=(root/n).read_bytes()
        NEED(SHA(raw)==pin,"Historical evidence pin mismatch: "+n)
        docs[n]=(raw,strict_json(raw.decode("utf-8")))
    m=docs["manifest.json"][1];s=docs["accuracy-summary.json"][1];r=docs["accuracy-review-private.json"][1]
    NEED(m["version"]==old.VERSION and m["run_id"]==HISTORY_RUN and m["head_sha"]==HISTORY_HEAD and
         m["source_run"]==prior.SOURCE_RUN and m["writer_run"]==old.boundary.RUN and
         m["publication_authorized"] is False and set(m["files"])==set(PINS)-{"manifest.json"},"Historical manifest identity")
    for n,v in m["files"].items():
        raw=docs[n][0];NEED(v=={"sha256":SHA(raw),"bytes":len(raw)},"Historical manifest replay")
    NEED(r["summary"]==s and s["version"]==old.VERSION and s["run_id"]==HISTORY_RUN and s["head_sha"]==HISTORY_HEAD and
         s["model"]==candidate.MODEL and s["provider"]==candidate.PROVIDER and
         s["source_run"]==prior.SOURCE_RUN and s["writer_run"]==old.boundary.RUN and s["reference_sha256"]==old.REFERENCE_PIN and
         s["binding"]==old.metadata(b) and s["request_ceiling"]==s["attempts_reserved"]==1 and
         s["stop"]=="http_error" and s["initial_confirmed_planning_budget"]==s["per_call_planning_reserve"]==4500 and
         s["remaining_planning_estimate"] is None and s["billing_verified"] is False and
         s["publisher_requests"]==s["gemini_requests"]==0 and
         s["draft_modified"] is s["semantic_evaluation_complete"] is s["publication_authorized"] is s["edit_authorized"] is False,
         "Historical summary identity")
    NEED(len(r["rows"])==len(s["rows"])==1 and r["rows"]==s["rows"],"Historical row census")
    row=r["rows"][0]
    expected={**old.metadata(b),"attempt":1,"outcome":"http_error","remaining_planning_before":4500,
              "reserve_neurons":4500,"http_status":408,"seconds":120.405,"planning_debit":None,"remaining_planning_after":None}
    NEED(row==expected,"Historical failure or absent usage mismatch")
    return row


def preflight(source,history,latest,reference,previous,failed):
    b=old.preflight(source,history,latest,reference,previous)
    NEED((b.payload_sha256,b.binding_id)==(old.PAYLOAD_PIN,old.BINDING_PIN),"Unchanged request required")
    historical=replay_failure(failed,b)
    return b,historical


def public_row(row):
    return {k:v for k,v in row.items() if k not in {"raw_response_base64","raw_response_sha256","findings"}}


def assemble(b,historical,new,rid,head,budget,left,stop):
    rows=[{**historical,"origin_run":HISTORY_RUN,"new_request":False,"diagnostic_attempt":1}]+[
           {**r,"origin_run":rid,"new_request":True,"diagnostic_attempt":2} for r in new]
    NEED(len(new)<=1,"One new attempt ceiling")
    summary={"version":VERSION,"run_id":rid,"head_sha":head,"model":candidate.MODEL,"provider":candidate.PROVIDER,
             "source_run":prior.SOURCE_RUN,"writer_run":old.boundary.RUN,"reference_sha256":old.REFERENCE_PIN,
             "previous_run":HISTORY_RUN,"previous_head_sha":HISTORY_HEAD,"previous_manifest_sha256":PINS["manifest.json"],
             "binding":old.metadata(b),"new_request_ceiling":1,"new_attempts_reserved":len(new),"total_attempts_reserved":len(rows),
             "prior_usage_unknown":True,"stop":stop,"initial_confirmed_planning_budget":budget,
             "per_call_planning_reserve":prior.PER_CALL_RESERVE,"remaining_planning_estimate":left,"billing_verified":False,
             "publisher_requests":0,"gemini_requests":0,"draft_modified":False,"semantic_evaluation_complete":False,
             "publication_authorized":False,"edit_authorized":False,"rows":[public_row(r) for r in rows]}
    return summary,{"summary":summary,"rows":rows}


def run(source,history,latest,reference,previous,failed,out,reservation,confirmed,available):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and rid!=HISTORY_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text()==rid+"\n","Confirmed new first-attempt reservation")
    budget=prior.validate_budget(available)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    b,historical=preflight(source,history,latest,reference,previous,failed)
    out.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        s,r=assemble(b,historical,rows,rid,head,budget,left,stop)
        candidate.atomic(out/"accuracy-review-private.json",r)
        candidate.atomic(out/"accuracy-summary.json",s)
    rows,left,stop=old.execute(b,budget,lambda b:old.request_once(b,account,token),save)
    print("New Accuracy attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left,flush=True)
    if stop!="complete":raise SystemExit(1)


class Tests(unittest.TestCase):
    def setUp(self):
        t=old.Tests();t.setUp();self.test=t;self.b=t.b
        self.historical={**old.metadata(self.b),"attempt":1,"outcome":"http_error","http_status":408,
                         "remaining_planning_before":4500,"reserve_neurons":4500,"seconds":120.405,
                         "planning_debit":None,"remaining_planning_after":None}
    def test_history_separate(self):
        s,r=assemble(self.b,self.historical,[],"999","a"*40,4500,4500,"not_started")
        self.assertEqual(s["new_attempts_reserved"],0);self.assertEqual(s["total_attempts_reserved"],1)
        self.assertTrue(s["prior_usage_unknown"]);self.assertEqual(s["remaining_planning_estimate"],4500)
        self.assertEqual({k:v for k,v in r["rows"][0].items() if k not in ("origin_run","new_request","diagnostic_attempt")},self.historical)
    def test_one_success_redacted(self):
        calls=[];saved=[]
        rows,left,stop=old.execute(self.b,4500,lambda b:(calls.append(b),CANON(self.test.response()))[1],lambda *a:saved.append(copy.deepcopy(a)))
        s,r=assemble(self.b,self.historical,rows,"999","a"*40,4500,left,stop)
        self.assertEqual((calls,s["stop"],s["new_attempts_reserved"],s["total_attempts_reserved"]),([self.b],"complete",1,2))
        self.assertEqual([x["diagnostic_attempt"] for x in s["rows"]],[1,2])
        self.assertEqual([x["new_request"] for x in s["rows"]],[False,True])
        self.assertNotIn("findings",s["rows"][1]);self.assertIn("findings",r["rows"][1])
        self.assertFalse(s["edit_authorized"]);self.assertFalse(s["publication_authorized"])
        self.assertEqual([x[2] for x in saved],["not_started","attempt_reserved","complete"])
    def test_second_failure_ends(self):
        from urllib.error import HTTPError
        calls=[]
        def req(b):calls.append(b);raise HTTPError("https://example.invalid",408,"",{},None)
        rows,left,stop=old.execute(self.b,4500,req,lambda *a:None)
        s,r=assemble(self.b,self.historical,rows,"999","a"*40,4500,left,stop)
        self.assertEqual((len(calls),s["stop"],s["remaining_planning_estimate"]),(1,"http_error",None))
        self.assertEqual([x["http_status"] for x in r["rows"]],[408,408])
    def test_excess_rows_rejected(self):
        with self.assertRaises(ValueError):assemble(self.b,self.historical,[{},{}],"999","a"*40,4500,0,"complete")
    def test_missing_billing_not_zero(self):
        s,_=assemble(self.b,self.historical,[],"999","a"*40,6000,6000,"not_started")
        self.assertTrue(s["prior_usage_unknown"]);self.assertFalse(s["billing_verified"])
    def test_wrong_reservation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"run-id.txt").write_text("wrong\n")
            with self.assertRaises(ValueError):replay_failure(p,self.b)
    def test_pin_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"run-id.txt").write_text(HISTORY_RUN+"\n")
            for n in PINS:(p/n).write_text("{}")
            with self.assertRaises(ValueError):replay_failure(p,self.b)
    def test_no_confirmation(self):
        with patch.object(old,"request_once") as req:
            with self.assertRaises(ValueError):run(*([Path(".")]*8),False,"4500")
            req.assert_not_called()
    def test_old_run_not_reused(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,dict(GITHUB_RUN_ID=HISTORY_RUN,GITHUB_SHA="a"*40,GITHUB_REF="refs/heads/dev/v58-writer",GITHUB_RUN_ATTEMPT="1")):
            p=Path(d)/"res";p.write_text(HISTORY_RUN+"\n")
            with patch.object(old,"request_once") as req:
                with self.assertRaises(ValueError):run(*([Path(".")]*7),p,True,"4500")
                req.assert_not_called()


def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    for n in ("source","history","latest","reference","previous","failed","output","reservation"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(all(x is not None for x in (a.source,a.history,a.latest,a.reference,a.previous,a.failed)),"Frozen input and failed history required")
    args=(a.source,a.history,a.latest,a.reference,a.previous,a.failed)
    if a.preflight:
        b,h=preflight(*args);print(json.dumps({"binding":old.metadata(b),"previous_run":HISTORY_RUN,"previous_http_status":h["http_status"],
                                               "prior_usage_unknown":True,"new_request_ceiling":1,"model_requests":0}),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output/reservation")
        run(*args,a.output,a.reservation,a.confirmed,a.available_neurons)


if __name__=="__main__":main()
