"""V58.11.1 experimental offline editorial boundary, not a new production Writer.
Replay original source and reply evidence. No network requests, generated edits,
automatic semantic judgments, effective expiry date, or publication authorization.
"""
import argparse
import base64
import copy
import json
import unittest
from pathlib import Path

import test_writer_real_event_batch_resume as resume

VERSION="58.11.1"
RUN="51631084488"
HEAD="b52f8d4ecaf2814d644db4281af924c0cd61ef4a"
PINS={
    "manifest.json":"3e4569cbfdc08c3d6a8470b2176087b6bb542c1fb16133acc4680cd06060542c",
    "batch-summary.json":"e04b6ee74a3d6fc289a403ddb6184e96ff47a353cf159656f775be3fb70f1642",
    "batch-review-private.json":"1542b187bc2e7adfe5713dd240f9c384705e23887ad0975029f11ae2b0c1af77",
    "reader-drafts.json":"7a9b899d5d6239887b7f0a141df63c2f4185f6177430340cbb9e7368d4415cb4",
}
prior=resume.prior
candidate,compat=resume.candidate,resume.compat
NEED,SHA,CANON,strict_json=resume.NEED,resume.SHA,resume.CANON,resume.strict_json
TEXT_FIELDS={"title","summary","full_story","importance","watch"}
ORIGIN="retrospective_development_partner_KU73_KU75"
RISK_TYPES={"scope","status","attribution","units","date","unsupported_inference","reader_depth","proportion"}
SEVERITIES={"material","advisory"}


def replay(source,history,latest):
    bindings=prior.preflight(source)
    old=resume.replay_history(history,bindings)
    NEED((latest/"run-id.txt").read_bytes()==(RUN+"\n").encode(),"Continuation reservation")
    docs={}
    for n,pin in PINS.items():
        raw=(latest/n).read_bytes()
        NEED(SHA(raw)==pin,"Continuation pin mismatch: "+n)
        docs[n]=(raw,strict_json(raw.decode("utf-8")))
    m=docs["manifest.json"][1];s=docs["batch-summary.json"][1]
    review=docs["batch-review-private.json"][1];drafts=docs["reader-drafts.json"][1]
    NEED(m["version"]==resume.VERSION and m["run_id"]==RUN and m["head_sha"]==HEAD and
         m["source_run"]==prior.SOURCE_RUN and m["history_run"]==resume.HISTORY_RUN and
         m["publication_authorized"] is False and set(m["files"])==set(PINS)-{"manifest.json"},"Manifest identity")
    for n,v in m["files"].items():
        raw=docs[n][0];NEED(v=={"sha256":SHA(raw),"bytes":len(raw)},"Manifest integrity")
    NEED(review["summary"]==s and s["version"]==resume.VERSION and s["run_id"]==RUN and s["head_sha"]==HEAD and
         s["history_run"]==resume.HISTORY_RUN and s["history_head_sha"]==resume.HISTORY_HEAD and
         s["history_manifest_sha256"]==resume.HISTORY_PINS["manifest.json"] and s["source_run"]==prior.SOURCE_RUN and
         s["source_packet_sha256"]==prior.PINS["source-batch-private.json"] and s["source_head_sha"]==prior.SOURCE_HEAD and
         s["model"]==candidate.MODEL and s["provider"]==candidate.PROVIDER and s["new_request_ceiling"]==1 and
         s["new_attempts_reserved"]==1 and s["total_attempts_reserved"]==3 and s["total_structurally_accepted"]==2 and
         s["all_events_attempted"] is True and s["all_events_structurally_accepted"] is False and s["stop"]=="complete" and
         s["not_attempted_events"]==[] and s["publisher_requests"]==s["gemini_requests"]==0 and
         s["semantic_evaluation_complete"] is False and s["publication_authorized"] is False and s["billing_verified"] is False,
         "Continuation scope")
    rows=review["rows"]
    NEED(len(rows)==3 and rows[:2]==[{**r,"origin_run":resume.HISTORY_RUN,"new_request":False} for r in old],"Historical outcomes drift")
    row=rows[2];b=bindings[2]
    NEED(row["origin_run"]==RUN and row["new_request"] is True and row["attempt"]==3 and
         row["stratum"]==prior.source.CASES[2]["stratum"] and all(row[k]==v for k,v in candidate.row_metadata(b).items()),
         "Continuation target identity")
    raw=base64.b64decode(row["raw_response_base64"],validate=True)
    NEED(len(raw)<=candidate.MAX_RESPONSE and SHA(raw)==row["raw_response_sha256"],"Raw digest")
    resp=strict_json(raw.decode("utf-8"));a=compat.assess(b,resp,b.binding_id)
    NEED(a["outcome"]=="structurally_accepted" and all(row[k]==v for k,v in a.items()) and
         compat.response_usage(resp)==row["usage"],"Continuation replay")
    NEED(s["initial_confirmed_planning_budget"]==row["remaining_planning_before"]==6000 and
         s["per_call_planning_reserve"]==row["reserve_neurons"]==prior.PER_CALL_RESERVE and
         s["usage_buffer_neurons"]==prior.USAGE_BUFFER and prior.debit_for(row["usage"])==row["planning_debit"]==911 and
         s["remaining_planning_estimate"]==row["remaining_planning_after"]==5089,"Continuation ledger")
    NEED([prior.safe_row(r) for r in rows]==s["rows"],"Public/private summary mismatch")
    NEED(drafts=={"version":resume.VERSION,"drafts":[{"event":r["event"],"stratum":r["stratum"],
         "draft":r["draft"],"draft_sha256":SHA(CANON(r["draft"]))} for r in prior.accepted_rows(rows)],
         "publication_authorized":False},"Accepted draft list")
    source_packet=strict_json((source/"source-batch-private.json").read_text())
    return bindings,rows,source_packet


