"""V58.5.1: bounded fresh diagnostic acquisition; zero model requests.

Retrieval order is frozen before extraction. Editorial eligibility, scope,
provenance and source-based reference remain a separate pre-generation step.
"""
import argparse
import json
import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path

import test_writer_source_expansion as expansion
import test_writer_multisource_fresh as multi
import test_writer_direct_source_fresh as old
import test_writer_fresh_acquisition as acquisition

VERSION = "58.5.1"
AFTER = datetime.fromisoformat("2026-12-19T04:16:42.777751+00:00")
PINS = {
    "candidate-plan.json": "1392f50d8832868d2ab7a7cb4937660c6c74114eda71adc5b63c7ac79f6c139a",
    "fresh-acquisition.json": "05f8e929df3f6dd6dde885466801520cf600d8594c5cc2fac0febef000a8449f",
}
STRATA = ("attribution_or_competing_positions", "timing_status_or_scope")
POLICY = (
    "Use V58.4.5 direct expanded pool and V58.4.4 deterministic lexical rank; "
    "metadata publication and collection strictly after prior V58.4.5 snapshot. "
    "Freeze up to 12 groups before extraction, up to 3 candidates each; S1/S2 fixed pair; "
    "S3 diagnostic only, no replacement. Exclude prior exact URL/title and hold body matches; "
    "analyst reviews frozen rank, semantic novelty, same event, public complete body, distinct "
    "provenance, scope and reader questions before any model output. First eligible group for "
    "attribution/competing positions, then first different eligible event for timing/status/scope. "
    "If either unavailable hold experiment; no further automatic collection or model calls."
)
need, sha = old.need, old.sha

def history_index(args):
    history = expansion.history_index(args)
    files = {}
    for name, pin in PINS.items():
        raw = (Path(args.expanded_previous) / name).read_bytes()
        need(sha(raw) == pin, "V58.4.5 archive pin mismatch")
        files[name] = json.loads(raw)
    plan, acq = (files[k] for k in PINS)
    need(plan["version"] == acq["version"] == "58.4.5" and
         datetime.fromisoformat(plan["collected_at"]) == AFTER and
         plan["snapshot_sha256"] == acq["snapshot_sha256"] and
         acq["candidate_plan_sha256"] == PINS["candidate-plan.json"] and
         acq["metrics"]["acquisition_complete"] is True, "Historical source identity")
    members = {m["candidate_id"]: m["article"] for g in plan["groups"] for m in g["members"]}
    need(len(members) == len(acq["rows"]) == 21, "Historical census")
    need(set(members) == {r["candidate_id"] for r in acq["rows"]}, "Historical IDs")
    for r in acq["rows"]:
        need(members[r["candidate_id"]] == r["article"], "Historical metadata")
        if r["text_sha256"]:
            need(sha(r["text"].encode()) == r["text_sha256"], "Historical body")
        for url in sorted({r[k] for k in ("original_url", "resolved_url", "attempted_url") if r[k]}):
            history.append({"event": "V58.4.5/" + r["group_id"], "url": url,
                            "title": r["article"]["title"], "body_sha256": r["text_sha256"]})
    return history

def fresh_pool(snapshot):
    rows = old.validate_snapshot(snapshot)
    need(datetime.fromisoformat(snapshot["collected_at"]) > AFTER, "Collection not newer")
    return {"collected_at": snapshot["collected_at"],
            "articles": [r for r in rows if datetime.fromisoformat(r["published_at"]) > AFTER]}

def frozen_plan(snapshot, history):
    filtered = fresh_pool(snapshot)
    if not filtered["articles"]:
        return [], {"direct_pool": 0, "prior_exact_metadata_excluded": 0,
                    "eligible_direct_pool": 0, "lexical_pair_count": 0, "group_count": 0}
    return multi.select(filtered, history)

