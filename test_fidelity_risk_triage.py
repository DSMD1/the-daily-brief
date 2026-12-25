"""V59.2 offline lexical risk routing; never factual judgment, repair or clearance."""
import argparse
import base64
import copy
import json
import os
import re
import unittest
from pathlib import Path
import test_fidelity_risk_recovery as recovery
import test_writer_editorial_boundary as boundary
NEED,SHA,CANON,strict_json=recovery.NEED,recovery.SHA,recovery.CANON,recovery.strict_json
VERSION="59.2"
FIELDS=("title","summary","full_story","importance","watch")
RULES={
 "status_subject":r"法案|法律|條例|法規|規定|規則|政策|批准|核准|審批|審查|同意書|試點|計劃|協議|決定|發行|上市|開工|生效|實施|營運",
 "definitive":r"已經|已獲|已批|已通過|已生效|已完成|已達成|正式|強制|必須|須|規定|確保|完成|開始營運",
 "prospective":r"預計|預期|計劃|擬|提議|若|如獲|尚未|仍待|有待|將|可能|屆時|待定",
 "quantity":r"[0-9０-９]+(?:[,.，．][0-9０-９]+)*(?:\s*[萬万億亿千百兆])?\s*(?:英鎊|美元|歐元|港元|元|噸|吨|兆瓦|公里|英里|%|％|個|項|宗|倍|人|家|座|輛|股|次)",
 "quantity_scope":r"約|逾|超過|至少|最多|最高|估算|估計|預計|潛在|累計|合計|總額|總值|總量|承諾|建議|實際|同期|較|達到|按|全額|不保證|而非",
 "attribution":r"表示|指出|稱|宣稱|宣布|宣佈|根據|引述|報告|認為",
 "time_bound":r"(?:[0-9０-９]+|[一二三四五六七八九十]+)\s*(?:個月|个月|星期|週|周|天|年內|年間|季度)|第[一二三四1234]季|Q[1-4]|年底前|年初|之前|以來|期間|截至|期限",
 "time_context":r"審查|批准|生效|實施|完成|開始|之前|之後|預計|預期|計劃|擬|將|逾|約|期間|累計|截至|比較",
 "inference":r"可能反映|反映|顯示|意味|取決於|加速|超出|有望|預示|預示着|象徵|可望|首次|首個|首例|史上|前所未有|從未|每年|常規|必然|必定|確保|促進|推動|有助於|降低|提高|減少|提升|導致|造成",
}
# Fixed before inspecting the challenge text in this turn. Lexical features, not truth.
RULE_HASH=SHA(CANON(RULES))
def hit(k,t):return bool(re.search(RULES[k],t))
def spans(d):
    NEED(set(FIELDS)<=set(d) and all(isinstance(d[k],str) for k in FIELDS[:-1]) and isinstance(d["watch"],list),"Content fields")
    result=[]
    for f in FIELDS:
        seq=enumerate(d[f]) if f=="watch" else [(None,d[f])]
        for ix,v in seq:
            NEED(isinstance(v,str),"Field text")
            for m in re.finditer(r"[^。！？；\n]+(?:[。！？；]|$)|[^。！？；\n]+(?=\n)",v):
                a,b=m.span();t=m.group()
                if not t.strip():continue
                result.append({"field":f,"index":ix,"start":a,"end":b,"text":t,"signals":[]})
    return result

