"""V60.20: offline advisory projection of frozen desk judgments, not a classifier.
Non-event candidates must not become manufactured event ledger rows or Writer grants.
"""
import argparse
import collections
import json
from pathlib import Path
import test_complementary_collection as base
import test_complementary_editorial_review as prior
import test_headline_identity_refinement as headline

VERSION = "60.20"
PINS = {
    "v6018.json": "8d9479521cdad0e815266fb7d609b89ff2e60b4c",
    "v6019.json": "65b3490fdcd61aa0511760e09ca98abb0d1612ca",
}
IDS = ("E2", "E4", "E5", "E6", "E7")
# Explicit desk-review annotations, not rules for automatic genre classification.
# role, temporal relation, evidence level, required next review, source of annotation
ANNOTATIONS = {
    "E2": ("reported_event", "new_development_as_reported", "desk_body_unbound", "event_evidence_review", "attributed_event_brief_candidate"),
    "E4": ("reported_trend", "context_not_single_event", "prior_desk_body_unbound", "feature_evidence_review", "contextual_feature_candidate"),
    "E5": ("artist_profile", "publication_date_only", "listing_only", "obtain_original_body", "artist_discovery_profile_hypothesis"),
    "E6": ("reported_event", "new_development_as_reported", "desk_body_unbound", "sensitive_claim_evidence_review", "attributed_artist_legal_development_candidate"),
    "E7": ("product_release", "announced_future_release", "desk_body_unbound", "release_evidence_review", "product_collaboration_release_candidate"),
}
FLAGS = {
    "event_identity_verified": False,
    "publication_time_verified": False,
    "independent_origin_verified": False,
    "editorial_value_verified": False,
    "source_ready": False,
    "writer_authorized": False,
    "rank_authorized": False,
    "publication_authorized": False,
    "registry_adopted": False,
}
require = base.require


def checked(root, cohort, review, diagnostic):
    """Use byte-pinned manual review records and verified frozen metadata."""
    data = {}
    for name, pin in PINS.items():
        raw = (root / name).read_bytes()
        require(base.blob(raw) == pin, "desk evidence blob mismatch")
        data[name] = json.loads(raw)
    _, _, cases = prior.freeze(cohort)
    actual = prior.verify_output(review, cohort)
    headline.verify(diagnostic, cohort, review)
    require(actual["run_id"] == "52759051643", "parent cohort run mismatch")
    a, b = data["v6018.json"], data["v6019.json"]
    require((a["version"], b["version"]) == ("60.18", "60.19"), "desk version mismatch")
    for desk in (a, b):
        require(desk["source_ready_packets"] == 0 and all(
            desk[k] is False for k in ("writer_authorized", "rank_authorized", "publication_authorized", "registry_adopted")
        ), "historical review grants forbidden")
    require(tuple(c["case_id"] for c in a["cases"] + b["cases"]) == IDS, "desk case census")
    return cases, actual["cases"], a["cases"] + b["cases"]


