"""V59.7.4b: offline rehearsal of the prospective matched Writer pair.
No CLI, source fetch, network transport, real provider calls or publication.
A later live harness must bind a prospectively reviewed original-reading source.
"""
import base64
import copy
import json
import unittest
from urllib.error import HTTPError, URLError

import test_autonomous_editorial_contract as candidate
import test_writer_real_event_batch_live as budget_model

adapter=candidate.adapter
compat=candidate.compat
need,sha,canonical=candidate.need,candidate.sha,candidate.canonical
VERSION="59.7.4b"
ORDER=("baseline","candidate")
# 12k max completion tokens and 12k payload bytes: rate-derived planning
# ceiling ~4082 including 100 buffer, not an exact tokenizer/billing bound.
RESERVE=4100
MIN_BUDGET=2*RESERVE
# H2 adaptive start gate: retain full per-call reserve; reassess after A.
ADAPTIVE_MIN_BUDGET=6000
MAX_BUDGET=10000

def validate_budget(value,min_budget=MIN_BUDGET):
    need(min_budget in (MIN_BUDGET,ADAPTIVE_MIN_BUDGET),"Unknown admission policy")
    need(isinstance(value,str) and value.isascii() and value.isdecimal() and len(value) in (4,5),"Enter actual remaining free neurons")
    n=int(value)
    need(min_budget<=n<=MAX_BUDGET,f"Need {min_budget}–10000 confirmed free neurons")
    return n

def prepare(view,metadata_ids,expected_view_sha):
    # Expected digest must come from prior independent source review, not live discovery.
    # This function checks identity, not source eligibility or semantic review.
    need(sha(canonical(view))==expected_view_sha,"Frozen source view drift")
    need(len(view["sources"])==1,"Single original-reading event")
    pair=candidate.build(view,"original_narrative",metadata_ids)
    a,b=(candidate.contract.strict_json(x.payload.decode()) for x in pair)
    need({k:v for k,v in a.items() if k!="messages"}=={k:v for k,v in b.items() if k!="messages"},"Config drift")
    av,bv=(candidate.contract.strict_json(x["messages"][0]["content"].split("\n資料：\n",1)[1]) for x in (a,b))
    need(av["sources"]==bv["sources"] and av["original_event"]==bv["original_event"],"Source identity drift")
    need([(u["unit_id"],u["source_id"],u["text"]) for u in av["evidence"]]==
         [(u["unit_id"],u["source_id"],u["text"]) for u in view["evidence"]],"Baseline material drift")
    combined=bv["source_material"]+bv["source_metadata"]
    need({u["unit_id"]:(u["source_id"],u["text"]) for u in combined}==
         {u["unit_id"]:(u["source_id"],u["text"]) for u in av["evidence"]},"Candidate material drift")
    need(bv["editorial_guidance"]["cautions"]==av["editorial_cautions"],"Caution drift")
    need(bv["editorial_guidance"]["unit_guidance"]==
         [{k:u[k] for k in ("unit_id","candidate_roles","qualifications")} for u in av["evidence"]
          if u["candidate_roles"] or u["qualifications"]],"Qualification drift")
    return pair