def triage(d,scope,disposition):
    rows=spans(d)
    for r in rows:
        t=r["text"];sig=[]
        if hit("status_subject",t) and (hit("definitive",t) or hit("prospective",t)):sig.append("status_boundary")
        if hit("quantity",t) and hit("quantity_scope",t):sig.append("quantity_scope")
        if hit("quantity",t) and hit("attribution",t):sig.append("quantity_attribution")
        if hit("time_bound",t) and hit("time_context",t):sig.append("temporal_scope")
        if hit("inference",t):sig.append("inference_or_comparison")
        r["signals"]=sig
    subjects=("法案","條例","試點","協議","發行","上市","批准","決定","計劃")
    for word in subjects:
        strong=[r for r in rows if word in r["text"] and hit("definitive",r["text"])]
        future=[r for r in rows if word in r["text"] and hit("prospective",r["text"])]
        for a in strong:
            for b in future:
                if a["field"]!=b["field"]:
                    for r in (a,b):
                        if "cross_field_status_hint" not in r["signals"]:r["signals"].append("cross_field_status_hint")
    # All scoped units may be supplied later; no claim of relevant/entailed evidence.
    ids=[x["unit_id"] for x in scope["evidence"]]
    NEED(len(ids)==len(set(ids)) and ids,"Scope identity")
    return {"event":d["id"],"original_sha256":SHA(CANON(d)),"scope_sha256":SHA(CANON(scope)),"original_disposition":disposition,"all_spans":rows,"scope_ids":ids,"semantic_evaluation_complete":False,"repair_authorized":False,"publication_authorized":False,"rank_authorized":False,"catchup_authorized":False}

# Credit only exact location *and* related indicator, never another signal in same sentence.
def evaluation(result,reference):
    NEED(result["event"]==reference["event"] and result["original_sha256"]==reference["draft_sha256"],"Reference binding")
    rows=result["all_spans"];notes=[];controls=[]
    for kind in ("issues","controls"):
        for x in reference[kind]:
            if x["location"] is None:
                NEED(kind=="issues" and not x["related_signals"],"Out of scope")
                notes.append({"id":x["id"],"status":"outside_indicator_scope"});continue
            f,i,a,b=x["location"]
            matched=[r for r in rows if r["field"]==f and r["index"]==i and r["start"]<b and a<r["end"]]
            NEED(matched,"Reference span absent")
            flagged=[r for r in matched if r["signals"]]
            relevant=[r for r in flagged if set(r["signals"])&set(x["related_signals"])]
            out={"id":x["id"],"status":"related_indicator" if relevant else "unrelated_indicator_only" if flagged else "not_routed","materiality":x["materiality"]}
            (notes if kind=="issues" else controls).append(out)
    return {"issues":notes,"controls":controls}

REF="6ae33962d1dbaec7fd73509139143929f54f25c3c2991229646b92972bce5cf9"
RULE_PIN="e36cc1f7448fb54b7f6542649ab0e88027c9117dfe5ebee305a40c4d26f6cac6"
PRIOR_MANIFEST="cac16669887311196f5fdafe9fe45f096b2c6d4ab1e8e40033a9c089df912dcc"
ORIGIN="retrospective_known_cases_KU73_KU75_KU94_not_blind"
RECOVERY_BLOB="ea54f123e7c7e04e918683281736f7a9dd59fbf0"