def pair_screen(groups, rows):
    by = {r["candidate_id"]: r for r in rows}
    result = []
    need(len(by) == len(rows), "Duplicate observation")
    for g in groups:
        ids = [m["candidate_id"] for m in g["members"]][:2]
        need(len(ids) == 2, "Nonpair")
        observed = [by.get(i) for i in ids]
        reasons = []
        if any(r is None for r in observed): reasons.append("pending")
        else:
            if any(r["status"] != "article" for r in observed): reasons.append("body_unavailable")
            if any(r["possible_truncation_hold"] for r in observed): reasons.append("possible_truncation")
            if any(r["historical_exact_match_signals"] for r in observed): reasons.append("historical_exact_match")
            if all(r["status"] == "article" for r in observed):
                if any(not old.ex.allowed(r["resolved_url"]) or
                       multi.outlet(r["resolved_url"]) != multi.outlet(r["article"]["url"]) for r in observed):
                    reasons.append("outlet_drift")
                if observed[0]["text_sha256"] == observed[1]["text_sha256"]:
                    reasons.append("duplicate_body")
        result.append({"group_id": g["group_id"], "fixed_pair": ids,
                       "screen": "pending_review" if not reasons else "held", "reasons": reasons})
    return result

def choose_reviewed(screen, reviews):
    """Deterministic selection from external analyst review, NEVER an automated semantic test."""
    pending = [x["group_id"] for x in screen if x["screen"] == "pending_review"]
    need([r["group_id"] for r in reviews] == pending, "Review all eligible screen groups in order")
    required = ("same_event", "novel_event", "complete_scope", "distinct_provenance", "reference_ready")
    for r in reviews:
        need(all(type(r[k]) is bool for k in required), "Review flags")
        need(isinstance(r["strata"], list) and set(r["strata"]) <= set(STRATA), "Strata")
        need(isinstance(r["event_key"], str) and r["event_key"].strip(), "Event identity")
    selected = []
    for stratum in STRATA:
        choice = next((r for r in reviews if all(r[k] for k in required)
                      and stratum in r["strata"] and r["event_key"] not in {x["event_key"] for x in selected}), None)
        if choice is None:
            return {"status": "held_insufficient_cases", "selected": [], "publication_authorized": False}
        selected.append({"group_id": choice["group_id"], "event_key": choice["event_key"], "stratum": stratum})
    return {"status": "candidate_pair_selected", "selected": selected, "publication_authorized": False}

def run(args):
    history = history_index(args)
    out = Path(args.output).resolve(); out.mkdir(parents=True, exist_ok=False)
    raw, snapshot, meta = old.collect_frozen(out)
    at = datetime.fromisoformat(snapshot["collected_at"])
    need(at > AFTER, "Collection not newer")
    side, feeds, feed_calls = expansion.fetch_sidecar(at)
    old.write_json(out / "sidecar-feed-observations.json", {"rows": side, "feeds": feeds, "http_calls": feed_calls})
    expanded, added = expansion.merge(snapshot, side)
    old.write_json(out / "expanded-snapshot.json", expanded)
    groups, metrics = frozen_plan(expanded, history)
    plan = {"version": VERSION, **meta, "snapshot_sha256": sha(raw),
            "expanded_snapshot_sha256": sha((out / "expanded-snapshot.json").read_bytes()),
            "sampling_policy": POLICY, "selection_metrics": metrics, "added_direct_urls": len(added),
            "prior_history_entries": len(history), "groups": groups, "strata": list(STRATA),
            "event_identity_reviewed": False, "source_evidence_authorized": False, "publication_authorized": False}
    old.write_json(out / "candidate-plan.json", plan)
    def save(rows, calls, complete):
        screens = pair_screen(groups, rows)
        s = multi.summary(plan, rows, calls, complete)
        s.update(version=VERSION, feed_http_calls=feed_calls, feed_http_ceiling=expansion.FEED_HTTP_LIMIT,
                 sidecar_feed_status_counts=dict(Counter(f["status"] for f in feeds)),
                 fixed_pair_screens=screens, pending_editorial_pairs=sum(x["screen"]=="pending_review" for x in screens),
                 final_case_selection_complete=False, reference_ready=False, model_requests_authorized=False)
        old.write_json(out / "fresh-acquisition.json", {"version": VERSION, "snapshot_sha256": plan["snapshot_sha256"],
            "candidate_plan_sha256": sha((out / "candidate-plan.json").read_bytes()), "rows": rows, "metrics": s})
        old.write_json(out / "fresh-summary.json", s)
    old.acquire_plan(groups, [a for a in expanded["articles"] if old.direct(a)], history, acquisition.Budget(), save)
    print((out / "fresh-summary.json").read_text())