def content_boundary(b,response,observed_binding):
    """Keep original validator result; extract diagnostic content only on strict transport/shape.
    No fake relevance value, clamp, replacement, or promotion to original accepted draft.
    """
    original=compat.assess(b,response,observed_binding)
    out={"original_outcome":original["outcome"],"native_outcome":original["native_outcome"],
         "normalization":original["normalization"],"content_status":"held_invalid_content",
         "metadata_status":"held_unavailable","requested_relevance_days":None,"effective_relevance_days":None,
         "content_candidate":None,"publication_authorized":False}
    try:
        NEED(candidate.from_original(b.arm,b.original)==b and observed_binding==b.binding_id,"Binding")
        NEED(response.get("model")==candidate.MODEL,"Model identity")
        choices=response["choices"];NEED(isinstance(choices,list) and len(choices)==1,"Choice count")
        c=choices[0];NEED(c.get("finish_reason")=="stop","Finish")
        msg=c["message"];NEED(msg.get("role")=="assistant" and not msg.get("tool_calls") and
          not msg.get("function_call") and not msg.get("refusal"),"Message")
        raw=msg["content"];NEED(isinstance(raw,str),"Content")
        if original["normalization"]=="single_json_markdown_fence":
            match=compat.FENCE.fullmatch(raw);NEED(match is not None,"Fence");raw=match.group(1)
        parsed=strict_json(raw)
        NEED(isinstance(parsed,dict) and set(parsed)==candidate.contract.FIELDS,"Exact fields")
        NEED(all(isinstance(parsed[k],str) for k in ("title","summary","full_story","importance")) and
             all(parsed[k].strip() for k in ("title","summary","full_story")),"Text")
        NEED(isinstance(parsed["watch"],list) and len(parsed["watch"])<=3 and
             all(isinstance(x,str) and x.strip() for x in parsed["watch"]),"Watch")
        # Only a bounded integer range violation is recoverable as diagnostic content.
        # Wrong types never become a valid candidate under this experiment.
        days=parsed["relevance_days"];NEED(type(days) is int,"Metadata type")
        valid=1<=days<=30
        NEED((valid and original["outcome"]=="structurally_accepted") or
             (not valid and original["outcome"]=="invalid_response" and original["error_type"]=="ValueError"),
             "Original outcome mismatch")
        content={"id":b.original.event,**{k:copy.deepcopy(parsed[k]) for k in TEXT_FIELDS}}
        out.update(content_status="content_candidate" if valid else "diagnostic_only_metadata_hold",
                   metadata_status="proposed_in_range" if valid else "held_out_of_range",
                   requested_relevance_days=days,content_candidate=content)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError):pass
    return out