def execute(view,metadata_ids,expected_view_sha,expected_payload_sha,confirmed,budget,request,save,*,min_budget=MIN_BUDGET):
    # Both arms are built and verified BEFORE the first attempt is reserved.
    need(min_budget in (MIN_BUDGET,ADAPTIVE_MIN_BUDGET),"Unknown admission policy")
    need(confirmed is True and type(budget) is int and min_budget<=budget<=MAX_BUDGET,"Actual free allowance confirmation required")
    pair=prepare(view,metadata_ids,expected_view_sha)
    need(tuple(b.payload_sha256 for b in pair)==tuple(expected_payload_sha),"Frozen payload pair drift")
    state={"version":VERSION,"event":view["id"],"source_view_sha256":expected_view_sha,
           "order":list(ORDER),"model":adapter.MODEL,"status":"not_started","attempts_reserved":0,"rows":[],
           "initial_confirmed_planning_budget":budget,"minimum_admission_neurons":min_budget,"reserve_neurons":RESERVE,"remaining_planning_estimate":budget,"billing_verified":False,"semantic_evaluation_complete":False,
           "publication_authorized":False,"rank_authorized":False,"production_changed":False}
    def persist():save(copy.deepcopy(state))
    persist()
    for arm,b in zip(ORDER,pair):
        if state["remaining_planning_estimate"] is None or state["remaining_planning_estimate"]<RESERVE:
            state["status"]="budget_hold";persist();break
        row={"arm":arm,"event":view["id"],"payload_sha256":b.payload_sha256,"binding_id":b.binding_id,
             "payload_bytes":len(b.payload),"outcome":"attempt_reserved","reserve_neurons":RESERVE}
        state["rows"].append(row);state["attempts_reserved"]+=1;state["status"]="attempt_reserved";persist()
        usage={}
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row["outcome"]="response_bound"
            else:
                row.update(raw_response_base64=base64.b64encode(raw).decode("ascii"),raw_response_sha256=sha(raw))
                response=candidate.contract.strict_json(raw.decode("utf-8"))
                usage=compat.response_usage(response)
                assess=compat.assess if arm=="baseline" else candidate.evaluate
                row.update(assess(b,response,b.binding_id))
        except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        debit=budget_model.debit_for(usage)
        row.update(usage=usage,planning_debit=debit)
        state["remaining_planning_estimate"]=None if debit is None else max(0,state["remaining_planning_estimate"]-debit)
        valid=row["outcome"] in ("structurally_accepted","writer_abstained")
        row["status"]=(row["outcome"] if not valid else "usage_unverified" if debit is None else
                       "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review")
        state["status"]=row["status"];persist()
        if row["status"]!="held_for_semantic_review":break
    if len(state["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in state["rows"]):
        state["status"]="pair_held_for_semantic_review";persist()
    return state

def public_summary(state):
    return {**{k:v for k,v in state.items() if k!="rows"},"rows":[compat.public_row(r) for r in state["rows"]]}

def review_surfaces(state):
    """Private assessment surface, same five reader fields; preserve baseline raw separately.
    Not truly blinded from optional-field patterns; never auto-score length or empty sections.
    """
    need(state["status"]=="pair_held_for_semantic_review","Incomplete pair")
    return [{"label":label,"outcome":row["outcome"],
             "reader_fields":{k:row["decoded"][k] for k in sorted(candidate.FIELDS)}}
            for label,row in zip(("A","B"),state["rows"])]

class Tests(unittest.TestCase):
    def fixture(self):
        view=candidate.Tests().fixture()
        ids=["SYN-S1-P2"];digest=sha(canonical(view))
        pair=prepare(view,ids,digest)
        return view,ids,digest,tuple(b.payload_sha256 for b in pair)
    def response(self,arm,neurons=100,empty=False):
        d=candidate.Tests().draft()
        if arm=="baseline":d.update(full_story="五月開放計劃。",relevance_days=1)
        if empty:d={k:[] if k=="watch" else "" for k in candidate.FIELDS}
        raw=candidate.Tests().response(d)
        if neurons is not None:raw["usage"]={"neurons":neurons}
        return json.dumps(raw).encode()
    def simulate(self,responses,budget=10000,confirmed=True,change=None,*,min_budget=MIN_BUDGET):
        v,ids,digest,pins=self.fixture()
        if change=="view":v["evidence"][0]["text"]+=" drift"
        if change=="pin":pins=("0"*64,pins[1])
        snapshots=[];calls=[]
        def req(b):
            calls.append(b.binding_id)
            self.assertEqual(snapshots[-1]["attempts_reserved"],len(calls))
            self.assertEqual(snapshots[-1]["status"],"attempt_reserved")
            r=responses[len(calls)-1]
            if isinstance(r,Exception):raise r
            return r
        s=execute(v,ids,digest,pins,confirmed,budget,req,snapshots.append,min_budget=min_budget)
        return s,calls,snapshots
    def test_paired_exact(self):
        s,c,ss=self.simulate([self.response("baseline"),self.response("candidate")])
        self.assertEqual([r["arm"] for r in s["rows"]],list(ORDER))
        self.assertEqual((s["status"],len(c)),("pair_held_for_semantic_review",2))
        self.assertNotEqual(*c)
        self.assertFalse(s["semantic_evaluation_complete"])
        self.assertTrue(all("raw_response_base64" in r for r in s["rows"]))
        self.assertTrue(all("raw_response_base64" not in r and "decoded" not in r for r in public_summary(s)["rows"]))
        self.assertEqual(set(review_surfaces(s)[0]["reader_fields"]),candidate.FIELDS)
    def test_candidate_abstention_not_success(self):
        s,c,_=self.simulate([self.response("baseline"),self.response("candidate",empty=True)])
        self.assertEqual(s["rows"][1]["outcome"],"writer_abstained")
        self.assertEqual(review_surfaces(s)[1]["outcome"],"writer_abstained")
        self.assertFalse(s["publication_authorized"])
    def test_first_failure_no_retry(self):
        s,c,_=self.simulate([URLError("down")])
        self.assertEqual((len(c),s["status"]),(1,"transport_failure"))
        with self.assertRaises(ValueError):review_surfaces(s)
    def test_second_failure_no_retry(self):
        s,c,_=self.simulate([self.response("baseline"),URLError("down")])
        self.assertEqual((len(c),s["status"]),(2,"transport_failure"))
    def test_unverified_usage_stops(self):
        s,c,_=self.simulate([self.response("baseline",neurons=None)])
        self.assertEqual((len(c),s["status"]),(1,"usage_unverified"))
    def test_above_reserve_stops(self):
        s,c,_=self.simulate([self.response("baseline",neurons=4100)])
        self.assertEqual((len(c),s["status"]),(1,"usage_above_reserve"))
    def test_low_budget(self):
        with self.assertRaises(ValueError):self.simulate([],budget=8199)
    def test_budget_8300(self):
        s,c,_=self.simulate([self.response("baseline"),self.response("candidate")],budget=8300)
        self.assertEqual((len(c),s["status"],s["initial_confirmed_planning_budget"]),(2,"pair_held_for_semantic_review",8300))
    def test_budget_boundary(self):
        self.assertEqual(validate_budget("8200"),8200)
        self.assertEqual(validate_budget("10000"),10000)
        for v in ("8199","10001","8300.0","",8300):
            with self.assertRaises(ValueError):validate_budget(v)
    def test_first_at_reserve(self):
        s,c,_=self.simulate([self.response("baseline",neurons=4000),self.response("candidate")],budget=8200)
        self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
    def test_adaptive_admission(self):
        self.assertEqual(validate_budget("6000",ADAPTIVE_MIN_BUDGET),6000)
        with self.assertRaises(ValueError):validate_budget("5999",ADAPTIVE_MIN_BUDGET)
        with self.assertRaises(ValueError):validate_budget("6800")
        with self.assertRaises(ValueError):self.simulate([],budget=5999,min_budget=ADAPTIVE_MIN_BUDGET)
        s,c,_=self.simulate([self.response("baseline",639.77),self.response("candidate",851.65)],budget=6800,min_budget=ADAPTIVE_MIN_BUDGET)
        self.assertEqual((len(c),s["status"],s["minimum_admission_neurons"],s["remaining_planning_estimate"]),(2,"pair_held_for_semantic_review",6000,5108))
    def test_adaptive_second_reserve_boundary(self):
        s,c,_=self.simulate([self.response("baseline",2600),self.response("candidate")],budget=6800,min_budget=ADAPTIVE_MIN_BUDGET)
        self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
        s,c,_=self.simulate([self.response("baseline",2601)],budget=6800,min_budget=ADAPTIVE_MIN_BUDGET)
        self.assertEqual((len(c),s["status"],s["remaining_planning_estimate"]),(1,"budget_hold",4099))
    def test_adaptive_unknown_usage_and_failure_stop(self):
        for response,outcome in ((self.response("baseline",neurons=None),"usage_unverified"),(URLError("down"),"transport_failure"),(self.response("baseline",4100),"usage_above_reserve")):
            s,c,_=self.simulate([response],budget=6800,min_budget=ADAPTIVE_MIN_BUDGET)
            self.assertEqual((len(c),s["status"]),(1,outcome))
    def test_no_confirmation(self):
        with self.assertRaises(ValueError):self.simulate([],confirmed=False)
    def test_frozen_view_drift(self):
        with self.assertRaises(ValueError):self.simulate([],change="view")
    def test_frozen_payload_drift(self):
        with self.assertRaises(ValueError):self.simulate([],change="pin")
    def test_invalid_first_contract_stops(self):
        s,c,_=self.simulate([self.response("candidate")])
        self.assertEqual((len(c),s["status"]),(1,"invalid_response"))
    def test_candidate_invalid_contract(self):
        s,c,_=self.simulate([self.response("baseline"),self.response("baseline")])
        self.assertEqual((len(c),s["status"]),(2,"invalid_response"))

if __name__=="__main__":unittest.main()