def inputs(root):
    NEED(RULE_HASH==RULE_PIN,"Frozen lexical rules")
    NEED(recovery.fish.live.anchors.capture.discovery.git_blob(Path("test_fidelity_risk_recovery.py"))==RECOVERY_BLOB,"Previous runner drift")
    original_cases,_,held=recovery.inputs(root)
    # Prior run exact readback and replay, not approval.
    prior=root/"prior-recovery"
    raw=(prior/"manifest.json").read_bytes();NEED(SHA(raw)==PRIOR_MANIFEST,"V59.1 manifest")
    m=strict_json(raw.decode())
    NEED(m["run_id"]=="51753642024" and m["head_sha"]=="9e9c9ca9221fc24a9c2effb0c12f50870b45001e","Prior run")
    for n,v in m["files"].items():
        b=(prior/n).read_bytes();NEED(v=={"bytes":len(b),"sha256":SHA(b)},"Prior output digest")
    ps,pd=recovery.build(root)
    ps.update(run_id=m["run_id"],head_sha=m["head_sha"])
    NEED(recovery.load(prior/"recovery-private.json")==pd and recovery.load(prior/"recovery-summary.json")==ps,"Exact prior replay")
    cases=[(d,s,{"status":"original_structural_candidate","metadata_raw":d["relevance_days"],"body_prior_disposition":x["body_disposition"]}) for (d,s),x in zip(original_cases,pd["cases"])]
    bs,rs,p=boundary.replay(root/"fosse-source",root/"fosse-history",root/"fosse-latest")
    for i in (0,1):
        b=bs[i];r=rs[i];case=p["cases"][i];raw=base64.b64decode(r["raw_response_base64"],validate=True)
        NEED(SHA(raw)==r["raw_response_sha256"],"Challenge raw response")
        x=boundary.content_boundary(b,strict_json(raw.decode()),b.binding_id)
        expected="content_candidate" if i==0 else "diagnostic_only_metadata_hold"
        NEED(x["content_status"]==expected and x["content_candidate"] is not None,"Challenge content boundary")
        if i==1:NEED(x["requested_relevance_days"]==90 and x["metadata_status"]=="held_out_of_range","Original metadata hold")
        cases.append((x["content_candidate"],{"sources":case["view"]["sources"],"evidence":case["view"]["evidence"]},{"status":expected,"metadata_raw":x["requested_relevance_days"],"metadata_status":x["metadata_status"]}))
    # Run the lexical engine independently before reading the private assessment labels.
    outputs=[triage(*c) for c in cases]
    raw=(root/"triage-reference.json").read_bytes();NEED(SHA(raw)==REF,"Assessment pin")
    ref=strict_json(raw.decode());NEED(ref["version"]==VERSION and ref["origin"]==ORIGIN and ref["rules_sha256"]==RULE_PIN and ref["publication_authorized"] is False and len(ref["records"])==4,"Assessment identity")
    return outputs,ref,held

def build(root):
    results,ref,held=inputs(root)
    case_rows=[]
    for x,r in zip(results,ref["records"]):
        ev=evaluation(x,r);x["evaluation"]=ev
        all_spans=x["all_spans"];flagged=[s for s in all_spans if s["signals"]]
        case_rows.append({"event":x["event"],"original_sha256":x["original_sha256"],"scope_sha256":x["scope_sha256"],"original_disposition":x["original_disposition"],
          "span_count":len(all_spans),"routed_span_count":len(flagged),"character_count":sum(len(s["text"]) for s in all_spans),
          "routed_character_count":sum(len(s["text"]) for s in flagged),"evaluation":ev,
          "signal_counts":{k:sum(k in s["signals"] for s in flagged) for k in ("status_boundary","quantity_scope","quantity_attribution","temporal_scope","inference_or_comparison","cross_field_status_hint")}})
    def total(key):return sum(x[key] for x in case_rows)
    def census(kind):
        a=[z for x in case_rows for z in x["evaluation"][kind]]
        return {k:sum(z["status"]==k for z in a) for k in ("related_indicator","unrelated_indicator_only","not_routed","outside_indicator_scope")}
    priv={"version":VERSION,"rule_sha256":RULE_PIN,"cases":results,"previous_source_hold":held,"unselected_metadata_count":45,"publication_authorized":False,"scope":ORIGIN}
    s={"version":VERSION,"rule_sha256":RULE_PIN,"case_count":4,"challenge_count":2,"case_rows":case_rows,"span_count":total("span_count"),"routed_span_count":total("routed_span_count"),"character_count":total("character_count"),"routed_character_count":total("routed_character_count"),"issue_indicator_census":census("issues"),"supported_control_indicator_census":census("controls"),"held_metadata_diagnostic_count":1,"previous_source_hold_count":1,"source_requests":0,"model_requests":0,"semantic_evaluation_complete":False,"repair_authorized":False,"rank_authorized":False,"catchup_authorized":False,"publication_authorized":False,"private_sha256":SHA(CANON(priv))}
    return s,priv

