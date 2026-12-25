"""V59.3.1: one previously unselected real-event lead, original source only."""
import argparse
import copy
import json
import os
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_integrated_preview_source_evidence as source
D=source.discovery
NEED,SHA,CANON,strict_json=source.NEED,source.SHA,source.CANON,source.strict_json
VERSION="59.3.1"
PINS={**source.CODE_PINS,"test_integrated_preview_source_evidence.py":"6e8263e78240836198cc4d239b0adcb8fb12e57d"}
PLAN={"registry_id":7,"candidate_id":"1a5816a7c5ed72f9b1a81081a5032a7cf16fed553ac8276951ab6d64b496ee5d",
      "case":"local_journalism_funding","path":"/government/news/government-backs-local-journalism-with-6-million-funding-while-careers-campaign-reaches-thousands-of-youngsters",
      "reason":"Preselected from previously unselected metadata: distinguish funding amount, allocation/status and separate campaign outcomes; not a ranking or verified fact.",
      "questions":["What decision or action is announced, by whom, with what status and scope?",
                   "What amount, unit, recipient, period and conditions are actually supported?",
                   "Is the separate campaign outcome part of the funding decision or background? What must not be conflated?"]}

def preflight(root):
    NEED(all(D.git_blob(root/p)==v for p,v in PINS.items()),"Dependency drift")
    return dict(PINS)

def read_input(path):
    source.read_input(path) # validates immutable manifest and original two selections
    data=strict_json((path/"discovery-private.json").read_text())
    return select(data)

def select(data):
    s=data["summary"];rows=data["candidates"]
    NEED(s["candidate_count"]==len(rows)==47 and s["run_id"]==source.RUN,"Registry identity")
    prior_ids={p["candidate_id"] for p in source.PLAN}
    matches=[r for r in rows if r["candidate_id"]==PLAN["candidate_id"]]
    NEED(len(matches)==1 and PLAN["candidate_id"] not in prior_ids and PLAN["path"] not in D.excluded_paths(),"Novel lead eligibility")
    r=matches[0];rec=r["registry_record"]
    NEED(r["registry_id"]==rec["id"]==PLAN["registry_id"] and rec["url"]=="https://www.gov.uk"+PLAN["path"] and
         r["editorial_status"]=="pending_selection" and r["evidence_status"]=="metadata_only" and r["importance_rank"] is None and
         r["writer_authorized"] is False and r["publication_authorized"] is False,"Selected metadata drift")
    NEED(SHA(CANON({"url":rec["url"],"title":rec["title"],"timestamp":rec["published_at"]}))==PLAN["candidate_id"],"Candidate hash")
    return {"plan":copy.deepcopy(PLAN),"registry_record":copy.deepcopy(rec),"metadata_observed_at":s["observed_at_utc"]}

