"""V58.13.2: owner-approved bounded source acquisition from the actual 58.13.1 registry.
Private original HTML + indexed prose for review; no Writer input or fact answers yet.
"""
import argparse
import copy
import json
import os
import re
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import test_integrated_preview_discovery as discovery
import test_writer_real_event_batch_preparation as prior
import test_writer_official_context_pair as official

VERSION="58.13.2"
NEED,SHA,CANON,strict_json=discovery.NEED,discovery.SHA,discovery.CANON,discovery.strict_json
RUN="51734039885"
HEAD="04dfd4a55b2ffbade3fd51a0e3126170309fae17"
FILES={
 "discovery-private.json":("58588e111308372c70cea53c8fe701261223bccf1093067334b555450d947fc2",46241),
 "discovery-summary.json":("c498f9407843d92052296997e5677d640796bdb2e62e3c38ac78b99cca18e800",5563)
}
CODE_PINS={**discovery.CODE_PINS,
 "test_integrated_preview_discovery.py":"beb357140d04fd7537c092fb92546892bb105b41",
 "test_writer_official_context_pair.py":"cfd5d65799e4e56e0514dd9ede6228f0532a8f7d"}
PLAN=(
 {"registry_id":33,"candidate_id":"8db939198ba1ca49e3ce7f742fe8cab8c9b1cc279e8aad13655458f62eaa2a6f",
  "case":"fisheries_quota","path":"/government/news/uk-secures-12-billion-in-fishing-quota-deals-for-2027",
  "reason":"numeric scope and status; metadata title and slug differ, slug is not evidence",
  "questions":["What figure, currency/unit, period, and measure does the original body actually state?",
               "What agreement or quota status, parties and scope are supported? What is estimated rather than realised?"]},
 {"registry_id":47,"candidate_id":"81136a2033667853dfa29fefe93e8441451f09c469ae62c2a9bc465ec8ed68cf",
  "case":"competition_investigation","path":"/government/news/cma-provisionally-finds-13-businesses-involved-in-illegal-construction-cartel",
  "reason":"provisional legal finding and attribution; avoid treating allegation as final determination",
  "questions":["What action or finding was announced, by whom and at what procedural stage?",
               "What number, scope and next procedural steps are actually supported? Distinguish provisional findings from final decisions."]}
)
MAX_BODY_CHARS=64000
MAX_PARAGRAPHS=200

def preflight(root):
    NEED(all(discovery.git_blob(root/p)==s for p,s in CODE_PINS.items()),"Dependency drift")
    return dict(CODE_PINS)

def read_input(path):
    NEED((path/"run-id.txt").read_text()==RUN+"\n","Discovery run mismatch")
    m=strict_json((path/"manifest.json").read_text())
    NEED(m.get("version")=="58.13.1" and m.get("run_id")==RUN and m.get("head_sha")==HEAD and m.get("publication_authorized") is False,"Manifest identity")
    NEED(m.get("files")=={k:{"sha256":v[0],"bytes":v[1]} for k,v in FILES.items()},"Manifest evidence mismatch")
    data={}
    for f,(digest,size) in FILES.items():
        raw=(path/f).read_bytes();NEED(len(raw)==size and SHA(raw)==digest,"Frozen source mismatch")
        data[f]=strict_json(raw.decode("utf-8"))
    return select(data["discovery-summary.json"],data["discovery-private.json"])