class Tests(unittest.TestCase):
    root=None
    @classmethod
    def setUpClass(cls):cls.s,cls.p=build(cls.root)
    def test_four_actual_cases(self):self.assertEqual(self.s["case_count"],4)
    def test_frozen_rules(self):self.assertEqual(RULE_HASH,RULE_PIN)
    def test_span_exact(self):
        x={"title":"甲。乙","summary":"某機構表示，估計達約5萬英鎊。","full_story":"甲；乙\n\n丙。","importance":"若通過法案，將生效。","watch":["計劃於第一季發行"],"id":"X"}
        for s in spans(x):
            v=x[s["field"]] if s["index"] is None else x[s["field"]][s["index"]]
            self.assertEqual(v[s["start"]:s["end"]],s["text"])
        self.assertEqual([s["text"] for s in spans(x) if s["field"]=="full_story"],["甲；","乙","丙。"])
    def test_no_output_authority(self):
        for k in ("semantic_evaluation_complete","repair_authorized","rank_authorized","catchup_authorized","publication_authorized"):self.assertFalse(self.s[k])
    def test_rejected_metadata_preserved(self):
        self.assertEqual(self.p["cases"][3]["original_disposition"]["status"],"diagnostic_only_metadata_hold")
        self.assertEqual(self.p["cases"][3]["original_disposition"]["metadata_raw"],90)
    def test_no_calls(self):self.assertEqual((self.s["source_requests"],self.s["model_requests"]),(0,0))
    def test_count_census(self):
        self.assertEqual(sum(self.s["issue_indicator_census"].values()),17)
        self.assertEqual(sum(self.s["supported_control_indicator_census"].values()),16)
        self.assertLessEqual(self.s["routed_span_count"],self.s["span_count"])
    def test_no_repair_or_mutation(self):
        x={"id":"X","title":"新法案已通過","summary":"新法案若通過將生效","full_story":"說明","importance":"分析","watch":[]};d=copy.deepcopy(x)
        z=triage(x,{"evidence":[{"unit_id":"X-S1-P1"}]},{"status":"fixture"})
        self.assertEqual(x,d)
        self.assertTrue(any("cross_field_status_hint" in a["signals"] for a in z["all_spans"]))
    def test_unrelated_signal_not_credit(self):
        z={"event":"X","original_sha256":"a","all_spans":[{"field":"title","index":None,"start":0,"end":5,"signals":["quantity_scope"]}]}
        a={"event":"X","draft_sha256":"a","issues":[{"id":"I","location":["title",None,0,3],"related_signals":["status_boundary"],"materiality":"advisory"}],"controls":[]}
        self.assertEqual(evaluation(z,a)["issues"][0]["status"],"unrelated_indicator_only")
    def test_outside_scope(self):
        z={"event":"X","original_sha256":"a","all_spans":[]}
        a={"event":"X","draft_sha256":"a","issues":[{"id":"I","location":None,"related_signals":[],"materiality":"reader"}],"controls":[]}
        self.assertEqual(evaluation(z,a)["issues"][0]["status"],"outside_indicator_scope")
    def test_no_flags_is_not_clearance(self):
        x={"id":"X","title":"今日新聞","summary":"內容","full_story":"正文","importance":"","watch":[]}
        z=triage(x,{"evidence":[{"unit_id":"X-S1-P1"}]},{"status":"fixture"})
        self.assertFalse(any(r["signals"] for r in z["all_spans"]));self.assertFalse(z["semantic_evaluation_complete"])
    def test_private_scope_held(self):self.assertEqual(self.s["previous_source_hold_count"],1)
    def test_reference_mismatch(self):
        z={"event":"X","original_sha256":"a","all_spans":[]}
        with self.assertRaises(ValueError):evaluation(z,{"event":"X","draft_sha256":"b","issues":[],"controls":[]})
    def test_repeatability(self):self.assertEqual(build(self.root),(self.s,self.p))

def main():
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:Tests.root=a.input;unittest.main(argv=[__file__]);return
    s,d=build(a.input)
    if a.output is None:print(json.dumps(s));return
    rid=os.environ.get("GITHUB_RUN_ID","");head=os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch("[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==rid+"\n","First attempt reservation")
    a.output.mkdir(exist_ok=False);s.update(run_id=rid,head_sha=head)
    for n,item in (("triage-private.json",d),("triage-summary.json",s)):
        (a.output/n).write_text(json.dumps(item,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(s))
if __name__=="__main__":main()
