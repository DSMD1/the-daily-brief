"""V58.4.7 retrospective, no-model Fidelity patch-contract experiment."""
import argparse
import copy
import json
import unittest
from pathlib import Path
from collections import defaultdict
import test_writer_heldout_multisource as held
import test_writer_single_event_contract as contract

VERSION="58.4.7"
PINS={"paired-live-review.json":"a47cd34f70a4a593a28800867b1df46995640158fc7e76195f46d79ecf3f4d52",
      "reader-label-key.json":"4f5fa896e5254117397a205adf47b0fb68cf691f4c887ca9a17cfb0362463c70"}
ARMS=("A_proxy","D_star")
FIELDS={"title","summary","full_story","importance","watch"}
MAX_EDITS=12
MAX_SPAN=220
MAX_GROWTH=160
need,sha=held.need,held.sha

def digest(obj):return sha(contract.canonical(obj))

def load_cases(acquisition,plan,results):
    c=next(c for c in held.load_cases(acquisition,plan) if c["task"]["event"]=="M07")
    data={}
    for name,pin in PINS.items():
        raw=(Path(results)/name).read_bytes();need(sha(raw)==pin,"Actual result pin")
        data[name]=json.loads(raw)
    live,key=(data[n] for n in PINS)
    need(live["version"]=="58.4.6" and live["eligible"]==["M07"] and sum(live["attempts"].values())==3 and live["publication_authorized"] is False,"Run identity")
    need([r["stage"] for r in live["rows"]]==["A_research","D_star","A_proxy"],"Actual calls")
    need({x["label"]:x["arm"] for x in key["mapping"] if x["event"]=="M07"}=={"甲":"D_star","乙":"A_proxy"},"Label identity")
    r=live["rows"][0]
    need(sha(held.live.ab.payload(c["task"],"A"))==r["payload_sha256"],"Research payload")
    evaluated=held.live.ab.evaluate(r["response"],c["task"],"A")
    need(evaluated["outcome"]=="accepted" and evaluated["validated"]==r["validated"],"Research replay")
    p=held.live.projection(c,r["validated"]);need(not p["held"],"Projection held")
    out=[]
    for arm in ARMS:
        p["views"][arm]["editorial_cautions"]=list(held.prep.CAUTIONS)+c["cautions"]
        row=next(r for r in live["rows"] if r["stage"]==arm)
        b=contract.build("M07",arm,p["views"][arm])
        need(b.binding_id==row["binding_id"] and b.payload_sha256==row["payload_sha256"],"Writer binding")
        actual=contract.evaluate(b,row["response"],b.binding_id)
        need(actual["outcome"]=="structurally_accepted" and actual["draft"]==row["draft"],"Writer replay")
        out.append({"event":"M07","arm":arm,"draft":row["draft"],"evidence":c["task"]["units"],
                    "writer_unit_ids":[u["unit_id"] for u in p["views"][arm]["evidence"]]})
    need(p==live["states"]["M07"]["projection"],"Projection drift")
    return out

def binding(case):
    return digest({"version":VERSION,"event":case["event"],"arm":case["arm"],"draft":case["draft"],
                   "evidence":case["evidence"],"writer_unit_ids":case["writer_unit_ids"]})