def select(summary,private):
    NEED(private.get("summary")==summary and summary.get("run_id")==RUN and summary.get("head_sha")==HEAD and
         summary.get("discovery_status")=="parsed" and summary.get("model_requests")==0 and
         summary.get("publication_authorized") is False and summary.get("writer_authorized") is False,"Discovery identity")
    rows=private.get("candidates")
    NEED(isinstance(rows,list) and len(rows)==summary.get("candidate_count")==47 and
         [r["candidate_id"] for r in rows]==summary["candidate_ids"] and len(set(summary["candidate_ids"]))==47,"Candidate census")
    NEED(len({r["registry_record"]["url"] for r in rows})==47,"Unique URLs")
    selected=[]
    for p in PLAN:
        matches=[r for r in rows if r.get("candidate_id")==p["candidate_id"]]
        NEED(len(matches)==1,"Chosen source absent")
        r=matches[0];record=r["registry_record"]
        NEED(r["registry_id"]==record["id"]==p["registry_id"] and record["url"]=="https://www.gov.uk"+p["path"] and
             r["editorial_status"]=="pending_selection" and r["evidence_status"]=="metadata_only" and
             r["importance_rank"] is None and r["writer_authorized"] is False and r["publication_authorized"] is False,"Selection changed")
        NEED(SHA(CANON({"url":record["url"],"title":record["title"],"timestamp":record["published_at"]}))==p["candidate_id"],"Candidate hash")
        selected.append({"plan":copy.deepcopy(p),"registry_record":copy.deepcopy(record)})
    return selected

def stamp(s):
    NEED(isinstance(s,str),"Timestamp absent")
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    NEED(d.tzinfo is not None,"Unzoned timestamp")
    return d.astimezone(timezone.utc)

def names(doc):
    links=doc.get("links",{})
    out=[]
    if isinstance(links,dict):
        for k in ("primary_publishing_organisation","organisations"):
            rows=links.get(k,[])
            if isinstance(rows,list):
                for r in rows:
                    if isinstance(r,dict) and isinstance(r.get("title"),str) and r["title"].strip():
                        name=r["title"].strip()
                        if name not in out:out.append(name)
    return out

def capture(selected,doc,now):
    p=selected["plan"];record=selected["registry_record"]
    NEED(isinstance(doc,dict) and doc.get("base_path")==p["path"],"Source path mismatch")
    title=doc.get("title");NEED(isinstance(title,str) and 0<len(title.strip())<=500,"Title missing or too long")
    first=stamp(doc.get("first_published_at"));NEED(first<=now,"Future first publication")
    updated=doc.get("public_updated_at")
    if updated is not None:NEED(first<=stamp(updated)<=now,"Update timestamp chronology")
    html=doc.get("details",{}).get("body")
    NEED(isinstance(html,str) and 0<len(html.strip())<=MAX_BODY_CHARS,"Body absent or oversize")
    inventory=prior.ParagraphInventory();inventory.feed(html);inventory.close()
    NEED(inventory.current is None and 0<len(inventory.rows)<=MAX_PARAGRAPHS,"Paragraph inventory incomplete")
    NEED(not re.search(r"third.party copyright|not covered by the open government licen[cs]e|all rights reserved",html,re.I) and
         not any(re.search(r"third.party copyright|not covered by the open government licen[cs]e|all rights reserved",t,re.I) for t,_ in inventory.rows),"Explicit reuse exception")
    orgs=names(doc)
    flags=[]
    if " ".join(title.split()).casefold()!=" ".join(record["title"].split()).casefold():flags.append("title_changed_review_required")
    if first.date()!=stamp(record["published_at"]).date():flags.append("metadata_date_not_first_publication")
    if not orgs:flags.append("issuing_organisation_unresolved")
    if re.search(r"<(?:ul|ol|table)\b",html,re.I):flags.append("non_paragraph_content_review_original_html")
    rows=[{"unit_id":f'{p["case"]}-P{i}',"text":t,"quoted":q} for i,(t,q) in enumerate(inventory.rows,1)]
    NEED(any(not r["quoted"] for r in rows),"No nonquote prose")
    return {"candidate_id":p["candidate_id"],"registry_id":p["registry_id"],"case":p["case"],"url":record["url"],
            "metadata_title":record["title"],"metadata_timestamp":record["published_at"],"source_title":title,
            "first_published_at":doc["first_published_at"],"public_updated_at":updated,
            "linked_organisation_titles":orgs,"identity_flags":flags,"body_html":html,
            "body_sha256":SHA(html.encode()),"document_canonical_sha256":SHA(CANON(doc)),
            "paragraphs":rows,"reference_questions":p["questions"],"selection_reason":p["reason"],
            "licence_basis":"GOV.UK official content; prior OGL channel precedent; explicit exception scan only, no blanket rights determination",
            "source_scope_review_complete":False,"event_identity_verified":False,"critical_fact_reference_frozen":False,
            "writer_authorized":False,"publication_authorized":False}

