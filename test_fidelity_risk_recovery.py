"""V59.1 bounded actual-case analyst adjudication, no semantic automation or publishing."""
import argparse
import base64
import copy
import json
import os
from pathlib import Path
import re
import unittest
import test_writer_accuracy_signal as old
import test_integrated_preview_editorial_disposition as fish
NEED,SHA,CANON,strict_json=old.NEED,old.SHA,old.CANON,old.strict_json
REF="d7b8af4ffafe239aba14dccea482c3c289e49b41a2f8b0c239b1eb9beb73e002"
ACCURACY_MANIFEST="65e1040d44f2d0daabaaf843eb451afd3e05a06ec3b3ed1a8a74966de2044e62"
ORIGIN="retrospective_development_partner_KU80_KU91_KU93_not_independent"
VERSION="59.1"
PINS={"test_writer_accuracy_signal.py":"f686243f95e6dc2241261badeb381a1aba7dd9a3","test_writer_real_event_batch_resume.py":"1ebfb4a76603249f209a57626f007175cec98943","test_writer_real_event_batch_live.py":"0213fb98caf03e363d27f74b786654d35dd5e121","test_integrated_preview_editorial_disposition.py":"604bf87a0ad92930dc0e8fdcf42809fd7361095b"}
FIELDS={"title","summary","full_story","importance","watch"}

def load(path): return strict_json(path.read_text(encoding="utf-8"))
def locate(draft, row):
    field,idx,q=row["field"],row["index"],row["quote"]
    NEED(field in FIELDS and isinstance(q,str) and q.strip(),"Location")
    v=draft[field]
    if field=="watch":
        NEED(type(idx) is int and 0<=idx<len(v),"Watch index");v=v[idx]
    else: NEED(idx is None,"Non-watch index")
    NEED(v.count(q)==1,"Missing or ambiguous original span")
    return field,idx,v.index(q),v.index(q)+len(q)

def disposition(draft,scope,rec):
    NEED(set(rec)=={"event","draft_sha256","scope_sha256","issues","controls","brief_support","body_disposition"},"Case schema")
    NEED(rec["event"]==draft["id"] and rec["draft_sha256"]==SHA(CANON(draft)) and rec["scope_sha256"]==SHA(CANON(scope)),"Exact scope and draft")
    ids={u["unit_id"] for u in scope["evidence"]}
    NEED(len(ids)==len(scope["evidence"]) and len(ids)>0,"Evidence identity")
    NEED(rec["brief_support"] and set(rec["brief_support"])<=ids,"Brief support")
    NEED(rec["body_disposition"] in ("local_repair_candidate_only","held_unresolved"),"Body authority")
    items=rec["issues"]+rec["controls"]
    NEED(len({x["id"] for x in items})==len(items) and rec["issues"] and rec["controls"],"Distinct issues/controls")
    edits=[];controls=[];holds=[]
    for item in items:
        NEED(set(item)=={"id","field","index","quote","evidence_ids","action","reason","replacement"} and item["reason"].strip() and item["evidence_ids"] and set(item["evidence_ids"])<=ids,"Review scope")
        loc=locate(draft,item)
        if item in rec["controls"]:
            NEED(item["action"]=="preserve" and item["replacement"] is None,"Control authority")
            controls.append((loc,item))
        elif item["action"]=="repair_candidate":
            NEED(loc[0]=="full_story" and rec["body_disposition"]=="local_repair_candidate_only" and isinstance(item["replacement"],str) and item["replacement"].strip() and item["replacement"]!=item["quote"],"Local repair only")
            edits.append((loc,item))
        else:
            NEED(item["action"]=="hold" and item["replacement"] is None,"Unresolved remains held")
            holds.append((loc,item))
    NEED((bool(edits))==(rec["body_disposition"]=="local_repair_candidate_only"),"Repair scope")
    NEED(not any(x[0][0] in {"title","summary"} for x in holds),"Unresolved brief")
    NEED(not (edits and any(x[0][0]=="full_story" for x in holds)),"Unresolved body cannot be advanced")
    sorted_edits=sorted(edits,key=lambda x:x[0][2])
    NEED(all(a[0][3]<=b[0][2] for a,b in zip(sorted_edits,sorted_edits[1:])),"Overlapping repairs")
    for (f,i,s,e),_ in sorted_edits:
        NEED(all((f,i)!=(cf,ci) or e<=cs or s>=ce for (cf,ci,cs,ce),_ in controls),"Repair overlaps supported control")
    original=copy.deepcopy(draft);candidate=copy.deepcopy(draft)
    # Reassemble from exact original segments; no rewriting of other fields.
    parts=[];cursor=0
    for (_,_,s,e),item in sorted_edits:
        parts.extend([draft["full_story"][cursor:s],item["replacement"]]);cursor=e
    parts.append(draft["full_story"][cursor:]);candidate["full_story"]="".join(parts)
    for _,item in controls: locate(candidate,item)
    NEED(all(candidate[k]==draft[k] for k in draft if k!="full_story") and draft==original,"Original/untouched fields")
    # Explicit human assessment can admit a limited title/summary research candidate, never publish.
    brief={"event":draft["id"],"title":draft["title"],"summary":draft["summary"],"sources":copy.deepcopy(scope["sources"]),"status":"manual_limited_shadow_candidate","publication_authorized":False}
    return {"event":draft["id"],"original":original,"candidate":candidate,"original_sha256":SHA(CANON(original)),"candidate_sha256":SHA(CANON(candidate)),"brief":brief,"body_disposition":rec["body_disposition"],"importance_disposition":"held","watch_disposition":"held","applied_ids":[x[1]["id"] for x in sorted_edits],"held_ids":[x[1]["id"] for x in holds],"preserved_control_ids":[x[1]["id"] for x in controls],"review":copy.deepcopy(rec),"semantic_evaluation_complete":False,"publication_authorized":False,"rank_authorized":False,"catchup_authorized":False}