def review_packet(case,b,boundary,raw_digest):
    units=case["view"]["evidence"];ids=[u["unit_id"] for u in units]
    NEED(case["event"]==b.original.event and case["view"]["id"]==b.original.event and len(ids)==len(set(ids)),"Scope identity")
    NEED(boundary["content_candidate"] is not None,"No diagnostic content")
    return {"event":case["event"],"binding_id":b.binding_id,"raw_response_sha256":raw_digest,
            "content_sha256":SHA(CANON(boundary["content_candidate"])),"scope_sha256":SHA(CANON(units)),
            "reference_ids":[x["id"] for x in case["reader_reference"]],"scope_ids":ids}


def accuracy_gate(packet,record):
    # The supplied reference is a nonexhaustive, retrospective human/development-partner assessment.
    # It cannot certify semantic truth or authorize publication, including a no-issue label.
    out={"review_status":"held_review_missing_or_invalid","material_risks":None,"advisories":None,
         "semantic_evaluation_complete":False,"publication_authorized":False}
    try:
        NEED(set(record)=={"origin","packet","findings"} and record["origin"]==ORIGIN and record["packet"]==packet,
             "Review identity")
        findings=record["findings"];NEED(isinstance(findings,list),"Findings")
        ids=[]
        for f in findings:
            NEED(set(f)=={"id","type","severity","evidence_ids","explanation"} and isinstance(f["id"],str) and f["id"] and
                 f["type"] in RISK_TYPES and f["severity"] in SEVERITIES and isinstance(f["explanation"],str) and f["explanation"].strip(),"Finding schema")
            refs=f["evidence_ids"];NEED(isinstance(refs,list) and refs and len(refs)==len(set(refs)) and set(refs)<=set(packet["scope_ids"]),"Finding scope")
            ids.append(f["id"])
        NEED(len(ids)==len(set(ids)),"Duplicate finding")
        material=[f["id"] for f in findings if f["severity"]=="material"]
        advisory=[f["id"] for f in findings if f["severity"]=="advisory"]
        out.update(review_status="held_material_risk" if material else "reviewed_nonexhaustive_not_cleared",
                   material_risks=material,advisories=advisory)
    except (ValueError,KeyError,TypeError,AttributeError):pass
    return out


def route_plan(items,confirmed_budget):
    """Plan, not dispatch: importance rank comes from editor; no category quota or ranking inference.
    Explicit depth decision + complexity route; charge a conservative reserve per planned Qwen request.
    None means unknown quota. No fallback provider, no mandatory second AI call.
    """
    NEED(confirmed_budget is None or type(confirmed_budget) is int and 0<=confirmed_budget<=prior.FREE_DAILY,"Budget")
    NEED(isinstance(items,list) and len({x["event"] for x in items})==len(items),"Unique event")
    for x in items:
        NEED(set(x)=={"event","importance_rank","stratum","deep_read_required","source_ready"} and
             type(x["importance_rank"]) is int and x["importance_rank"]>0 and x["stratum"] in ("routine","complex","context") and
             type(x["deep_read_required"]) is bool and type(x["source_ready"]) is bool,"Editorial input")
    NEED(len({x["importance_rank"] for x in items})==len(items),"Unique explicit importance rank")
    remaining=confirmed_budget;routes=[]
    for x in sorted(items,key=lambda x:x["importance_rank"]):
        if not x["source_ready"]:route="held_source"
        elif not x["deep_read_required"]:route="lightweight_candidate_unassigned"
        elif remaining is None or remaining<prior.PER_CALL_RESERVE:route="held_budget"
        else:route="selective_qwen_candidate";remaining-=prior.PER_CALL_RESERVE
        routes.append({"event":x["event"],"importance_rank":x["importance_rank"],"route":route})
    return {"routes":routes,"remaining_planning_reserve":remaining,"dispatch_authorized":False,
            "publication_authorized":False,"second_pass_required":False}