def summary(rid,head,now,pins,rows):
    return {"version":VERSION,"run_id":rid,"head_sha":head,"source_run_id":RUN,"source_head_sha":HEAD,"observed_at_utc":now.isoformat(),
            "scope":"owner_approved_manual_two_candidate_source_capture_not_automated_editor",
            "source_request_ceiling":2,"source_attempts_reserved":sum(r["attempt_reserved"] for r in rows),
            "review_ready_count":sum(r["status"]=="captured_pending_review" for r in rows),"cases":rows,
            "other_candidates_unselected":45,"model_requests":0,"critical_fact_reference_frozen":False,
            "writer_authorized":False,"publication_authorized":False,"edition_preview_created":False,"code_pins":pins}

def execute(rid,head,now,pins,selected,fetch,save):
    rows=[{"candidate_id":s["plan"]["candidate_id"],"registry_id":s["plan"]["registry_id"],
           "case":s["plan"]["case"],"attempt_reserved":0,"status":"not_started"} for s in selected]
    private=[]
    def persist():save(summary(rid,head,now,pins,copy.deepcopy(rows)),copy.deepcopy(private))
    persist()
    for s,r in zip(selected,rows):
        r.update(attempt_reserved=1,status="attempt_reserved");persist()
        try:
            doc=fetch({"path":s["plan"]["path"]})
            captured=capture(s,doc,now)
            private.append(captured)
            r.update(status="captured_pending_review",body_sha256=captured["body_sha256"],paragraph_count=len(captured["paragraphs"]),
                     identity_flags=captured["identity_flags"],organisation_count=len(captured["linked_organisation_titles"]))
        except HTTPError as err:r.update(status="held_http_error",http_status=err.code)
        except (ValueError,TypeError,AttributeError,KeyError,URLError,TimeoutError,OSError):
            r.update(status="held_unavailable_or_invalid")
        persist()
    return summary(rid,head,now,pins,rows)

