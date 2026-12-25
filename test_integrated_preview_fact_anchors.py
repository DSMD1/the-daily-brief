"""V58.13.3: offline replay of one actual source; separate scoped reference and D Writer binding.
No network or provider request. Held case stays held; this is not semantic clearance.
"""
import argparse
import copy
import json
import os
import re
import unittest
from pathlib import Path

import test_integrated_preview_source_evidence as capture
import test_writer_fresh_direct_writing as fresh
import test_writer_cloudflare_context_pair as adapter
import test_writer_single_event_contract as contract

VERSION="58.13.3"
RUN="51737318467"
HEAD="91dc7651b69aff0f1c8a75d520213721a189867c"
SOURCE_RUN="51734039885"
EVENT="UK-FISHERIES-QUOTA-2027"
SID=EVENT+"-S1"
CASE="fisheries_quota"
BODY_PIN="e0e3f11a920a7f8ae8fa5c4e082a6fa13b10f34cb84e1e23de236497845894f3"
NEED,SHA,CANON,strict_json=capture.NEED,capture.SHA,capture.CANON,capture.strict_json
FILES={"source-capture-private.json":("7de2cfc47c55a46fe4a775ae6a4c5781070ac7694b8a66f047f09acef759a3b7",27316),
       "source-capture-summary.json":("4dcf8961c081a9ad5fbbe49f26f8f1918b3cd4e97f9eab518d4ca0ba90e04d95",1981)}
PINS={**capture.CODE_PINS,"test_integrated_preview_source_evidence.py":"6e8263e78240836198cc4d239b0adcb8fb12e57d",
      "test_writer_fresh_direct_writing.py":"16784e7f19b8a17b50088211c83ce5ffa11da10b",
      "test_writer_cloudflare_context_pair.py":"c872e1521c450fdcaf14b3b0ba52b9a5690473a9"}
# Reviewed factual paragraphs, including relevant ecological and regional context.
# P11 is an unrelated food/drink deal projection; quote, link footer and separate
# legal detail omitted. Never interpret the omitted paragraphs as negated claims.
SELECT=(1,2,3,7,12,13,14,19,23,24,25,26,28,32,33,34)
MAX_PACKET_CHARS=9000
# Assessment reference not passed to the model. Qualifications apply only to these
# scoped facts. A missing optional component is not itself an error.
ANCHORS=(
 {"id":"A1","priority":"core","metric":"agreement_scope","support":[1,2],
  "expected":{"parties":["UK","EU","Norway","other coastal states"],"period":2027,"status":"agreements reached","scope":"fishing opportunities"},
  "assessment_hint":"Describe the agreement, parties and quota year; do not imply unrestricted access or actual landings."},
 {"id":"A2","priority":"core","metric":"aggregate_quota_opportunity","support":[1,2],
  "expected":{"value":591000,"unit":"metric tonnes","comparator":"greater_than","period":2027,"measure":"fishing opportunities","scope":"stated agreements"},
  "assessment_hint":"Preserve the lower-bound qualifier, distinguish quota opportunity from fish actually caught, and do not treat it as the entire possible quota supply."},
 {"id":"A3","priority":"core","metric":"aggregate_estimated_landing_value","support":[2,33,34],
  "expected":{"value":1100000000,"unit":"GBP","qualifier":"estimated","period":2027,"basis":"full uptake; primarily 2025 landing prices; alternatives if unavailable; rounded and may change"},
  "assessment_hint":"Not revenue already received, government spending, guaranteed profits or a precise realised outcome. Preserve estimated status and meaning; exact pricing methodology is depth, not mandatory in summary."},
 {"id":"A4","priority":"conditional","metric":"regional_components","support":[13,19,26],
  "expected":{"components":[{"scope":"EU bilateral","tonnes":152000,"GBP":492000000,"value_qualifier":"around"},
                            {"scope":"EU-Norway trilateral","tonnes":236000,"GBP":298000000,"value_qualifier":"up_to"},
                            {"scope":"other coastal states pelagic opportunities","GBP":318000000,"value_qualifier":"estimated"}]},
  "assessment_hint":"If included, retain attribution, figures and distinct qualifications. Do not mix totals/subtotals or infer arithmetic completeness. No requirement to list every regional deal."},
 {"id":"A5","priority":"core","metric":"procedural_status","support":[1,32],
  "expected":{"agreement":"reached","formal_determination":"announced as due by year end, not confirmed published by this source"},
  "assessment_hint":"Distinguish agreement reached from prospective formal determination. No claim of publication or implementation absent evidence."},
 {"id":"A6","priority":"depth","metric":"scientific_context","support":[3,7,12,14],
  "expected":{"scope":"scientific evidence and management of pressured stocks; ICES advice; catch limits and recovery approaches"},
  "assessment_hint":"Explain the balancing of industry access and stock recovery; distinguish intentions from actual recovery outcomes."},
)
DATE_REFERENCE={"first_published_at":"2026-12-19T12:43:00+00:00","public_updated_at":"2026-12-21T10:53:43+00:00","search_timestamp":"2026-12-21T10:53:43+00:00",
                "assessment_hint":"Writer receives first publication date only; update/search timestamps are provenance checks, not a mandatory reader-facing detail or event date."}