def inputs(root):
    NEED(all(fish.live.anchors.capture.discovery.git_blob(Path(p))==v for p,v in PINS.items()),"Prior runner drift")
    f=old.prepare(root/"fosse-source",root/"fosse-history",root/"fosse-latest")
    NEED((f.payload_sha256,f.binding_id)==(old.PAYLOAD_PIN,old.BINDING_PIN),"Fosse exact response replay")
    packet=old.verify_binding(f)
    fd=next(x["draft"] for x in load(root/"fosse-latest"/"reader-drafts.json")["drafts"] if x["event"]==f.event)
    NEED(SHA(CANON(fd))==f.draft_sha256,"Fosse draft")
    mraw=(root/"accuracy"/"manifest.json").read_bytes();NEED(SHA(mraw)==ACCURACY_MANIFEST,"Prior Accuracy manifest")
    m=strict_json(mraw.decode())
    for n,v in m["files"].items():
        raw=(root/"accuracy"/n).read_bytes();NEED(v=={"bytes":len(raw),"sha256":SHA(raw)},"Prior Accuracy file")
    ar=load(root/"accuracy"/"accuracy-review-private.json")["rows"][-1]
    response=base64.b64decode(ar["raw_response_base64"],validate=True)
    NEED(SHA(response)==ar["raw_response_sha256"] and ar["binding_id"]==f.binding_id,"Accuracy identity")
    replay=old.assess(f,strict_json(response.decode()),f.binding_id)
    NEED(ar["outcome"]=="structurally_accepted" and ar["findings"]==replay["findings"]==[],"Prior empty signal")
    qd,w,qr,held=fish.replay(Path("."),root/"fish-source",root/"fish-prepared",root/"fish-actual")
    rraw=(root/"adjudication.json").read_bytes();NEED(SHA(rraw)==REF,"Pinned manual record")
    ref=strict_json(rraw.decode())
    NEED(ref["version"]==VERSION and ref["origin"]==ORIGIN and ref["publication_authorized"] is False and len(ref["cases"])==2,"Review authority")
    cases=[(fd,{"sources":packet["sources"],"evidence":packet["evidence"]}),(qd,{"sources":w["view"]["sources"],"evidence":w["view"]["evidence"]})]
    return cases,ref,held

