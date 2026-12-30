"""V60.23 offline routing intent, not a scheduler, classifier or authorization gate."""
import argparse
import collections
import json
from pathlib import Path
import test_editorial_role_handoff_contract as manual
import test_editorial_judgment_integration as ai

VERSION="60.23"
require=ai.require
PINS={"test_editorial_role_handoff_contract.py":"20c8b0f26a1c48eb8eb69657ed028c9358193c17",
      "test_editorial_judgment_integration.py":"84045c8430dea0a4ac22b7b6f25048766b1d24cf"}
ROUTES={
    "reported_event":"event_evidence_review",
    "reported_trend":"feature_evidence_review",
    "analysis":"feature_evidence_review",
    "profile":"profile_evidence_review",
    "artist_profile":"profile_evidence_review",
    "obituary":"obituary_evidence_review",
    "product_release":"release_evidence_review",
    "product_update":"release_evidence_review",
    "review_or_roundup":"review_or_roundup_evidence_review",
    "uncertain":"role_clarification",
}
EVIDENCE={
    "listing_only":"obtain_original_body",
    "headline_only":"obtain_original_body",
    "desk_body_unbound":"bind_original_body",
    "prior_desk_body_unbound":"revalidate_and_bind_context",
    "archived_extraction_unverified":"validate_original_body",
}
TECH={
    "metadata_review_candidate":"metadata_review_pending",
    "prior_context_review_reused":"prior_context_revalidation",
    "held":"technical_hold",
    "article":"archived_article_unverified",
    "google_news_unresolved":"original_resolution_hold",
}
FIELDS={"id","origin","role","time","evidence","technical","scope","importance",
        "original_contract","candidate_contract","prior_review","source_ref"}
NO_GRANTS=dict(source_ready=False,source_evidence_authorized=False,editorial_value_verified=False,
               importance_verified=False,event_identity_verified=False,writer_authorized=False,
               rank_authorized=False,publication_authorized=False,registry_adopted=False,
               auto_dispatch_authorized=False)


def route(x):
    require(type(x) is dict and set(x)==FIELDS,"input fields")
    require(all(isinstance(x[k],str) and x[k] for k in FIELDS),"input values")
    require(x["origin"] in ("manual_60.20","model_60.22","synthetic_control"),"origin")
    require(x["importance"] in ("high","medium","low","uncertain","unassessed"),"importance")
    require(x["original_contract"] in ("manual_advisory","held_batch","synthetic_only"),"contract origin")
    require(x["candidate_contract"] in ("not_applicable","offline_structural_candidate","held"),"candidate contract")
    require(x["prior_review"] in ("none","event_evidence_review","feature_evidence_review",
                 "obtain_original_body","sensitive_claim_evidence_review","release_evidence_review"),"prior review")
    # Technical/evidence axes are preserved, even if another source suggests a role.
    technical_gate=TECH.get(x["technical"],"unknown_technical_state_hold")
    evidence_action=EVIDENCE.get(x["evidence"],"unknown_evidence_state_hold")
    role_intent=ROUTES.get(x["role"],"role_clarification")
    if x["prior_review"]=="sensitive_claim_evidence_review":
        # A previously identified risk is sticky; route labels are not risk detectors.
        role_intent="sensitive_claim_evidence_review"
    if technical_gate=="unknown_technical_state_hold" or evidence_action=="unknown_evidence_state_hold":
        next_review="clarify_source_state"
    elif x["evidence"] in ("headline_only","listing_only") or x["scope"]=="insufficient_material":
        # Retain editorial hypothesis, but do not pass it off as current reviewable content.
        if x["evidence"] not in ("headline_only","listing_only"):
            evidence_action="resolve_insufficient_material"
        next_review="obtain_original_body" if x["evidence"] in ("headline_only","listing_only") else "resolve_insufficient_material"
    else:
        next_review=evidence_action
    # Technical hold, original batch hold, and editorial intent are independent.
    # This is a plan for human review, never permission to execute a later stage.
    blockers=[technical_gate,evidence_action,"semantic_and_risk_review_required"]
    if x["original_contract"]=="held_batch": blockers.append("original_contract_held")
    if x["candidate_contract"]=="held": blockers.append("candidate_contract_held")
    if x["prior_review"]=="sensitive_claim_evidence_review": blockers.append("sensitive_claim_review_required")
    return dict(input=dict(x),technical_gate=technical_gate,evidence_action=evidence_action,
                editorial_review_intent=role_intent,proposed_next_review=next_review,
                blockers=blockers,disposition="advisory_hold",event_ledger_action="none",
                placement="unassigned",**NO_GRANTS)