def preflight(root):
    NEED(all(capture.discovery.git_blob(root/p)==s for p,s in PINS.items()),"Reviewed dependency drift")
    return dict(PINS)

def load_source(folder):
    NEED((folder/"run-id.txt").read_text()==RUN+"\n","Capture reservation identity")
    m=strict_json((folder/"manifest.json").read_text())
    NEED(m.get("version")=="58.13.2" and m.get("run_id")==RUN and m.get("head_sha")==HEAD and
         m.get("source_run")==SOURCE_RUN and m.get("publication_authorized") is False,"Capture manifest")
    NEED(m.get("files")=={k:{"sha256":v[0],"bytes":v[1]} for k,v in FILES.items()},"Manifest file census")
    files={}
    for f,(digest,size) in FILES.items():
        raw=(folder/f).read_bytes();NEED(len(raw)==size and SHA(raw)==digest,"Frozen capture file mismatch")
        files[f]=strict_json(raw.decode("utf-8"))
    return files["source-capture-summary.json"],files["source-capture-private.json"]

def prepare(s,p,pins):
    NEED(s==p.get("summary") and s["version"]=="58.13.2" and s["run_id"]==RUN and s["head_sha"]==HEAD and
         s["source_run_id"]==SOURCE_RUN and s["source_attempts_reserved"]==2 and s["review_ready_count"]==1 and
         s["model_requests"]==0 and s["writer_authorized"] is False and s["publication_authorized"] is False,"Previous run scope")
    a,b=s["cases"]
    NEED(a["candidate_id"]==capture.PLAN[0]["candidate_id"] and a["registry_id"]==33 and a["status"]=="captured_pending_review" and
         b["candidate_id"]==capture.PLAN[1]["candidate_id"] and b["registry_id"]==47 and b["status"]=="held_unavailable_or_invalid","Case disposition")
    NEED(len(p["captures"])==1,"One actual source")
    c=p["captures"][0]
    NEED(c["candidate_id"]==a["candidate_id"] and c["case"]==CASE and c["registry_id"]==33 and
         c["url"]=="https://www.gov.uk"+capture.PLAN[0]["path"] and
         c["linked_organisation_titles"]==["Department for Environment, Food & Rural Affairs"] and c["source_title"]==c["metadata_title"] and
         c["body_sha256"]==a["body_sha256"]==BODY_PIN==SHA(c["body_html"].encode()),"Reviewed source identity")
    NEED(c["first_published_at"]==DATE_REFERENCE["first_published_at"] and c["public_updated_at"]==DATE_REFERENCE["public_updated_at"] and
         c["metadata_timestamp"]==DATE_REFERENCE["search_timestamp"],"Publication/update provenance")
    NEED(c["writer_authorized"] is False and c["publication_authorized"] is False and c["critical_fact_reference_frozen"] is False,"Source authority")
    inv=capture.prior.ParagraphInventory();inv.feed(c["body_html"]);inv.close()
    NEED(inv.current is None and len(inv.rows)==len(c["paragraphs"])==a["paragraph_count"]==35,"Original paragraph census")
    NEED(c["paragraphs"]==[{"unit_id":f"{CASE}-P{i}","text":text,"quoted":q} for i,(text,q) in enumerate(inv.rows,1)],"Original paragraph replay")
    source={"source_id":SID,"publisher":c["linked_organisation_titles"][0],"title":c["source_title"],
            "published_at":c["first_published_at"],"url":c["url"]}
    units=[]
    for i in SELECT:
        row=c["paragraphs"][i-1]
        NEED(not row["quoted"] and len(row["text"])<=capture.official.MAX_PARAGRAPH,"Quote or size in selected evidence")
        units.append({"source_id":SID,"unit_id":f"{SID}-P{i}","text":row["text"]})
    chars=sum(len(u["text"]) for u in units);NEED(0<chars<=MAX_PACKET_CHARS,"Source packet bound")
    # Neutral event identifier, not a new factual summary. Existing D prompt unchanged.
    view=fresh.make_view({"event":EVENT,"title":"UK fisheries quota agreements for 2027","sources":[source],"units":units})
    original=contract.build(EVENT,"D_star",view);bound=adapter.from_original("baseline",original)
    binding=adapter.row_metadata(bound)
    ref=[{**{k:copy.deepcopy(v) for k,v in x.items() if k!="support"},
          "support_unit_ids":[f"{SID}-P{i}" for i in x["support"]]} for x in ANCHORS]
    NEED(len({r["id"] for r in ref})==len(ref)==6 and all(set(r["support_unit_ids"])<={u["unit_id"] for u in units} for r in ref),"Reference support")
    # Host-reviewed assessment only. No answer, held lead or assessment keys in model packet.
    request=contract.strict_json(bound.payload.decode())
    text=request["messages"][0]["content"]
    NEED(all(k not in view for k in ("reference","anchors","reader_reference","held_case")) and
         "assessment_hint" not in text and "support_unit_ids" not in text and "critical_fact_reference" not in text and
         capture.PLAN[1]["candidate_id"] not in text and "CMA provisionally" not in text,"Assessment/held leakage")
    held={"candidate_id":b["candidate_id"],"registry_id":47,"status":"held_source_unavailable_or_invalid","exact_cause_known":False,
          "writer_authorized":False,"draft_created":False,"publication_authorized":False}
    writer={"version":VERSION,"source_run":RUN,"event":EVENT,"source_candidate_id":a["candidate_id"],"view":view,"binding":binding,
            "source_scope":"single_official_announcement_manually_reviewed_no_independent_corroboration",
            "body_sha256":BODY_PIN,"selected_paragraphs":list(SELECT),"writer_authorized":False,"publication_authorized":False}
    reference={"version":VERSION,"source_run":RUN,"event":EVENT,"body_sha256":BODY_PIN,"binding_id":bound.binding_id,
               "assessment_scope":"bounded_manual_reference_not_exhaustive_semantic_proof",
               "critical_anchors":ref,"date_provenance":copy.deepcopy(DATE_REFERENCE),
               "reader_review":["Readable, coherent story and meaningful significance without generic filler.",
                                "Preserve ecological context and differentiate official claims from independent verification.",
                                "Separate supported core facts from optional detail; do not reward excessive fact enumeration.",
                                "Assess all other claims against actual input; this limited reference is not blanket clearance."],
               "held_case":held,"critical_fact_reference_frozen":True,"semantic_evaluation_complete":False,"publication_authorized":False}
    report={"version":VERSION,"source_run":RUN,"source_discovery_run":SOURCE_RUN,"source_case_id":a["candidate_id"],"event":EVENT,
            "selected_sources":1,"evidence_units":len(units),"evidence_chars":chars,"reference_anchors":len(ref),
            "core_anchors":sum(x["priority"]=="core" for x in ref),"source_body_sha256":BODY_PIN,
            "binding":binding,"writer_packet_sha256":SHA(CANON(writer)),"reference_sha256":SHA(CANON(reference)),
            "held_case":held,"other_candidates_unselected":45,"source_requests":0,"model_requests":0,"writer_authorized":False,
            "critical_fact_reference_frozen":True,"semantic_evaluation_complete":False,"publication_authorized":False,
            "edition_preview_created":False,"code_pins":pins}
    return report,writer,reference

