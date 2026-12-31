"""V60.28: offline role-aware evidence-review queue, not an automatic classifier or Writer grant."""
import argparse,collections,json
from pathlib import Path
import test_editorial_alias_regression as a
import test_editorial_routing as routing
g=a.g
p=a.p
require=p.require
VERSION="60.28"
RUN27="52891075977"
HEAD27="024787a0573e66a32059312dec3cf5b13df208e8"
PINS27={"summary.json":"727f03dbaf04e03450a8cde1ccf95e26ba94411e","review.json":"06b8fe167a7b49004942d05bf2d82f55907fd066","manifest.json":"d6ef0e185883948847fc00efd5c2daac923d3354","run-id.txt":"2845ea61c1071c74bc43813aed5f47824bb566a1"}
DESK_PIN="c0c09142b9d4f416f61759fa1950c7470813248e"
ROUTING_CODE="f52c79d36da58c95258b3ab9d8189b68c4799de5"
IDS=("B02","B01","E5","E7","H01","H02","H03","H04")
# Desk-derived advisory annotations, not a classifier. No importance or category quota.
# role, temporal scope, review intent (V60.23 intent where compatible), required reader-critical evidence.
ANNOTATIONS={
 "B02":("review_or_roundup","retrospective","review_or_roundup_evidence_review",("author_preference_not_objective_ranking","selection_context","body_boundary_noise")),
 "B01":("product_update","announced_or_available_update","release_evidence_review",("feature_plan_platform_beta_boundaries","company_claim_attribution","availability_at_source_date")),
 "E5":("artist_profile","publication_date_only","profile_evidence_review",("original_identity_and_body","profile_not_new_event","attributed_biography")),
 "E7":("product_release","announced_future_release","release_evidence_review",("planned_not_completed","item_and_release_date_scope","publisher_attribution")),
 "H01":("commentary","shared_recording_not_official_release","feature_evidence_review",("author_opinion_vs_reported_fact","recording_vs_official_release","album_film_speculation_unconfirmed")),
 "H02":("planned_exhibition","announced_future_event","feature_evidence_review",("planned_dates_and_venue","curator_attribution","not_completed_opening")),
 "H03":("interview","interview_and_reported_period","feature_evidence_review",("speaker_and_statement_attribution","company_reported_results_period","not_independent_effectiveness")),
 "H04":("recommendations","retrospective","review_or_roundup_evidence_review",("original_identity_and_body","subjective_selection_not_rank","album_ep_distinction")),
}
# Proposed contrast sample, not importance selection: one update/control and three distinct roles.
PILOT=("B01","H01","H02","H03")
FLAGS={**p.FLAGS,**routing.NO_GRANTS,"body_available_to_writer":False,"semantic_scope_verified":False}

def load_inputs(plan24,routing24,actual24,actual25,plan26,actual26,actual27,desk):
    require(p.blob(Path(routing.__file__).read_bytes())==ROUTING_CODE,"routing code")
    paths={k:Path(v) for k,v in locals().copy().items() if k in ("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk")}
    plan24,routing24,actual24,actual25,plan26,actual26,actual27,desk=(paths[k] for k in ("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk"))
    case27=a.freeze(plan26,actual25,plan24,routing24,actual24,actual26)
    require(all(p.blob((actual27/k).read_bytes())==v for k,v in PINS27.items()),"V60.27 archive pins")
    r27=a.verify(actual27,case27)
    require(r27["run_id"]==RUN27 and r27["head_sha"]==HEAD27 and (actual27/"run-id.txt").read_text()==RUN27+"\n","run27")
    require(r27["candidate"]["candidate_status"]=="evidence_review_candidate" and r27["current"]["candidate_status"]=="held","regression recovery")
    cs24=p.load_plan(plan24,routing24)
    r24=p.verify(actual24,cs24)
    cs25=g.prev.freeze(plan24,routing24,actual24);r25=g.prev.verify(actual25,cs25)
    cs26=g.freeze(plan26,actual25,plan24,routing24,actual24);r26=g.verify(actual26,cs26)
    rr=json.loads(routing24.read_bytes())
    # Recompute existing V60.23 routing from frozen inputs; preserve original reservation/holds.
    require(rr["version"]=="60.23" and all(routing.route(x["input"])==x for x in rr["cases"]),"routing replay")
    raw=desk.read_bytes();require(p.blob(raw)==DESK_PIN,"desk pin");d=json.loads(raw)
    require(d["case"]=="B01" and d["runner_body_sha256"]==next(x["body_sha256"] for x in r24["cases"] if x["id"]=="B01") and not any(d[k] for k in ("source_ready","writer_authorized","publication_authorized")),"desk binding")
    plans={c["id"]:c for c in cs24+cs26}
    hist={i:[] for i in IDS}
    for r,version in ((r24,"60.24"),(r25,"60.25"),(r26,"60.26")):
        for x in r["cases"]:hist[x["id"]].append((version,r["run_id"],x))
    hist["H03"].append(("60.27",r27["run_id"],dict(r27["candidate"],id="H03",target_sha256=r27["target_sha256"],page_requests=r27["page_requests"],robots_status=r27["robots_status"])))
    return plans,hist,{x["input"]["id"]:x for x in rr["cases"]},d