def adapt_manual(result):
    require(result["version"]=="60.20" and result["source_ready_packets"]==0,"manual parent")
    out=[]
    for r in result["cases"]:
        require(all(r[k] is False for k in manual.FLAGS) and r["event_ledger_action"]=="none" and r["placement"]=="unassigned","manual grants")
        out.append(dict(id=r["case_id"],origin="manual_60.20",role=r["editorial_role"],
            time=r["temporal_relation"],evidence=r["evidence_level"],technical=r["technical_status"],
            scope=r["evidence_scope"],importance="unassessed",original_contract="manual_advisory",
            candidate_contract="not_applicable",prior_review=r["next_review"],source_ref=r["source_url_hash"]))
    return out


def adapt_ai(result):
    require(result["version"]=="60.22" and result["original_batch_status"]=="held" and result["original_accepted"]==0 and result["source_ready_packets"]==0,"AI parent")
    out=[]
    for r in result["rows"]:
        require(all(r[k] is False for k in ai.FLAGS) and r["source_body_verified"] is False and r["editorial_value_verified"] is False and r["original_contract_status"]=="held_batch" and r["event_ledger_action"]=="none" and r["placement"]=="unassigned","AI grants")
        out.append(dict(id=r["id"],origin="model_60.22",role=r["advisory_role"],time=r["advisory_time"],
            evidence=r["evidence_level"],technical=r["technical_status"],scope=r["advisory_scope"],
            importance=r["advisory_importance"],original_contract=r["original_contract_status"],
            candidate_contract="held" if r["candidate_errors"] or result["candidate_batch_status"]=="held" else "offline_structural_candidate",
            prior_review="none",source_ref=r["model_output_ref"]))
    return out


def checked(desk,cohort,review,diagnostic,parent,actual):
    for module in (manual,ai):
        path=Path(module.__file__)
        require(ai.prior.blob(path.read_bytes())==PINS[path.name],"parent code pin")
    m=manual.project(*manual.checked(desk,cohort,review,diagnostic))
    a=ai.project(*ai.checked(parent,actual))
    return adapt_manual(m)+adapt_ai(a)


def project(inputs):
    require(len({x["id"] for x in inputs})==len(inputs),"duplicate input")
    return dict(version=VERSION,source_requests=0,model_calls=0,cases=[route(x) for x in inputs])


def validate(result,inputs):
    require(result==project(inputs),"route contract mismatch")


def summary(result):
    rows=result["cases"]
    return dict(version=VERSION,case_count=len(rows),source_requests=0,model_calls=0,
        origins=dict(collections.Counter(r["input"]["origin"] for r in rows)),
        technical_gates=dict(collections.Counter(r["technical_gate"] for r in rows)),
        review_intents=dict(collections.Counter(r["editorial_review_intent"] for r in rows)),
        evidence_actions=dict(collections.Counter(r["proposed_next_review"] for r in rows)),
        original_contract_holds=sum("original_contract_held" in r["blockers"] for r in rows),
        source_ready_packets=sum(r["source_ready"] for r in rows),writer_grants=sum(r["writer_authorized"] for r in rows),
        rank_grants=sum(r["rank_authorized"] for r in rows),publication_grants=sum(r["publication_authorized"] for r in rows),
        event_ledger_entries_created=0,auto_dispatch_grants=sum(r["auto_dispatch_authorized"] for r in rows))


def main():
    p=argparse.ArgumentParser()
    for k in ("desk","cohort","review","diagnostic","parent","actual"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    x=checked(a.desk,a.cohort,a.review,a.diagnostic,a.parent,a.actual)
    r=project(x);validate(r,x)
    print(json.dumps(summary(r),sort_keys=True,indent=2))
if __name__=="__main__": main()