def evaluate(source,history,latest,reference):
    bindings,rows,packet=replay(source,history,latest)
    raw_ref=reference.read_bytes()
    NEED(SHA(raw_ref)==REFERENCE_PIN,"Reference pin mismatch")
    ref=strict_json(raw_ref.decode("utf-8"))
    NEED(ref["version"]==VERSION and ref["origin"]==ORIGIN and ref["source_run"]==prior.SOURCE_RUN and
         ref["writer_run"]==RUN and [x["packet"]["event"] for x in ref["records"]]==list(prior.EVENTS),"Reference census")
    public=[]
    for b,row,case,record in zip(bindings,rows,packet["cases"],ref["records"]):
        response=strict_json(base64.b64decode(row["raw_response_base64"],validate=True).decode("utf-8"))
        boundary=content_boundary(b,response,b.binding_id)
        NEED(boundary["original_outcome"]==row["outcome"],"Original outcome drift")
        rp=review_packet(case,b,boundary,row["raw_response_sha256"])
        gate=accuracy_gate(rp,record)
        NEED(gate["review_status"]!="held_review_missing_or_invalid","Reference invalid")
        public.append({"event":case["event"],"stratum":row["stratum"],
             **{k:v for k,v in boundary.items() if k!="content_candidate"},
             "content_sha256":rp["content_sha256"],"accuracy":gate,
             "edition_eligible":False})
    # Explicit hypothetical preference order: exercise scarce budget priority, not actual news ranking.
    fixtures=[{"event":prior.EVENTS[2],"importance_rank":1,"stratum":"context","deep_read_required":True,"source_ready":True},
              {"event":prior.EVENTS[1],"importance_rank":2,"stratum":"complex","deep_read_required":True,"source_ready":True},
              {"event":prior.EVENTS[0],"importance_rank":3,"stratum":"routine","deep_read_required":False,"source_ready":True}]
    return {"version":VERSION,"source_run":prior.SOURCE_RUN,"writer_run":RUN,"reference_sha256":SHA(raw_ref),
            "reference_origin":ORIGIN,"rows":public,"routing_simulations":{"hypothetical_only":True,
                "budget_4500":route_plan(fixtures,4500),"budget_9000":route_plan(fixtures,9000),
                "unknown_budget":route_plan(fixtures,None)},"ai_requests":0,"source_requests":0,
            "semantic_evaluation_complete":False,"publication_authorized":False}


# Exact private retrospective reference hash inserted after reference preparation.
REFERENCE_PIN="5c17fe3dcbf476d5fe2c887afd6ca13b2e9807555e2693ffe6c756726befe155"