def build(root):
    cases,ref,held=inputs(root)
    results=[disposition(*case,r) for case,r in zip(cases,ref["cases"])]
    private={"version":VERSION,"cases":results,"previous_source_hold":held,"unselected_metadata_count":45,"publication_authorized":False,"assessment_scope":ORIGIN}
    summary={"version":VERSION,"case_count":len(results),"limited_shadow_candidates":len(results),"local_body_repair_candidates":sum(x["body_disposition"]=="local_repair_candidate_only" for x in results),"full_body_held":sum(x["body_disposition"]=="held_unresolved" for x in results),"case_rows":[{k:x[k] for k in ("event","original_sha256","candidate_sha256","body_disposition","applied_ids","held_ids","preserved_control_ids")} for x in results],"prior_accuracy_signal_count":0,"previous_source_hold_count":1,"rank_authorized":False,"catchup_authorized":False,"publication_authorized":False,"semantic_evaluation_complete":False,"source_requests":0,"model_requests":0,"private_sha256":SHA(CANON(private))}
    return summary,private

class Tests(unittest.TestCase):
    root=None
    @classmethod
    def setUpClass(cls):
        cls.cases,cls.ref,cls.held=inputs(cls.root)
    def check(self):return build(self.root)
    def test_two_actual_cases(self):
        s,p=self.check();self.assertEqual(s["case_count"],2)
    def test_repair_and_no_full_clearance(self):
        s,p=self.check();self.assertEqual(s["local_body_repair_candidates"],1);self.assertEqual(len(p["cases"][0]["applied_ids"]),2);self.assertFalse(s["publication_authorized"])
    def test_fish_unchanged(self):
        s,p=self.check();self.assertEqual(p["cases"][1]["original"],p["cases"][1]["candidate"]);self.assertEqual(s["full_body_held"],1)
    def test_controls(self):
        s,p=self.check();self.assertEqual(sum(len(x["preserved_control_ids"]) for x in p["cases"]),10)
    def test_no_automatic_clearance(self):
        s,p=self.check();self.assertFalse(s["semantic_evaluation_complete"]);self.assertFalse(s["rank_authorized"]);self.assertFalse(s["catchup_authorized"])
    def test_no_calls(self):
        s,p=self.check();self.assertEqual((s["source_requests"],s["model_requests"]),(0,0))
    def bad(self,change):
        d,scope=copy.deepcopy(self.cases[0]);r=copy.deepcopy(self.ref["cases"][0]);change(d,scope,r)
        with self.assertRaises(ValueError):disposition(d,scope,r)
    def test_stale_draft(self):self.bad(lambda d,s,r:d.update(title="changed"))
    def test_foreign_evidence(self):self.bad(lambda d,s,r:r["issues"][0].update(evidence_ids=["other"]))
    def test_overlap(self):self.bad(lambda d,s,r:r["issues"][1].update(quote=r["issues"][0]["quote"]))
    def test_missing_span(self):self.bad(lambda d,s,r:r["issues"][0].update(quote="not in story"))
    def test_rewrite_summary(self):self.bad(lambda d,s,r:r["issues"][0].update(field="summary",quote=d["summary"]))
    def test_unresolved_cannot_promote(self):self.bad(lambda d,s,r:r["issues"][0].update(action="hold",replacement=None))
    def test_control_deletion(self):self.bad(lambda d,s,r:r["controls"][0].update(action="repair_candidate"))
    def test_model_record_not_used(self):
        s,p=self.check();self.assertEqual(p["assessment_scope"],ORIGIN);self.assertEqual(s["prior_accuracy_signal_count"],0)

def main():
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:Tests.root=a.input;unittest.main(argv=[__file__]);return
    s,d=build(a.input)
    if a.output is None:print(json.dumps(s));return
    rid=os.environ.get("GITHUB_RUN_ID","");head=os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch("[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==rid+"\n","First attempt reservation")
    a.output.mkdir(exist_ok=False);s.update(run_id=rid,head_sha=head)
    for n,item in (("recovery-private.json",d),("recovery-summary.json",s)):
        (a.output/n).write_text(json.dumps(item,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(s))
if __name__=="__main__":main()