class Tests(unittest.TestCase):
    def fixture(self):
        s = multi.Tests().snapshot()
        s["collected_at"] = "2026-12-22T12:00:00+00:00"
        for r in s["articles"]: r["published_at"] = "2026-12-22T10:00:00+00:00"
        return s
    def test_fresh(self): self.assertEqual(len(frozen_plan(self.fixture(), [])[0]), 1)
    def test_cutoff(self):
        s = multi.Tests().snapshot()
        with self.assertRaises(ValueError): frozen_plan(s, [])
    def test_old_publication(self):
        s = self.fixture(); s["collected_at"] = "2026-12-19T06:00:00+00:00"
        for r in s["articles"]: r["published_at"] = "2026-12-19T04:00:00+00:00"
        self.assertEqual(frozen_plan(s, [])[0], [])
    def test_deterministic(self):
        s = self.fixture(); a = frozen_plan(s, []); s["articles"].reverse(); self.assertEqual(a, frozen_plan(s, []))
    def test_old_url_excludes(self):
        s = self.fixture(); a = s["articles"][0]
        g,m = frozen_plan(s,[{"event":"old","url":a["url"],"title":"","body_sha256":None}])
        self.assertEqual(m["prior_exact_metadata_excluded"],1)
        self.assertNotIn(a["url"],[x["article"]["url"] for r in g for x in r["members"]])
    def pair(self):
        gs,_ = frozen_plan(self.fixture(), [])
        rows = [{"candidate_id":m["candidate_id"],"article":m["article"],"status":"article",
                 "possible_truncation_hold":False,"historical_exact_match_signals":[],
                 "resolved_url":m["article"]["url"],"text_sha256":str(i)} for i,m in enumerate(gs[0]["members"])]
        return gs,rows
    def test_screen(self):
        g,r=self.pair(); self.assertEqual(pair_screen(g,r)[0]["screen"],"pending_review")
    def test_no_substitution(self):
        g,r=self.pair(); r[1]["status"]="HTTP403"; self.assertEqual(pair_screen(g,r)[0]["screen"],"held")
    def test_body_history(self):
        g,r=self.pair();r[0]["historical_exact_match_signals"]=[{"event":"old"}];self.assertIn("historical_exact_match",pair_screen(g,r)[0]["reasons"])
    def test_duplicate_body(self):
        g,r=self.pair();r[1]["text_sha256"]=r[0]["text_sha256"];self.assertIn("duplicate_body",pair_screen(g,r)[0]["reasons"])
    def test_truncation(self):
        g,r=self.pair();r[0]["possible_truncation_hold"]=True;self.assertIn("possible_truncation",pair_screen(g,r)[0]["reasons"])
    def test_outlet(self):
        g,r=self.pair();r[0]["resolved_url"]="https://bbc.com/news/123" if multi.outlet(r[0]["article"]["url"])!="bbc" else "https://reuters.com/news/123";self.assertIn("outlet_drift",pair_screen(g,r)[0]["reasons"])
    def test_pending(self):
        g,r=self.pair();self.assertIn("pending",pair_screen(g,[])[0]["reasons"])
    def reviewed(self):
        screens=[{"group_id":str(i),"screen":"pending_review"} for i in range(3)]
        reviews=[dict(group_id=str(i),event_key=str(i),same_event=True,novel_event=True,complete_scope=True,
                      distinct_provenance=True,reference_ready=True,strata=list(STRATA)) for i in range(3)]
        return screens,reviews
    def test_first_eligible(self):
        s,r=self.reviewed(); self.assertEqual([x["group_id"] for x in choose_reviewed(s,r)["selected"]],["0","1"])
    def test_semantic_overlap_held(self):
        s,r=self.reviewed();r[0]["novel_event"]=False;r[1]["reference_ready"]=False
        self.assertEqual(choose_reviewed(s,r)["status"],"held_insufficient_cases")
    def test_distinct_events(self):
        s,r=self.reviewed();r[1]["event_key"]="0"
        self.assertEqual([x["group_id"] for x in choose_reviewed(s,r)["selected"]],["0","2"])
    def test_missing_review(self):
        s,r=self.reviewed()
        with self.assertRaises(ValueError):choose_reviewed(s,r[1:])
    def test_no_second_stratum(self):
        s,r=self.reviewed()
        for x in r:x["strata"]=[STRATA[0]]
        self.assertEqual(choose_reviewed(s,r)["selected"],[])

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    for n in ("history","previous","latest","expanded-previous","output"):p.add_argument("--"+n)
    args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    elif args.preflight:
        print("Pinned historical source records:",len(history_index(args)),"; no API")
    else:run(args)