def observation(version,run,x):
    status=x.get("candidate_status",x.get("status"))
    require(status in ("held","identity_candidate","evidence_review_candidate"),"observation status")
    require(all(x[k] is False for k in p.FLAGS),"parent grants")
    o=dict(version=version,run_id=run,status=status,reason=x.get("candidate_reason",x.get("reason")),target_sha256=x["target_sha256"],page_requests=x["page_requests"])
    if status=="evidence_review_candidate":
        require(x["body_status"]=="unique_scoped_prose_observed" and x["page_requests"]==1,"body observed")
        o.update(body_sha256=x["body_sha256"],body_paragraphs=x["body_paragraphs"],body_characters=x["body_characters"],date_status=x["date_status"])
        if "anchor_positions" in x:o.update(anchor_status=x["anchor_status"],anchor_positions=x["anchor_positions"])
        else:o["lexical_scope_signals"]=x["scope_signals"]
    return o

def project(plans,hist,prior,desk):
    require(set(plans)==set(hist)==set(IDS),"census")
    rows=[]
    for i in IDS:
        c=plans[i];role,time,intent,needs=ANNOTATIONS[i]
        observed=[observation(*o) for o in hist[i]]
        require(observed and all(x["target_sha256"]==p.digest(c["url"].encode()) for x in observed),"page identity")
        last=observed[-1];eligible=last["status"]=="evidence_review_candidate"
        if i.startswith("H"):require(c["role"]==role,"desk role")
        old=prior.get(i)
        if old:
            require(old["disposition"]=="advisory_hold" and all(old[k] is False for k in routing.NO_GRANTS),"prior grant")
            prior_state={"role":old["input"]["role"],"technical_gate":old["technical_gate"],"evidence_action":old["evidence_action"],"original_contract":old["input"]["original_contract"],"candidate_contract":old["input"]["candidate_contract"],"blockers":old["blockers"],"disposition":old["disposition"],"source_ref":old["input"]["source_ref"]}
        else:prior_state=None
        # A body fingerprint and partial anchors are evidence observations, not retained full text.
        evidence=("scoped_body_fingerprint_and_partial_anchors" if "anchor_positions" in last else "scoped_body_fingerprint_and_lexical_signals") if eligible else "no_runner_body"
        next_action=("rebind_original_body_and_review_scope" if eligible else "park_source_hold_no_automatic_retry")
        blockers=["original_body_not_available_in_packet","semantic_scope_not_verified","reader_value_not_assessed"]
        if prior_state and prior_state["original_contract"]=="held_batch":blockers.append("original_model_batch_hold_preserved")
        if not eligible:blockers.append("technical_hold_preserved")
        row=dict(id=i,source=c["source"],route=c["route"],source_ref=p.digest(c["url"].encode()),history=observed,
                 latest_technical_state=last["status"],evidence_level=evidence,desk_role=role,desk_temporal_scope=time,
                 role_review_intent=intent,role_scope_requirements=list(needs),desk_note=c.get("desk_scope",c.get("desk_observation")),
                 desk_annotation_origin="sealed manual plan; advisory, not model classification or runner fact proof",
                 prior_routing=prior_state,reader_value="unassessed",importance="unassessed",event_ledger_action="none",placement="unassigned",
                 next_evidence_action=next_action,proposed_for_pilot=i in PILOT,blockers=blockers,disposition="advisory_hold",**FLAGS)
        if i=="B01":row["desk_scope_record"]={"blob":DESK_PIN,"assessment":desk["assessment"],"checks":desk["checks"],"limitations":desk["limitations"]}
        require(not row["proposed_for_pilot"] or eligible,"pilot hold")
        rows.append(row)
    return dict(version=VERSION,scope="offline role-aware transition; purposive pilot proposal, not editorial ranking",source_requests=0,model_calls=0,
                cases=rows,proposed_pilot=list(PILOT),pilot_authorized=False,source_ready_packets=0,writer_grants=0,publication_grants=0)

def validate(result,*inputs):
    require(result==project(*inputs),"projection mismatch")

def summary(r):
    return dict(version=VERSION,cases=len(r["cases"]),technical_states=dict(collections.Counter(x["latest_technical_state"] for x in r["cases"])),
        evidence_actions=dict(collections.Counter(x["next_evidence_action"] for x in r["cases"])),
        role_intents=dict(collections.Counter(x["role_review_intent"] for x in r["cases"])),
        proposed_pilot=r["proposed_pilot"],pilot_authorized=False,source_requests=0,model_calls=0,
        available_writer_bodies=sum(x["body_available_to_writer"] for x in r["cases"]),source_ready_packets=0,writer_grants=0,publication_grants=0)

def main():
    q=argparse.ArgumentParser()
    for k in ("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","output"):q.add_argument("--"+k,type=Path,required=True)
    args=q.parse_args();inputs=load_inputs(*(getattr(args,k) for k in ("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk")))
    r=project(*inputs);validate(r,*inputs);args.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name,v in (("transition.json",r),("summary.json",summary(r))):(args.output/name).write_bytes(p.encoded(v))
    print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