def apply(case,review,observed_binding):
    """Structural-only guard; exact quote does not imply semantic support.
    The entire transaction is held on any invalid edit. No automatic release."""
    draft=case["draft"]
    base={"draft":copy.deepcopy(draft),"review_status":"held","applied":[],"notes":[],
          "semantic_evaluation_complete":False,"publication_authorized":False}
    try:
        need(binding(case)==observed_binding,"Binding mismatch")
        need(set(review)=={"event_identity","edits","notes"},"Review fields")
        need(review["event_identity"] in ("aligned","drift","uncertain"),"Identity")
        need(isinstance(review["notes"],list) and all(isinstance(n,str) and 0<len(n.strip())<=600 for n in review["notes"]),"Notes")
        base["notes"]=list(review["notes"])
        if review["event_identity"]!="aligned":
            return {**base,"reason":"identity_hold"}
        edits=review["edits"]
        need(isinstance(edits,list) and len(edits)<=MAX_EDITS,"Edit ceiling")
        units={u["unit_id"]:u["text"] for u in case["evidence"]}
        own=set(case["writer_unit_ids"])
        need(len(units)==len(case["evidence"]) and own<=set(units),"Scope identity")
        spans=defaultdict(list); provenance=[]
        for e in edits:
            need(isinstance(e,dict) and set(e)=={"kind","field","index","old","new","reason","references"},"Edit fields")
            f,i=e["field"],e["index"]
            need(f in FIELDS and (type(i) is int and 0<=i<len(draft[f]) if f=="watch" else i is None),"Field/index")
            old,new=e["old"],e["new"]
            need(all(isinstance(x,str) and x.strip() for x in (old,new,e["reason"])) and len(e["reason"])<=600,"Text")
            need(old!=new and len(old)<=MAX_SPAN and len(new)<=MAX_SPAN and len(new)-len(old)<=120,"Span size")
            need(e["kind"] in ("repair","omission"),"Kind")
            if e["kind"]=="omission":need(f=="full_story" and new.startswith(old) and len(new)>len(old),"Omission must preserve anchor")
            orig=draft[f][i] if f=="watch" else draft[f]
            need(orig.count(old)==1,"Ambiguous or stale span")
            pos=orig.index(old);end=pos+len(old)
            need(all(end<=a or pos>=b for a,b,_,_ in spans[(f,i)]),"Overlapping original spans")
            refs=e["references"];need(isinstance(refs,list) and 1<=len(refs)<=6,"References")
            checked=set()
            for ref in refs:
                need(isinstance(ref,dict) and set(ref)=={"unit_id","quote"},"Reference fields")
                uid,q=ref["unit_id"],ref["quote"]
                need(uid in units and isinstance(q,str) and 8<=len(q)<=300 and q.strip()==q and q in units[uid],"Unbound quote")
                need((uid,q) not in checked,"Duplicate quote");checked.add((uid,q))
            spans[(f,i)].append((pos,end,old,new))
            provenance.append({"field":f,"index":i,"kind":e["kind"],"start":pos,"end":end,
                               "old":old,"new":new,"references":refs,
                               "uses_original_scope_outside_writer_view":any(uid not in own for uid,_ in checked)})
        updated=copy.deepcopy(draft)
        for (f,i),changes in spans.items():
            orig=draft[f][i] if f=="watch" else draft[f]
            changed=sum(max(len(old),len(new)) for _,_,old,new in changes)
            growth=sum(max(0,len(new)-len(old)) for _,_,old,new in changes)
            if f=="full_story":
                need(changed<=int(len(orig)*.35) and growth<=MAX_GROWTH,"Cumulative body edit budget")
            elif f in ("summary","importance"):
                need(changed<=max(40,int(len(orig)*.65)),"Cumulative field edit budget")
            for start,end,old,new in sorted(changes,reverse=True):
                orig=orig[:start]+new+orig[end:]
            need(bool(orig.strip()),"Empty field")
            if f=="watch":updated[f][i]=orig
            else:updated[f]=orig
        # Preserve full schema and identity; no new fields, no relevance changes.
        held.live.writer.validate({"stories":[updated]},case["event"])
        return {**base,"draft":updated,"review_status":"proposed_local_edits" if edits else "no_edits_proposed",
                "applied":provenance}
    except (ValueError,TypeError,KeyError,AttributeError,IndexError) as err:
        return {**base,"reason":"invalid_transaction","error_type":type(err).__name__}

def replay(cases,reference):
    need(reference["version"]==VERSION and reference["publication_authorized"] is False,"Reference identity")
    need([x["arm"] for x in reference["cases"]]==list(ARMS),"Reference census")
    rows=[]
    for c,r in zip(cases,reference["cases"]):
        need(r["binding"]==binding(c) and r["arm"]==c["arm"],"Reference binding")
        actual=apply(c,r["review"],r["binding"])
        need(actual["review_status"]=="proposed_local_edits" and len(actual["applied"])==len(r["review"]["edits"]),"Reference transaction held")
        need(digest(actual["draft"])==r["expected_draft_sha256"],"Frozen expected output differs")
        # Independent reconstruction from original offsets verifies all untouched spans.
        for f in FIELDS:
            originals=c["draft"][f] if f=="watch" else [c["draft"][f]]
            outputs=actual["draft"][f] if f=="watch" else [actual["draft"][f]]
            need(len(originals)==len(outputs),"Field cardinality")
            for i,(old,new) in enumerate(zip(originals,outputs)):
                edits=sorted((x for x in actual["applied"] if x["field"]==f and x["index"]==(i if f=="watch" else None)),key=lambda x:x["start"])
                cursor=0;pieces=[]
                for e in edits:pieces.extend([old[cursor:e["start"]],e["new"]]);cursor=e["end"]
                pieces.append(old[cursor:])
                need("".join(pieces)==new,"Untouched text changed")
        rows.append({"arm":c["arm"],"result":actual,"original_draft_sha256":digest(c["draft"]),"reference_notes":r["review"]["notes"]})
    return rows

