"""V59.3.2: predeclared bounded eligibility screen; no Writer or semantic clearance."""
import argparse
import copy
import json
import os
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_fidelity_reader_critical_source as prior
source=prior.source
D,NEED,SHA,CANON,strict_json=prior.D,prior.NEED,prior.SHA,prior.CANON,prior.strict_json
VERSION="59.3.2"
PINS={**prior.PINS,"test_fidelity_reader_critical_source.py":"be336739c2d699949f371650b433bfa1233be356"}
OLD_FILES={
 "manifest.json":("0736b045a962b0b9c3e23111926cb5a4fe5e53496d31739bca106ee20a12194b",476),
 "source-private.json":("1906dd5835239a19f58b337f9b2a3875b15c7e85703af0db78184719b51c46a1",1569),
 "source-summary.json":("1dcb27d8f281d2e8e36009f5ea39b900f26f48a140058385b9cb3866fe15597e",1540),
 "run-id.txt":("d5900a714b459c8a554e0be8669a528cfff2ecc86a2fe2440f4a2554a3c3bdaa",12)}
PLAN=(
 {"registry_id":12,"candidate_id":"4dd693e804c6b2dc77f5ca1008b9f4dc0725306ed656a7020d461de090ea7636",
  "case":"vacant_shops_fund","path":"/government/news/scourge-of-boarded-up-shops-to-be-tackled-under-125-million-fund",
  "reason":"Policy funding/status and scope; preselected by metadata only.",
  "questions":["What action and amount are announced, by whom and with which scope?","What is committed, planned or already implemented; which eligibility and timeframe matter?"]},
 {"registry_id":25,"candidate_id":"e21f1e533983a48314e3dbfeeaa323cce85a95139669bc8bfc0bce5a778c50af",
  "case":"marshall_scholarship_awards","path":"/government/news/56-american-leaders-awarded-marshall-scholarships-to-study-in-uk",
  "reason":"Different event type: award status, cohort size and programme scope; metadata only.",
  "questions":["Who made what award, to whom, for which cohort and timeframe?","What does the count measure; what is decided versus future activity?"]},
 {"registry_id":31,"candidate_id":"ae16819d78dd41209ecd1433ca5214e9695977b6b9c5467d152fcc652178b217",
  "case":"waterways_consultation","path":"/government/news/people-across-england-can-help-shape-how-local-waterways-are-protected",
  "reason":"Different event type: proposed participation versus final decision; metadata only.",
  "questions":["What process has opened, who can participate and within which scope/time?","What is consultation or proposal versus a binding decision?"]})
def preflight(root):
    NEED(all(D.git_blob(root/p)==v for p,v in PINS.items()),"Dependency drift")
    return dict(PINS)

def verify_old(path):
    for f,(digest,size) in OLD_FILES.items():
        b=(path/f).read_bytes();NEED(len(b)==size and SHA(b)==digest,"Prior actual evidence mismatch")
    summary=strict_json((path/"source-summary.json").read_text())
    private=strict_json((path/"source-private.json").read_text())
    NEED(summary["run_id"]=="51758951873" and summary["status"]=="held_publication_outside_frozen_window" and
         private=={"summary":summary,"captures":[]} and summary["source_attempts_reserved"]==1 and summary["model_requests"]==0,
         "Prior hold identity")
    return summary

def select(data):
    s=data["summary"];rows=data["candidates"]
    NEED(s["candidate_count"]==len(rows)==47 and s["run_id"]==source.RUN,"Registry identity")
    prev={p["candidate_id"] for p in source.PLAN}|{prior.PLAN["candidate_id"]}
    excluded=D.excluded_paths()|{p["path"] for p in source.PLAN}|{prior.PLAN["path"]}
    NEED(len({p["candidate_id"] for p in PLAN})==len({p["path"] for p in PLAN})==3,"Plan uniqueness")
    out=[]
    for p in PLAN:
        matches=[r for r in rows if r["candidate_id"]==p["candidate_id"]]
        NEED(len(matches)==1 and p["candidate_id"] not in prev and p["path"] not in excluded,"Novel lead eligibility")
        r=matches[0];rec=r["registry_record"]
        NEED(r["registry_id"]==rec["id"]==p["registry_id"] and rec["url"]=="https://www.gov.uk"+p["path"] and
             r["editorial_status"]=="pending_selection" and r["evidence_status"]=="metadata_only" and r["importance_rank"] is None and
             r["writer_authorized"] is False and r["publication_authorized"] is False,"Selected metadata drift")
        NEED(SHA(CANON({"url":rec["url"],"title":rec["title"],"timestamp":rec["published_at"]}))==p["candidate_id"],"Candidate hash")
        out.append({"plan":copy.deepcopy(p),"registry_record":copy.deepcopy(rec),"metadata_observed_at":s["observed_at_utc"]})
    return out