class Tests(unittest.TestCase):
    def setUp(self):
        old=prior.Tests();old.setUp()
        self.b=old.bindings[0];self.good=strict_json(old.good().decode())
    def answer(self,changes=None,wrap=False):
        x=copy.deepcopy(self.good);p=strict_json(x["choices"][0]["message"]["content"]);p.update(changes or {})
        c=json.dumps(p);x["choices"][0]["message"]["content"]="```json\n"+c+"\n```" if wrap else c
        return x
    def test_original_accepted_no_effective_metadata(self):
        a=content_boundary(self.b,self.answer(),self.b.binding_id)
        self.assertEqual(a["original_outcome"],"structurally_accepted")
        self.assertEqual(a["metadata_status"],"proposed_in_range");self.assertIsNone(a["effective_relevance_days"])
        self.assertFalse(a["publication_authorized"])
    def test_rejected_horizon_diagnostic_only(self):
        a=content_boundary(self.b,self.answer({"relevance_days":90},True),self.b.binding_id)
        self.assertEqual((a["original_outcome"],a["content_status"],a["metadata_status"],a["requested_relevance_days"]),
                         ("invalid_response","diagnostic_only_metadata_hold","held_out_of_range",90))
        self.assertIsNone(a["effective_relevance_days"]);self.assertNotIn("relevance_days",a["content_candidate"])
        self.assertFalse(a["publication_authorized"])
    def test_noninteger_horizon_not_recovered(self):
        for x in (True,"90",90.0,None):
            self.assertIsNone(content_boundary(self.b,self.answer({"relevance_days":x}),self.b.binding_id)["content_candidate"])
    def test_invalid_content_not_recovered(self):
        for x in ({"title":" "},{"watch":[""]},{"full_story":5},{"extra":"data"}):
            self.assertIsNone(content_boundary(self.b,self.answer({**x,"relevance_days":90}),self.b.binding_id)["content_candidate"])
    def test_wrong_binding_model_finish(self):
        x=self.answer();self.assertIsNone(content_boundary(self.b,x,"other")["content_candidate"])
        x["model"]="other";self.assertIsNone(content_boundary(self.b,x,self.b.binding_id)["content_candidate"])
        x=self.answer();x["choices"][0]["finish_reason"]="length"
        self.assertIsNone(content_boundary(self.b,x,self.b.binding_id)["content_candidate"])
    def test_nonexact_fence(self):
        x=self.answer(wrap=True);x["choices"][0]["message"]["content"]+=" prose"
        self.assertIsNone(content_boundary(self.b,x,self.b.binding_id)["content_candidate"])
    def test_duplicate_json_key(self):
        x=self.answer();v=x["choices"][0]["message"]["content"];x["choices"][0]["message"]["content"]=v[:-1]+',"title":"duplicate"}'
        self.assertIsNone(content_boundary(self.b,x,self.b.binding_id)["content_candidate"])
    def test_reviewer_hold_and_nonexhaustive(self):
        p={"scope_ids":["u"],"event":"e"};r={"packet":p,"origin":ORIGIN,"findings":[]}
        self.assertEqual(accuracy_gate(p,r)["review_status"],"reviewed_nonexhaustive_not_cleared")
        r["findings"]=[{"id":"R","type":"status","severity":"material","evidence_ids":["u"],"explanation":"example"}]
        a=accuracy_gate(p,r);self.assertEqual(a["review_status"],"held_material_risk");self.assertFalse(a["publication_authorized"])
        r["findings"][0]["evidence_ids"]=["foreign"]
        self.assertEqual(accuracy_gate(p,r)["review_status"],"held_review_missing_or_invalid")
    def test_stale_or_missing_review(self):
        p={"scope_ids":["u"],"event":"e"}
        for r in ({},{"packet":{**p,"event":"different"},"origin":ORIGIN,"findings":[]}):
            self.assertEqual(accuracy_gate(p,r)["review_status"],"held_review_missing_or_invalid")
    def route_input(self):
        return [{"event":"b","importance_rank":2,"stratum":"complex","source_ready":True,"deep_read_required":True},
                {"event":"a","importance_rank":1,"stratum":"context","source_ready":True,"deep_read_required":True},
                {"event":"c","importance_rank":3,"stratum":"routine","source_ready":True,"deep_read_required":False}]
    def test_importance_first_scarce_budget(self):
        a=route_plan(self.route_input(),4500)
        self.assertEqual([x["event"] for x in a["routes"]],["a","b","c"])
        self.assertEqual([x["route"] for x in a["routes"]],["selective_qwen_candidate","held_budget","lightweight_candidate_unassigned"])
        self.assertEqual(a["remaining_planning_reserve"],0);self.assertFalse(a["dispatch_authorized"])
    def test_no_category_quota(self):
        items=self.route_input()[:2];items[0]["stratum"]="context"
        self.assertEqual([x["route"] for x in route_plan(items,9000)["routes"]],["selective_qwen_candidate"]*2)
    def test_source_hold_budget_unknown(self):
        items=self.route_input();items[1]["source_ready"]=False
        self.assertEqual([x["route"] for x in route_plan(items,None)["routes"]],["held_source","held_budget","lightweight_candidate_unassigned"])
    def test_duplicate_rank_or_event(self):
        a=self.route_input();a[0]["importance_rank"]=1
        with self.assertRaises(ValueError):route_plan(a,9000)
        a=self.route_input();a[0]["event"]="a"
        with self.assertRaises(ValueError):route_plan(a,9000)
    def test_no_deep_read_flag(self):
        a=self.route_input();a[1]["deep_read_required"]=False
        self.assertEqual(route_plan(a,4500)["routes"][0]["route"],"lightweight_candidate_unassigned")
    def test_editor_can_prioritize_routine_depth(self):
        a=self.route_input();a[2].update(importance_rank=1,deep_read_required=True);a[1]["importance_rank"]=3
        self.assertEqual(route_plan(a,4500)["routes"][0]["route"],"selective_qwen_candidate")
    def test_unknown_budget_not_zero_cost_claim(self):
        self.assertIsNone(route_plan(self.route_input(),None)["remaining_planning_reserve"])


def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    for n in ("source","history","latest","reference","output"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(all(x is not None for x in (a.source,a.history,a.latest,a.reference,a.output)),"Required offline inputs")
    result=evaluate(a.source,a.history,a.latest,a.reference)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    candidate.atomic(a.output,result)
    print("Offline editorial boundary:",len(result["rows"]),"events; AI requests:",result["ai_requests"],flush=True)


if __name__=="__main__":main()