class Tests(unittest.TestCase):
    def fixture(self):
        return {"event":"X","arm":"D_star","draft":{"id":"X","title":"Harbor planned","summary":"The harbor opens in June.","full_story":"The harbor opens in June. The city expects more visitors. "+"Unchanged background. "*18,"importance":"The decision is useful.","watch":["Results in June"],"relevance_days":7},
                "evidence":[{"unit_id":"X-S1-P1","source_id":"X-S1","text":"The harbor will be considered in June."},{"unit_id":"X-S2-P1","source_id":"X-S2","text":"The city has not approved the harbor."}],"writer_unit_ids":["X-S1-P1"]}
    def edit(self,**kw):
        return {"kind":"repair","field":"summary","index":None,"old":"opens in June","new":"will be considered in June","reason":"proposal not completion","references":[{"unit_id":"X-S1-P1","quote":"will be considered in June"}]}|kw
    def assess(self,edits,case=None,identity="aligned",binding_id=None):
        c=case or self.fixture()
        return apply(c,{"event_identity":identity,"edits":edits,"notes":[]},binding_id or binding(c))
    def held(self,edits,**kwargs):
        c=kwargs.get("case") or self.fixture();a=self.assess(edits,**kwargs);self.assertEqual(a["review_status"],"held");self.assertEqual(a["draft"],c["draft"])
    def test_repair(self):
        c=self.fixture();r=self.assess([self.edit()],case=c);self.assertEqual(r["draft"]["summary"],"The harbor will be considered in June.");self.assertEqual(r["draft"]["full_story"],c["draft"]["full_story"]);self.assertFalse(r["publication_authorized"])
    def test_wrong_binding(self):self.held([self.edit()],binding_id="wrong")
    def test_wrong_quote(self):self.held([self.edit(references=[{"unit_id":"X-S1-P1","quote":"The city has not approved the harbor."}])])
    def test_foreign_unit(self):self.held([self.edit(references=[{"unit_id":"Y-S1-P1","quote":"will be considered in June"}])])
    def test_no_sources(self):self.held([self.edit(references=[])])
    def test_stale_span(self):self.held([self.edit(old="unknown")])
    def test_ambiguous(self):
        c=self.fixture();c["draft"]["summary"]+=" It opens in June.";self.held([self.edit()],case=c)
    def test_chain(self):self.held([self.edit(),self.edit(old="will be considered in June",new="opens tomorrow")])
    def test_overlap(self):self.held([self.edit(),self.edit(old="harbor opens",new="harbor planned")])
    def test_atomic(self):self.held([self.edit(),self.edit(field="title",old="wrong")])
    def test_identity_hold(self):self.held([self.edit()],identity="drift")
    def test_no_edits_not_authorized(self):
        r=self.assess([]);self.assertEqual(r["review_status"],"no_edits_proposed");self.assertFalse(r["semantic_evaluation_complete"])
    def test_watch_index(self):
        r=self.assess([self.edit(field="watch",index=0,old="Results in June",new="Consideration in June")]);self.assertEqual(r["draft"]["watch"],["Consideration in June"])
    def test_watch_invalid(self):self.held([self.edit(field="watch",index=2)])
    def test_omission(self):
        e=self.edit(kind="omission",field="full_story",old="The harbor opens in June.",new="The harbor opens in June. The city has not approved the harbor.",references=[{"unit_id":"X-S2-P1","quote":"The city has not approved the harbor."}])
        r=self.assess([e]);self.assertTrue(r["applied"][0]["uses_original_scope_outside_writer_view"]);self.assertTrue(r["draft"]["full_story"].startswith(e["new"]))
        # Real semantic checking would also have to repair the inconsistent anchor.
        self.assertFalse(r["semantic_evaluation_complete"])
    def test_omission_cannot_rewrite(self):self.held([self.edit(kind="omission",field="full_story")])
    def test_body_budget(self):
        c=self.fixture();c["draft"]["full_story"]="Unique paragraph one. Unique paragraph two. Unique paragraph three. "
        es=[self.edit(field="full_story",old=x,new=x+" New detail.") for x in ("Unique paragraph one.","Unique paragraph two.","Unique paragraph three.")]
        self.held(es,case=c)
    def test_short_body_wholesale_held(self):
        c=self.fixture();c["draft"]["full_story"]="The harbor opens in June."
        self.held([self.edit(field="full_story",old=c["draft"]["full_story"],new="A different whole article.")],case=c)
    def test_semantic_nonproof(self):
        r=self.assess([self.edit(new="opened yesterday")]);self.assertEqual(r["review_status"],"proposed_local_edits");self.assertFalse(r["semantic_evaluation_complete"])
    def test_relevance_not_editable(self):self.held([self.edit(field="relevance_days")])

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--acquisition");p.add_argument("--plan");p.add_argument("--results");p.add_argument("--reference");p.add_argument("--output");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:
            raw=Path(args.reference).read_bytes();need(sha(raw)==REFERENCE_PIN,"Private reference pin")
            cases=load_cases(args.acquisition,args.plan,args.results);rows=replay(cases,json.loads(raw))
            out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
            held.engine.atomic_json(out/"fidelity-review.json",{"version":VERSION,"reference_type":"retrospective_human_authored","rows":rows,"publication_authorized":False})
            summary={"version":VERSION,"cases":len(rows),"local_edits":{r["arm"]:len(r["result"]["applied"]) for r in rows},"omission_additions":sum(e["kind"]=="omission" for r in rows for e in r["result"]["applied"]),"outside_writer_view_edits":{r["arm"]:sum(e["uses_original_scope_outside_writer_view"] for e in r["result"]["applied"]) for r in rows},"untouched_spans_verified":True,"gemini_api_requests":0,"semantic_evaluation_complete":False,"publication_authorized":False}
            held.engine.atomic_json(out/"fidelity-summary.json",summary);print(json.dumps(summary))
        except Exception as err:print("Fidelity preparation failed:",type(err).__name__,flush=True);raise SystemExit(1)

REFERENCE_PIN="2ef933e2a6481396477c0842565f06bc77ea9f91a97e75716a56ec79ba741fde"
if __name__=="__main__":main()