def read_input(path,old):
    prior.read_input(path);verify_old(old)
    return select(strict_json((path/"discovery-private.json").read_text()))

def diagnostics(selected,doc):
    observed=source.stamp(selected["metadata_observed_at"])
    lower=observed-timedelta(days=7)
    result={"registry_id":selected["plan"]["registry_id"],"metadata_timestamp":selected["registry_record"]["published_at"],
            "metadata_timestamp_type":"search_public_timestamp_not_event_date","window_start":lower.isoformat(),
            "window_end":observed.isoformat(),"identity_path_matches":False,"first_published_at":None,
            "public_updated_at":None,"first_timestamp_state":"unavailable","update_timestamp_state":"unavailable","window_comparison":"unknown"}
    if not isinstance(doc,dict) or doc.get("base_path")!=selected["plan"]["path"]:return result
    result["identity_path_matches"]=True
    for key,state in (("first_published_at","first_timestamp_state"),("public_updated_at","update_timestamp_state")):
        if doc.get(key) is None:result[state]="absent";continue
        try:result[key]=source.stamp(doc[key]).isoformat();result[state]="parsed"
        except (ValueError,TypeError,AttributeError,OverflowError):result[state]="invalid"
    if result["first_published_at"]:
        first=source.stamp(result["first_published_at"])
        result["window_comparison"]="before" if first<lower else "after" if first>observed else "within"
    return result

def execute(rid,head,now,pins,selected,fetch,save):
    NEED(tuple(x["plan"] for x in selected)==PLAN,"Fixed ordered plan")
    observed=selected[0]["metadata_observed_at"]
    NEED(all(x["metadata_observed_at"]==observed for x in selected),"Frozen window identity")
    s={"version":VERSION,"run_id":rid,"head_sha":head,"observed_at_utc":now.isoformat(),
       "metadata_run_id":source.RUN,"metadata_observed_at":observed,"prior_hold_run_id":"51758951873",
       "scope":"ordered_preselected_eligibility_screen_not_new_daily_discovery","source_request_ceiling":3,
       "source_attempts_reserved":0,"status":"not_started","selected_registry_id":None,"model_requests":0,
       "event_identity_verified":False,"critical_fact_reference_frozen":False,"writer_authorized":False,
       "publication_authorized":False,"edition_preview_created":False,"code_pins":pins,
       "cases":[{"registry_id":p["registry_id"],"candidate_id":p["candidate_id"],"attempt_reserved":0,"status":"not_started"} for p in PLAN]}
    captures=[];details=[]
    def persist():save(copy.deepcopy(s),copy.deepcopy(captures),copy.deepcopy(details))
    persist()
    for x,r in zip(selected,s["cases"]):
        s["source_attempts_reserved"]+=1;r.update(status="attempt_reserved",attempt_reserved=1)
        diag=diagnostics(x,None);details.append(diag);persist()
        try:
            doc=fetch({"path":x["plan"]["path"]})
        except HTTPError as e:r.update(status="held_http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):r.update(status="held_transport_failure")
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError):r.update(status="held_invalid_source",reason="invalid_source_contract")
        else:
            # Persistence errors must propagate, not be mistaken for a source hold.
            diag.update(diagnostics(x,doc));persist()
            try:
                c=source.capture(x,doc,now)
                if diag["window_comparison"]!="within":
                    r.update(status="held_publication_outside_frozen_window")
                else:
                    captures.append(c);r.update(status="captured_pending_review",body_sha256=c["body_sha256"],
                      paragraph_count=len(c["paragraphs"]),identity_flags=c["identity_flags"],organisation_count=len(c["linked_organisation_titles"]))
                    s.update(status="captured_pending_review",selected_registry_id=r["registry_id"])
            except (ValueError,TypeError,AttributeError,KeyError,OverflowError) as e:
                reasons={"Source path mismatch":"source_identity","Explicit reuse exception":"reuse_exception","Body absent or oversize":"body_bound","No nonquote prose":"no_nonquote_prose"}
                r.update(status="held_invalid_source",reason=reasons.get(str(e),"invalid_source_contract"))
        diag["status"]=r["status"];persist()
        if captures:break
    for r in s["cases"]:
        if r["status"]=="not_started":r["status"]="not_attempted_after_eligible"
    if not captures:s["status"]="ceiling_reached_no_eligible"
    persist();return s

