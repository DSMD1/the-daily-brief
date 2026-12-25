"""V59.4 retrospective literal lead comparison: manual assessment, not truth gate."""
import argparse
import base64
import json
import re
import unittest
from pathlib import Path
import test_fidelity_risk_triage as t
import test_fidelity_focused_verification as v

NEED,SHA,CANON,strict_json=t.NEED,t.SHA,t.CANON,t.strict_json
VERSION="59.4"
ORIGIN="four_frozen_known_cases_retrospective_not_blind"
REF="140c0550dc2e27a89755de38eba1ab6ce4f98a60a96f5b36a387c29ba936a0a6"
CRITERIA=["reader_critical","useful_context","unsupported_claim"]
STATUS={"supported","absent","partial","unsupported"}

def first_paragraph(text):
    # No trimming, rewriting, sentence selection or concatenation.
    lead=text.split("\n\n",1)[0]
    NEED(bool(lead.strip()),"Empty opening paragraph")
    return lead

def frozen_cases(root,source,prepared,actual,assessment,verifier_actual,verifier_assessment):
    # Check original history and exact source binding before any comparison.
    t.inputs(root)
    original,_,held=t.recovery.inputs(root)
    bs,rs,p=t.boundary.replay(root/"fosse-source",root/"fosse-history",root/"fosse-latest")
    row=rs[0];raw=base64.b64decode(row["raw_response_base64"],validate=True)
    NEED(SHA(raw)==row["raw_response_sha256"],"Roads raw response")
    x=t.boundary.content_boundary(bs[0],strict_json(raw.decode()),bs[0].binding_id)
    NEED(x["content_status"]=="content_candidate","Roads status")
    cases=original+[(x["content_candidate"],{"sources":p["cases"][0]["view"]["sources"],"evidence":p["cases"][0]["view"]["evidence"]})]
    b=v.preflight(Path("."),source,prepared,actual,assessment)
    m,files=v.writer.pinned(verifier_actual,"d45f2c5b453bb4beba41329c461d29dccaaca611d051b91b596efc3303dcfe68",{
       "verification-private.json":("337d84b2dcfe1fd6f76c4363ba3b41d153f9de7d8cb46687c927c0d0fa8fced3",10415),
       "verification-summary.json":("542497aab3e1b1404751c0755825f2bf8a1c16aa3bd61e21a2b4ac8055a56b43",3364)})
    s=files["verification-summary.json"];p=files["verification-private.json"]
    NEED(m["run_id"]==s["run_id"]=="51793437767" and p["summary"]==s and (verifier_actual/"run-id.txt").read_text()==s["run_id"]+"\n" and s["original_held"] and not s["publication_authorized"],"Original hold")
    NEED(len(p["rows"])==1,"Prior one verifier")
    row=p["rows"][0];raw=base64.b64decode(row["raw_response_base64"],validate=True)
    NEED(SHA(raw)==row["raw_response_sha256"]=="1b0b58b2e89f3d3061158ddef54a52c69bfefd6dc84a0c5396fdac8d4578bd4a","Verifier raw response")
    replay=v.assess(b,strict_json(raw.decode()))
    NEED(all(row[k]==val for k,val in replay.items()),"Verifier replay")
    NEED(v.assemble(b,s["run_id"],s["head_sha"],s["initial_confirmed_planning_budget"],p["rows"],s["remaining_planning_estimate"],s["stop"])==(s,p),"Exact verifier replay")
    raw=verifier_assessment.read_bytes()
    NEED(SHA(raw)=="645a942a320d79c6dfc18c960b783ba45eb1dbefaa234fbfe9ab0c078d2d480b","Prior verdict pin")
    a=strict_json(raw.decode())
    NEED(a["manual_disposition"]=="false_reassurance_material_known_error" and a["verification_result"]==row["proposed"] and a["publication_authorized"] is False,"Prior verdict")
    fund=strict_json((actual/"reader-drafts.json").read_text())["drafts"][0]["draft"]
    view=strict_json((prepared/"writer-packet-private.json").read_text())["view"]
    cases.append((fund,{"sources":view["sources"],"evidence":view["evidence"]}))
    return cases