def run(root,input_dir,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt private reservation")
    pins=preflight(root);selected=read_input(input_dir);now=datetime.now(timezone.utc);out.mkdir(parents=True,exist_ok=False)
    def save(s,rows):
        discovery.editorial.engine.atomic_json(out/"source-capture-private.json",{"summary":s,"captures":rows})
        discovery.editorial.engine.atomic_json(out/"source-capture-summary.json",s)
    s=execute(rid,head,now,pins,selected,prior.retrieve,save)
    print("Source attempts reserved:",s["source_attempts_reserved"],"captured pending review:",s["review_ready_count"],"model requests:",s["model_requests"],flush=True)
    # A held source is a valid experimental outcome; no retry, substitution or fabricated coverage.
    NEED(s["source_attempts_reserved"]==2,"Incomplete execution ledger")

class Tests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,25,12,tzinfo=timezone.utc)
        self.selected=[{"plan":p,"registry_record":{"title":"Fixture title","published_at":"2026-12-21T10:00:00Z","url":"https://www.gov.uk"+p["path"]}} for p in PLAN]
    def doc(self,i=0):
        return {"base_path":PLAN[i]["path"],"title":"Fixture title","first_published_at":"2026-12-21T10:00:00Z",
                "public_updated_at":"2026-12-21T11:00:00Z","details":{"body":"<p>Fixture fact.</p><blockquote><p>Fixture quote.</p></blockquote><ul><li>List detail</li></ul>"},
                "links":{"organisations":[{"title":"Fixture organisation"}]}}
    def test_capture_original_and_index(self):
        c=capture(self.selected[0],self.doc(),self.now)
        self.assertEqual(c["paragraphs"][0]["text"],"Fixture fact.");self.assertTrue(c["paragraphs"][1]["quoted"])
        self.assertIn("List detail",c["body_html"]);self.assertEqual(c["body_sha256"],SHA(c["body_html"].encode()))
        self.assertIn("non_paragraph_content_review_original_html",c["identity_flags"]);self.assertFalse(c["writer_authorized"])
    def test_source_path_mismatch(self):
        with self.assertRaises(ValueError):capture(self.selected[0],self.doc(1),self.now)
    def test_title_and_date_are_review_flags(self):
        d=self.doc();d["title"]="Changed title";d["first_published_at"]="2026-12-20T00:00:00Z"
        x=capture(self.selected[0],d,self.now)
        self.assertIn("title_changed_review_required",x["identity_flags"]);self.assertIn("metadata_date_not_first_publication",x["identity_flags"])
    def test_missing_organisation(self):
        d=self.doc();del d["links"];self.assertIn("issuing_organisation_unresolved",capture(self.selected[0],d,self.now)["identity_flags"])
    def test_bad_date(self):
        for z in ("2026-12-21T10:00:00","2027-01-01T00:00:00Z"):
            d=self.doc();d["first_published_at"]=z
            with self.assertRaises(ValueError):capture(self.selected[0],d,self.now)
    def test_oversize(self):
        d=self.doc();d["details"]["body"]="x"*(MAX_BODY_CHARS+1)
        with self.assertRaises(ValueError):capture(self.selected[0],d,self.now)
    def test_explicit_exception(self):
        d=self.doc();d["details"]["body"]+="<p>All rights reserved</p>"
        with self.assertRaises(ValueError):capture(self.selected[0],d,self.now)
    def test_two_exact_attempts_and_redacted_public(self):
        calls=[];saved=[]
        def fetch(s):calls.append(s["path"]);return self.doc(len(calls)-1)
        s=execute("1","a"*40,self.now,{},self.selected,fetch,lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual(calls,[p["path"] for p in PLAN]);self.assertEqual(s["review_ready_count"],2)
        self.assertEqual(s["source_attempts_reserved"],2);self.assertEqual(s["model_requests"],0)
        self.assertNotIn("Fixture fact",json.dumps(s));self.assertNotIn("reference_questions",json.dumps(s))
        self.assertFalse(s["critical_fact_reference_frozen"]);self.assertEqual(len(saved[-1][1]),2)
    def test_failure_isolated(self):
        calls=[]
        def fetch(s):
            calls.append(s["path"])
            if len(calls)==1:raise HTTPError("",503,"",{},None)
            return self.doc(1)
        s=execute("1","a"*40,self.now,{},self.selected,fetch,lambda *a:None)
        self.assertEqual([r["status"] for r in s["cases"]],["held_http_error","captured_pending_review"])
        self.assertEqual(len(calls),2)
    def test_save_failure_prevents_fetch(self):
        def save(s,rows):
            if s["source_attempts_reserved"]:raise OSError("disk")
        with self.assertRaises(OSError):execute("1","a"*40,self.now,{},self.selected,lambda x:self.fail(),save)
    def test_no_quote_only(self):
        d=self.doc();d["details"]["body"]="<blockquote><p>Quote only.</p></blockquote>"
        with self.assertRaises(ValueError):capture(self.selected[0],d,self.now)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--input",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.input is not None,"Frozen discovery input required")
    if a.preflight:
        code=preflight(a.root);selected=read_input(a.input)
        print(json.dumps({"code_pins":code,"selected_registry_ids":[s["plan"]["registry_id"] for s in selected],"source_requests":0,"model_requests":0}),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output/reservation")
        run(a.root,a.input,a.output,a.reservation)
if __name__=="__main__":main()