def execute(rid,head,now,pins,selected,fetch,save):
    NEED(selected["plan"]==PLAN,"Fixed selection")
    s={"version":VERSION,"run_id":rid,"head_sha":head,"observed_at_utc":now.isoformat(),
       "metadata_run_id":source.RUN,"metadata_observed_at":selected["metadata_observed_at"],"registry_id":7,
       "candidate_id":PLAN["candidate_id"],"scope":"previously_unselected_metadata_lead_not_new_daily_discovery",
       "source_request_ceiling":1,"source_attempts_reserved":0,"status":"not_started","model_requests":0,
       "event_identity_verified":False,"critical_fact_reference_frozen":False,"writer_authorized":False,
       "publication_authorized":False,"edition_preview_created":False,"code_pins":pins}
    captures=[]
    def persist():save(copy.deepcopy(s),copy.deepcopy(captures))
    persist()
    s.update(status="attempt_reserved",source_attempts_reserved=1);persist()
    try:
        doc=fetch({"path":PLAN["path"]})
        c=source.capture(selected,doc,now)
        observed=source.stamp(selected["metadata_observed_at"])
        if not observed-timedelta(days=7)<=source.stamp(c["first_published_at"])<=observed:
            s.update(status="held_publication_outside_frozen_window")
        else:
            captures.append(c)
            s.update(status="captured_pending_review",body_sha256=c["body_sha256"],paragraph_count=len(c["paragraphs"]),
                     identity_flags=c["identity_flags"],organisation_count=len(c["linked_organisation_titles"]))
    except HTTPError as e:s.update(status="held_http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):s.update(status="held_transport_failure")
    except (ValueError,TypeError,AttributeError,KeyError) as e:
        reasons={"Source path mismatch":"source_identity","Explicit reuse exception":"reuse_exception",
                 "Body absent or oversize":"body_bound","No nonquote prose":"no_nonquote_prose"}
        s.update(status="held_invalid_source",reason=reasons.get(str(e),"invalid_source_contract"))
    persist()
    return s

def run(root,inp,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt reservation")
    pins=preflight(root);selected=read_input(inp);out.mkdir(parents=True,exist_ok=False)
    def save(s,rows):
        D.editorial.engine.atomic_json(out/"source-private.json",{"summary":s,"captures":rows})
        D.editorial.engine.atomic_json(out/"source-summary.json",s)
    s=execute(rid,head,datetime.now(timezone.utc),pins,selected,source.prior.retrieve,save)
    print("Source status:",s["status"],"attempts reserved:",s["source_attempts_reserved"],"model requests:",s["model_requests"])
    NEED(s["source_attempts_reserved"]==1,"Incomplete ledger")

class Tests(unittest.TestCase):
    def setUp(self):
        self.selected=read_input(TEST_INPUT);self.now=datetime(2026,12,25,12,tzinfo=timezone.utc)
    def doc(self):
        return {"base_path":PLAN["path"],"title":self.selected["registry_record"]["title"],
                "first_published_at":"2026-12-23T14:45:17Z","details":{"body":"<p>Fixture fact.</p>"},
                "links":{"organisations":[{"title":"Fixture organisation"}]}}
    def attempt(self,fetch):
        saved=[];calls=[]
        def wrapped(p):calls.append(p);return fetch(p)
        s=execute("1","a"*40,self.now,{},self.selected,wrapped,lambda *a:saved.append(a))
        self.assertEqual(calls,[{"path":PLAN["path"]}]);self.assertEqual(saved[1][0]["status"],"attempt_reserved")
        self.assertEqual(s["source_attempts_reserved"],1);self.assertFalse(s["writer_authorized"]);self.assertFalse(s["critical_fact_reference_frozen"])
        return s,saved
    def test_pinned_metadata(self):self.assertEqual(self.selected["plan"],PLAN)
    def test_pinned_dependencies(self):preflight(Path("."))
    def test_changed_metadata(self):
        data=strict_json((TEST_INPUT/"discovery-private.json").read_text());data["candidates"][6]["registry_record"]["title"]="changed"
        with self.assertRaises(ValueError):select(data)
    def test_old_selection_not_allowed(self):
        self.selected["plan"]=source.PLAN[0]
        with self.assertRaises(ValueError):execute("1","a"*40,self.now,{},self.selected,lambda p:self.fail(),lambda *a:None)
    def test_capture_and_public_redaction(self):
        s,saved=self.attempt(lambda p:self.doc());self.assertEqual(s["status"],"captured_pending_review")
        self.assertEqual(saved[-1][1][0]["body_html"],"<p>Fixture fact.</p>")
        self.assertNotIn("Fixture fact",json.dumps(s));self.assertNotIn(PLAN["path"],json.dumps(s))
        self.assertEqual(s["model_requests"],0);self.assertFalse(s["event_identity_verified"])
    def test_http_once(self):
        def fetch(p):raise HTTPError("",503,"",{},None)
        s,saved=self.attempt(fetch);self.assertEqual(s["status"],"held_http_error");self.assertEqual(saved[-1][1],[])
    def test_transport_once(self):
        def fetch(p):raise URLError("fixture")
        self.assertEqual(self.attempt(fetch)[0]["status"],"held_transport_failure")
    def test_wrong_path(self):
        d=self.doc();d["base_path"]="/government/news/other"
        self.assertEqual(self.attempt(lambda p:d)[0]["reason"],"source_identity")
    def test_rights_exception(self):
        d=self.doc();d["details"]["body"]="<p>All rights reserved.</p>"
        self.assertEqual(self.attempt(lambda p:d)[0]["reason"],"reuse_exception")
    def test_stale_first_publication(self):
        d=self.doc();d["first_published_at"]="2026-12-01T00:00:00Z"
        self.assertEqual(self.attempt(lambda p:d)[0]["status"],"held_publication_outside_frozen_window")
    def test_save_before_request(self):
        def save(s,rows):
            if s["source_attempts_reserved"]:raise OSError("fixture")
        with self.assertRaises(OSError):execute("1","a"*40,self.now,{},self.selected,lambda p:self.fail(),save)

def main():
    global TEST_INPUT
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--self-test",action="store_true")
    p.add_argument("--preflight",action="store_true");p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args();TEST_INPUT=a.input
    if a.self_test:unittest.main(argv=[__file__]);return
    if a.preflight:preflight(Path("."));read_input(a.input);print("Fixed metadata lead validated; zero source/model requests");return
    NEED(a.output is not None and a.reservation is not None,"Output and reservation required");run(Path("."),a.input,a.output,a.reservation)
if __name__=="__main__":main()