def build(cases,ref):
    NEED(ref["version"]==VERSION and ref["origin"]==ORIGIN and ref["criteria"]==CRITERIA and ref["publication_authorized"] is False,"Manual reference identity")
    NEED(len(cases)==len(ref["cases"])==4,"Exactly four cases")
    rows=[];private=[]
    for (d,s),r in zip(cases,ref["cases"]):
        original,lead=d["summary"],first_paragraph(d["full_story"])
        NEED(r["event"]==d["id"] and r["draft_sha256"]==SHA(CANON(d)) and r["scope_sha256"]==SHA(CANON(s)),"Historical case binding")
        NEED(r["summary_sha256"]==SHA(original.encode()) and r["lead_sha256"]==SHA(lead.encode()),"Exact manual reading binding")
        ids={x["unit_id"] for x in s["evidence"]}
        facts=r["facts"]
        NEED(facts and len({x["id"] for x in facts})==len(facts) and all(x["category"] in CRITERIA and x["summary"] in STATUS and x["lead"] in STATUS and x["source_ids"] and set(x["source_ids"])<=ids for x in facts),"Invalid manual labels")
        def count(cat,side,status):return sum(f["category"]==cat and f[side]==status for f in facts)
        def lost(cat):return sum(f["category"]==cat and f["summary"]=="supported" and f["lead"]!="supported" for f in facts)
        rows.append({"event":d["id"],"summary_chars":len(original),"literal_lead_chars":len(lead),"original_equal_to_lead":original==lead,
           "critical_supported_summary":count("reader_critical","summary","supported"),"critical_supported_lead":count("reader_critical","lead","supported"),
           "critical_supported_lost":lost("reader_critical"),"useful_supported_lost":lost("useful_context"),
           "known_unsupported_removed":sum(f["summary"]=="unsupported" and f["lead"]=="absent" for f in facts),
           "new_partial_or_unsupported":sum(f["summary"]=="absent" and f["lead"] in ("partial","unsupported") for f in facts),
           "manual_reading":r["reader_verdict"],"publication_authorized":False})
        private.append({"event":d["id"],"original_summary":original,"literal_body_opening":lead,"source":s,"adjudication":r})
    return {"version":VERSION,"origin":ORIGIN,"case_count":4,"rows":rows,"source_requests":0,"model_requests":0,
       "semantic_gate_validated":False,"automatic_replacement_authorized":False,"rank_authorized":False,"publication_authorized":False,
       "originals_unchanged":True,"prospective_writer_test_required":True}, {"version":VERSION,"cases":private,"publication_authorized":False}

def main():
    p=argparse.ArgumentParser()
    for name in ("input","source","prepared","actual","assessment","verifier-actual","verifier-assessment","reference","output"):
        p.add_argument("--"+name,type=Path,required=name!="output")
    p.add_argument("--self-test",action="store_true");a=p.parse_args()
    cs=frozen_cases(a.input,a.source,a.prepared,a.actual,a.assessment,a.verifier_actual,a.verifier_assessment)
    raw=a.reference.read_bytes();NEED(SHA(raw)==REF,"Frozen manual reference")
    ref=strict_json(raw.decode())
    s,d=build(cs,ref)
    if a.self_test:
        class Tests(unittest.TestCase):
            def test_exact_lead(self):self.assertEqual(first_paragraph("  A.\nB.\n\nC."),"  A.\nB.")
            def test_all_four(self):self.assertEqual(len(s["rows"]),4)
            def test_no_authorization(self):self.assertFalse(any(s[k] for k in ("semantic_gate_validated","automatic_replacement_authorized","rank_authorized","publication_authorized")))
            def test_no_calls(self):self.assertEqual((s["source_requests"],s["model_requests"]),(0,0))
            def test_exact_text(self):
                for (draft,_),case in zip(cs,d["cases"]):
                    self.assertEqual(case["original_summary"],draft["summary"])
                    self.assertEqual(case["literal_body_opening"],draft["full_story"].split("\n\n")[0])
            def test_no_mutation(self):
                before=CANON(cs);build(cs,ref);self.assertEqual(before,CANON(cs))
            def test_negative_controls(self):
                self.assertGreater(sum(r["useful_supported_lost"]+r["critical_supported_lost"] for r in s["rows"]),0)
                self.assertEqual(sum(r["known_unsupported_removed"] for r in s["rows"]),1)
            def test_ref_drift(self):
                import copy
                bad=copy.deepcopy(ref);bad["cases"][0]["lead_sha256"]="0"*64
                with self.assertRaises(Exception):build(cs,bad)
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        if not result.wasSuccessful():raise SystemExit(1)
    if a.output:
        a.output.mkdir(parents=True,exist_ok=False)
        for name,obj in (("lead-summary.json",s),("lead-private.json",d)):
            (a.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(s,ensure_ascii=False))
if __name__=="__main__":main()