def project(cases, observations, desk):
    by_case = {x["case_id"]: x for x in cases}
    by_obs = {x["case_id"]: x for x in observations}
    require(len(by_case) == len(cases) and len(by_obs) == len(observations), "duplicate parent case")
    require(tuple(x["case_id"] for x in desk) == IDS, "desk case scope")
    out = []
    for d in desk:
        cid = d["case_id"]
        c, o = by_case[cid], by_obs[cid]
        role, time_relation, evidence, next_review, expected = ANNOTATIONS[cid]
        require(c["url_hash"] == o["url_hash"] == d["url_hash"], "source ownership mismatch")
        require(c["route_id"] == o["route_id"], "source route mismatch")
        require(c["lane"] == o["lane"], "original lane mismatch")
        require(all(o[k] is False for k in prior.FLAGS), "parent promoted unexpectedly")
        actual = d.get("disposition") if cid in ("E2", "E4") else d.get("role")
        require(actual == expected, "desk judgment not recognized")
        if cid in ("E5", "E6", "E7"):
            require(d["route"] == c["route_id"], "desk route mismatch")
            require(d["desk_status"] == ("first_party_listing_only" if cid == "E5" else "article_read"), "desk evidence level mismatch")
        if cid == "E2":
            require(o["status"] == "metadata_review_candidate", "technical candidate changed")
        elif cid == "E4":
            require(o["status"] == "prior_context_review_reused" and c["reuse_prior"], "prior context mismatch")
        else:
            require(o["status"] == "held" and o["reason"] == "headline_unconfirmed", "prior hold changed")
        # Preserve original source lane and technical status; no replacement event key.
        # No category preference, importance rating or placement is computed.
        out.append(dict(case_id=cid, source_url_hash=c["url_hash"], route_id=c["route_id"],
                        original_lane=c["lane"], technical_status=o["status"],
                        editorial_role=role, temporal_relation=time_relation,
                        editorial_judgment="manual_candidate_only",
                        evidence_level=evidence, next_review=next_review,
                        evidence_scope="listing_no_body" if evidence == "listing_only" else "desk_not_runner_bound",
                        event_ledger_action="none", placement="unassigned",
                        **FLAGS))
    result=dict(version=VERSION, source_requests=0, model_calls=0,
                source_ready_packets=0, cases=out)
    validate(result, cases, observations, desk)
    return result


def validate(result, cases, observations, desk):
    """Validate exact advisory schema; forbid invented grants, event IDs or placement."""
    require(set(result) == {"version","source_requests","model_calls","source_ready_packets","cases"}, "unexpected root field")
    require(result["version"] == VERSION and all(type(result[k]) is int and result[k] == 0 for k in ("source_requests","model_calls","source_ready_packets")), "scope")
    require(tuple(x["case_id"] for x in result["cases"]) == IDS, "result case scope")
    by_case = {x["case_id"]: x for x in cases}
    by_obs = {x["case_id"]: x for x in observations}
    require(tuple(x["case_id"] for x in desk) == IDS, "desk case scope")
    for row, d in zip(result["cases"], desk):
        cid = row["case_id"]
        c, o = by_case[cid], by_obs[cid]
        role, time_relation, evidence, next_review, expected = ANNOTATIONS[cid]
        expected_row = dict(case_id=cid, source_url_hash=c["url_hash"], route_id=c["route_id"],
                            original_lane=c["lane"], technical_status=o["status"],
                            editorial_role=role, temporal_relation=time_relation,
                            editorial_judgment="manual_candidate_only", evidence_level=evidence,
                            next_review=next_review, evidence_scope="listing_no_body" if evidence=="listing_only" else "desk_not_runner_bound",
                            event_ledger_action="none", placement="unassigned", **FLAGS)
        require(row == expected_row and all(row[k] is False for k in FLAGS), "advisory contract mismatch")
        require(row["source_url_hash"] == d["url_hash"] == o["url_hash"], "advisory ownership mismatch")
        require((d.get("disposition") if cid in ("E2","E4") else d.get("role")) == expected, "desk role mismatch")


def summary(result):
    rows = result["cases"]
    return dict(version=VERSION, case_count=len(rows), source_requests=0, model_calls=0,
                roles=dict(collections.Counter(r["editorial_role"] for r in rows)),
                evidence_levels=dict(collections.Counter(r["evidence_level"] for r in rows)),
                next_reviews=dict(collections.Counter(r["next_review"] for r in rows)),
                technical_statuses=dict(collections.Counter(r["technical_status"] for r in rows)),
                event_ledger_entries_created=0, source_ready_packets=0, writer_grants=0,
                placement_assigned=0, publication_authorized=False,
                scope="manual annotations projected; not automated genre, identity, importance, or readiness evaluation")


def main():
    p=argparse.ArgumentParser()
    for k in ("desk","cohort","review","diagnostic"):
        p.add_argument("--"+k, type=Path, required=True)
    args=p.parse_args()
    result=project(*checked(args.desk,args.cohort,args.review,args.diagnostic))
    print(json.dumps(summary(result), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