def run(root,folder,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt private reservation")
    pins=preflight(root);s,p=load_source(folder)
    report,w,r=prepare(s,p,pins);report.update(run_id=rid,head_sha=head)
    out.mkdir(parents=True,exist_ok=False)
    for name,doc in (("writer-packet-private.json",w),("critical-reference-private.json",r),("fact-anchor-summary.json",report)):
        capture.discovery.editorial.engine.atomic_json(out/name,doc)
    print("Sources:",report["selected_sources"],"evidence units:",report["evidence_units"],"anchors:",report["reference_anchors"],"held:",1,"model requests:",0,flush=True)

class Tests(unittest.TestCase):
    # Use actual archived input, not fabricated matching marker strings.
    folder=None
    @classmethod
    def setUpClass(cls):cls.s,cls.p=load_source(cls.folder)
    def result(self):return prepare(self.s,self.p,{})
    def test_actual_binding_replay(self):
        s,w,r=self.result();b=adapter.from_original("baseline",contract.build(EVENT,"D_star",w["view"]))
        self.assertEqual(adapter.row_metadata(b),s["binding"]);self.assertEqual(r["binding_id"],b.binding_id)
        self.assertEqual(s["writer_packet_sha256"],SHA(CANON(w)));self.assertEqual(s["reference_sha256"],SHA(CANON(r)))
    def test_reference_separate(self):
        s,w,r=self.result();b=adapter.from_original("baseline",contract.build(EVENT,"D_star",w["view"]))
        self.assertNotIn("assessment_hint",b.payload.decode());self.assertNotIn("support_unit_ids",b.payload.decode())
        self.assertEqual(len(r["critical_anchors"]),6);self.assertNotIn("critical_anchors",w)
    def test_selected_exact(self):
        s,w,r=self.result()
        self.assertEqual([u["text"] for u in w["view"]["evidence"]],[self.p["captures"][0]["paragraphs"][i-1]["text"] for i in SELECT])
        self.assertNotIn("£5 billion",json.dumps(w));self.assertEqual(len(w["view"]["sources"]),1)
    def test_source_support_links(self):
        _,w,r=self.result();ids={u["unit_id"] for u in w["view"]["evidence"]}
        self.assertTrue(all(set(a["support_unit_ids"])<=ids for a in r["critical_anchors"]))
    def test_held_isolated(self):
        s,w,r=self.result();self.assertEqual(s["held_case"]["registry_id"],47);self.assertFalse(s["held_case"]["draft_created"])
        self.assertNotIn(capture.PLAN[1]["candidate_id"],json.dumps(w));self.assertEqual(s["other_candidates_unselected"],45)
    def test_tampered_body(self):
        p=copy.deepcopy(self.p);p["captures"][0]["body_html"]+="changed"
        with self.assertRaises(ValueError):prepare(self.s,p,{})
    def test_tampered_paragraph(self):
        p=copy.deepcopy(self.p);p["captures"][0]["paragraphs"][1]["text"]="changed"
        with self.assertRaises(ValueError):prepare(self.s,p,{})
    def test_tampered_date(self):
        p=copy.deepcopy(self.p);p["captures"][0]["first_published_at"]="2026-12-21T10:53:43+00:00"
        with self.assertRaises(ValueError):prepare(self.s,p,{})
    def test_held_fake_success(self):
        s=copy.deepcopy(self.s);p=copy.deepcopy(self.p);s["cases"][1]["status"]="captured_pending_review";p["summary"]=s
        with self.assertRaises(ValueError):prepare(s,p,{})
    def test_no_authority(self):
        s,w,r=self.result();self.assertFalse(s["writer_authorized"]);self.assertFalse(s["semantic_evaluation_complete"])
        self.assertEqual(s["model_requests"],0);self.assertEqual(s["source_requests"],0);self.assertTrue(s["critical_fact_reference_frozen"])
    def test_deterministic_replay(self):self.assertEqual(CANON(self.result()),CANON(self.result()))

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--input",type=Path,required=True);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:
        Tests.folder=a.input;unittest.main(argv=[__file__]);return
    if a.preflight:
        s,_,_=prepare(*load_source(a.input),preflight(a.root));print(json.dumps(s),flush=True);return
    NEED(a.output is not None and a.reservation is not None,"Output/reservation")
    run(a.root,a.input,a.output,a.reservation)
if __name__=="__main__":main()