def run(root,inp,old,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt reservation")
    pins=preflight(root);selected=read_input(inp,old);out.mkdir(parents=True,exist_ok=False)
    def save(s,rows,diagnostic):
        D.editorial.engine.atomic_json(out/"source-private.json",{"summary":s,"captures":rows,"eligibility_diagnostics":diagnostic})
        D.editorial.engine.atomic_json(out/"source-summary.json",s)
    s=execute(rid,head,datetime.now(timezone.utc),pins,selected,source.prior.retrieve,save)
    print("Screen status:",s["status"],"attempts reserved:",s["source_attempts_reserved"],"model requests:",s["model_requests"])
    NEED(1<=s["source_attempts_reserved"]<=3 and s["status"] in {"captured_pending_review","ceiling_reached_no_eligible"},"Incomplete ledger")

class Tests(unittest.TestCase):
    def setUp(self):
        self.selected=read_input(TEST_INPUT,OLD_INPUT);self.now=datetime(2026,12,25,12,tzinfo=timezone.utc)
    def doc(self,i=0,first="2026-12-23T00:00:00Z"):
        return {"base_path":PLAN[i]["path"],"title":self.selected[i]["registry_record"]["title"],"first_published_at":first,
                "details":{"body":"<p>Fixture fact.</p>"},"links":{"organisations":[{"title":"Fixture organisation"}]}}
    def attempt(self,fetch):
        calls=[];saved=[]
        def wrapped(p):calls.append(p);return fetch(len(calls)-1)
        s=execute("1","a"*40,self.now,{},self.selected,wrapped,lambda *a:saved.append(a))
        self.assertEqual(calls,[{"path":p["path"]} for p in PLAN[:len(calls)]])
        self.assertEqual(s["source_attempts_reserved"],len(calls));self.assertFalse(s["writer_authorized"]);self.assertFalse(s["critical_fact_reference_frozen"])
        self.assertEqual(s["model_requests"],0);return s,saved
    def test_dependencies(self):preflight(Path("."))
    def test_old_hold_is_pinned(self):self.assertEqual(verify_old(OLD_INPUT)["run_id"],"51758951873")
    def test_fixed_order(self):self.assertEqual(tuple(x["plan"] for x in self.selected),PLAN)
    def test_changed_metadata(self):
        d=strict_json((TEST_INPUT/"discovery-private.json").read_text());d["candidates"][11]["registry_record"]["title"]="changed"
        with self.assertRaises(ValueError):select(d)
    def test_order_cannot_change(self):
        with self.assertRaises(ValueError):execute("1","a"*40,self.now,{},list(reversed(self.selected)),lambda p:self.fail(),lambda *a:None)
    def test_first_eligible_stops(self):
        s,saved=self.attempt(lambda i:self.doc(i));self.assertEqual(s["selected_registry_id"],12);self.assertEqual(s["source_attempts_reserved"],1)
        self.assertEqual([x["status"] for x in s["cases"]],["captured_pending_review","not_attempted_after_eligible","not_attempted_after_eligible"])
        self.assertEqual(len(saved[-1][1]),1);self.assertNotIn("Fixture fact",json.dumps(s));self.assertNotIn("first_published_at",json.dumps(s))
    def test_second_eligible_retains_hold(self):
        s,saved=self.attempt(lambda i:self.doc(i,"2026-12-01T00:00:00Z" if i==0 else "2026-12-21T00:00:00Z"))
        self.assertEqual(s["selected_registry_id"],25);self.assertEqual(s["source_attempts_reserved"],2)
        self.assertEqual(saved[-1][2][0]["window_comparison"],"before");self.assertEqual(saved[-1][2][0]["first_published_at"],"2026-12-01T00:00:00+00:00")
        self.assertEqual(len(saved[-1][1]),1)
    def test_all_held_stops(self):
        s,saved=self.attempt(lambda i:self.doc(i,"2026-12-01T00:00:00Z"));self.assertEqual(s["status"],"ceiling_reached_no_eligible")
        self.assertEqual(s["source_attempts_reserved"],3);self.assertEqual(saved[-1][1],[]);self.assertEqual(len(saved[-1][2]),3)
    def test_after_snapshot_recorded(self):
        d=self.doc(0,"2026-12-25T06:00:00Z");d["public_updated_at"]="2026-12-25T07:00:00Z"
        s,saved=self.attempt(lambda i:d if i==0 else self.doc(i))
        self.assertEqual(saved[-1][2][0]["window_comparison"],"after")
        self.assertEqual(saved[-1][2][0]["public_updated_at"],"2026-12-25T07:00:00+00:00")
    def test_invalid_timestamp_recorded(self):
        s,saved=self.attempt(lambda i:self.doc(i,"not-a-date") if i==0 else self.doc(i))
        self.assertEqual(saved[-1][2][0]["first_timestamp_state"],"invalid")
        self.assertEqual(s["cases"][0]["status"],"held_invalid_source")
    def test_identity_mismatch_no_timestamp_attribution(self):
        d=self.doc(0);d["base_path"]="/government/news/unrelated"
        s,saved=self.attempt(lambda i:d if i==0 else self.doc(i))
        self.assertFalse(saved[-1][2][0]["identity_path_matches"]);self.assertIsNone(saved[-1][2][0]["first_published_at"])
    def test_http_and_transport_continue(self):
        def fetch(i):
            if i==0:raise HTTPError("",503,"",{},None)
            if i==1:raise URLError("fixture")
            return self.doc(i)
        s,saved=self.attempt(fetch);self.assertEqual([r["status"] for r in s["cases"]],["held_http_error","held_transport_failure","captured_pending_review"])
    def test_rights_hold_retains_dates_not_body(self):
        d=self.doc();d["details"]["body"]="<p>All rights reserved.</p>"
        s,saved=self.attempt(lambda i:d if i==0 else self.doc(i))
        self.assertEqual(s["cases"][0]["reason"],"reuse_exception");self.assertEqual(saved[-1][2][0]["window_comparison"],"within")
        self.assertNotIn("All rights reserved",json.dumps(saved[-1]))
    def test_save_before_request(self):
        def save(s,rows,diag):
            if s["source_attempts_reserved"]:raise OSError("fixture")
        with self.assertRaises(OSError):execute("1","a"*40,self.now,{},self.selected,lambda p:self.fail(),save)
    def test_diagnostic_save_failure_stops_screen(self):
        calls=[]
        def fetch(p):calls.append(p);return self.doc(0)
        def save(s,rows,diag):
            if diag and diag[0]["identity_path_matches"]:raise OSError("fixture")
        with self.assertRaises(OSError):execute("1","a"*40,self.now,{},self.selected,fetch,save)
        self.assertEqual(len(calls),1)
    def test_window_boundaries(self):
        for t in ("window_start","window_end"):
            diag=diagnostics(self.selected[0],self.doc());self.assertEqual(diagnostics(self.selected[0],self.doc(0,diag[t]))["window_comparison"],"within")

def main():
    global TEST_INPUT,OLD_INPUT
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--old",type=Path,required=True)
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args();TEST_INPUT=a.input;OLD_INPUT=a.old
    if a.self_test:unittest.main(argv=[__file__]);return
    if a.preflight:preflight(Path("."));read_input(a.input,a.old);print("Fixed ordered leads and prior hold verified; zero source/model requests");return
    NEED(a.output is not None and a.reservation is not None,"Output and reservation required");run(Path("."),a.input,a.old,a.output,a.reservation)
if __name__=="__main__":main()
