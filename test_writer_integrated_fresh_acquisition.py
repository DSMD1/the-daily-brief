"""V58.6.2 fresh paired source acquisition. Zero model requests.
Exact historical exclusions are not semantic novelty or publication authority.
"""
import argparse
import json
import unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import test_writer_fresh_fidelity_acquisition as prior

expansion, multi, old, acquisition = prior.expansion, prior.multi, prior.old, prior.acquisition
need, sha = prior.need, prior.sha
VERSION = "58.6.2"
AFTER = datetime.fromisoformat("2026-12-22T12:34:56.627348+00:00")
PINS = {
    "manifest.json": "1aaf6afe4397d841943df9f93248a6c63d2978445a1476f9a86becec24996db9",
    "candidate-plan.json": "2d68751b8e6e7254f2664180134f87c47dda2cfdde8f78faf2865ea354bed29a",
    "fresh-acquisition.json": "a5be5c052d20e1760a42a3bf8148d664c55641c088846b9945128e3d0851998f",
}
POLICY = prior.POLICY + (
    " V58.6.2 replaces the earlier time cutoff with the actual V58.5.1 snapshot "
    "and extends exact history through every observed V58.5.1 candidate. "
    "Review semantic novelty against all available previous event/source views; "
    "exact metadata/body exclusions alone do not establish novelty."
)


def extend_history(history, folder):
    files = {}
    for name, pin in PINS.items():
        raw = (Path(folder) / name).read_bytes()
        need(sha(raw) == pin, "V58.5.1 archive pin mismatch")
        files[name] = json.loads(raw)
    manifest, plan, acq = (files[n] for n in PINS)
    need(manifest["run_id"] == "51058723821" and
         manifest["acquisition_complete"] is True and
         manifest["publication_authorized"] is False and
         all(x["version"] == "58.5.1" for x in files.values()), "Historical run identity")
    need(all(manifest["files"][n]["sha256"] == PINS[n]
             for n in ("candidate-plan.json", "fresh-acquisition.json")), "Historical manifest bindings")
    need(datetime.fromisoformat(plan["collected_at"]) == AFTER and
         plan["snapshot_sha256"] == acq["snapshot_sha256"] and
         acq["candidate_plan_sha256"] == PINS["candidate-plan.json"] and
         acq["metrics"]["acquisition_complete"] is True and
         acq["metrics"]["gemini_api_requests"] == 0 and
         acq["metrics"]["publication_authorized"] is False, "Historical snapshot identity")
    members = [(g["group_id"], m["candidate_id"], m["article"])
               for g in plan["groups"] for m in g["members"]]
    rows = acq["rows"]
    need(len(members) == len(rows) == 20 and len({m[1] for m in members}) == 20 and
         members == [(r["group_id"], r["candidate_id"], r["article"]) for r in rows],
         "Historical candidate census")
    need(prior.pair_screen(plan["groups"], rows) == acq["metrics"]["fixed_pair_screens"],
         "Historical screen replay")
    added = []
    for r in rows:
        if r["status"] == "article":
            need(bool(r["text"]) and len(r["text"]) == r["characters"] and
                 sha(r["text"].encode()) == r["text_sha256"], "Historical body integrity")
        else:
            need(not r["text"] and r["text_sha256"] is None, "Failed source has no body")
        for url in sorted({r[k] for k in ("original_url", "resolved_url", "attempted_url") if r[k]}):
            added.append({"event": "V58.5.1/" + r["group_id"], "url": url,
                          "title": r["article"]["title"], "body_sha256": r["text_sha256"]})
    need(len(added) == 20 and sum(bool(r["body_sha256"]) for r in added) == 15,
         "Historical index census")
    return list(history) + added


def history_index(args):
    history = prior.history_index(args)
    need(len(history) == 62, "Prior history census")
    return extend_history(history, args.fresh_previous)


def frozen_plan(snapshot, history):
    rows = old.validate_snapshot(snapshot)
    need(datetime.fromisoformat(snapshot["collected_at"]) > AFTER, "Collection not newer than V58.5.1")
    filtered = {"collected_at": snapshot["collected_at"],
                "articles": [r for r in rows if datetime.fromisoformat(r["published_at"]) > AFTER]}
    if not filtered["articles"]:
        return [], {"direct_pool": 0, "prior_exact_metadata_excluded": 0,
                    "eligible_direct_pool": 0, "lexical_pair_count": 0, "group_count": 0}
    return multi.select(filtered, history)


def run(args):
    history = history_index(args)
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    old.write_json(out / "historical-source-index.json", {"version": VERSION,
        "history_scope": "82 source records, not all prior stories or semantic event identities",
        "rows": history, "publication_authorized": False})
    raw, snapshot, meta = old.collect_frozen(out)
    at = datetime.fromisoformat(snapshot["collected_at"])
    need(at > AFTER, "Collection not newer than V58.5.1")
    side, feeds, feed_calls = expansion.fetch_sidecar(at)
    old.write_json(out / "sidecar-feed-observations.json", {"rows": side, "feeds": feeds, "http_calls": feed_calls})
    expanded, added = expansion.merge(snapshot, side)
    old.write_json(out / "expanded-snapshot.json", expanded)
    groups, metrics = frozen_plan(expanded, history)
    plan = {"version": VERSION, **meta, "snapshot_sha256": sha(raw),
            "expanded_snapshot_sha256": sha((out / "expanded-snapshot.json").read_bytes()),
            "historical_index_sha256": sha((out / "historical-source-index.json").read_bytes()),
            "sampling_policy": POLICY, "history_cutoff": AFTER.isoformat(),
            "selection_metrics": metrics, "added_direct_urls": len(added),
            "prior_history_entries": len(history), "groups": groups, "strata": list(prior.STRATA),
            "event_identity_reviewed": False, "source_evidence_authorized": False, "publication_authorized": False}
    old.write_json(out / "candidate-plan.json", plan)
    def save(rows, calls, complete):
        screens = prior.pair_screen(groups, rows)
        s = multi.summary(plan, rows, calls, complete)
        s.update(version=VERSION, feed_http_calls=feed_calls, feed_http_ceiling=expansion.FEED_HTTP_LIMIT,
                 prior_history_entries=len(history), history_cutoff=AFTER.isoformat(),
                 sidecar_feed_status_counts=dict(Counter(f["status"] for f in feeds)),
                 fixed_pair_screens=screens, pending_editorial_pairs=sum(x["screen"]=="pending_review" for x in screens),
                 final_case_selection_complete=False, reference_ready=False, model_requests_authorized=False)
        old.write_json(out / "fresh-acquisition.json", {"version": VERSION,
            "snapshot_sha256": plan["snapshot_sha256"],
            "candidate_plan_sha256": sha((out / "candidate-plan.json").read_bytes()), "rows": rows, "metrics": s})
        old.write_json(out / "fresh-summary.json", s)
    old.acquire_plan(groups, [a for a in expanded["articles"] if old.direct(a)], history, acquisition.Budget(), save)
    print((out / "fresh-summary.json").read_text())


class Tests(unittest.TestCase):
    def fixture(self):
        s = multi.Tests().snapshot()
        s["collected_at"] = "2026-12-23T12:00:00+00:00"
        for a in s["articles"]: a["published_at"] = "2026-12-23T10:00:00+00:00"
        return s

    def test_fresh(self): self.assertEqual(len(frozen_plan(self.fixture(), [])[0]), 1)
    def test_collection_cutoff(self):
        s = self.fixture(); s["collected_at"] = AFTER.isoformat()
        with self.assertRaises(ValueError): frozen_plan(s, [])
    def test_publication_cutoff(self):
        s = self.fixture()
        for a in s["articles"]: a["published_at"] = AFTER.isoformat()
        self.assertEqual(frozen_plan(s, [])[0], [])
    def test_history_metadata(self):
        s = self.fixture(); a = s["articles"][0]
        g,m = frozen_plan(s,[{"event":"V58.5.1/M04","url":a["url"],"title":"","body_sha256":None}])
        self.assertEqual(m["prior_exact_metadata_excluded"],1)
        self.assertNotIn(a["url"],[x["article"]["url"] for y in g for x in y["members"]])
    def test_history_title(self):
        s = self.fixture(); a = s["articles"][0]
        _,m = frozen_plan(s,[{"event":"V58.5.1/M04","url":"","title":a["title"],"body_sha256":None}])
        self.assertEqual(m["prior_exact_metadata_excluded"],1)
    def test_history_body_hold(self):
        g,r = prior.Tests().pair()
        r[0]["historical_exact_match_signals"] = [{"event":"V58.5.1/M04","signals":["exact_body_hash"]}]
        self.assertEqual(prior.pair_screen(g,r)[0]["screen"],"held")
    def test_deterministic(self):
        s=self.fixture(); a=frozen_plan(s,[]); s["articles"].reverse()
        self.assertEqual(a,frozen_plan(s,[]))
    def test_history_pin_failure(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            for n in PINS: (Path(t)/n).write_text("{}")
            with self.assertRaises(ValueError): extend_history([],t)
    def test_prior_history_census(self):
        with patch.object(prior,"history_index",return_value=[]):
            with self.assertRaises(ValueError): history_index(None)
    def test_semantic_overlap_hold(self):
        s,r=prior.Tests().reviewed(); r[0]["novel_event"]=False; r[1]["novel_event"]=False
        self.assertEqual(prior.choose_reviewed(s,r)["status"],"held_insufficient_cases")
    def test_invalid_pair_no_substitution(self):
        g,r=prior.Tests().pair(); r[1]["status"]="HTTP403"
        self.assertEqual(prior.pair_screen(g,r)[0]["screen"],"held")
    def test_no_second_stratum_hold(self):
        s,r=prior.Tests().reviewed()
        for x in r: x["strata"]=[prior.STRATA[0]]
        self.assertEqual(prior.choose_reviewed(s,r)["selected"],[])


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--preflight",action="store_true")
    p.add_argument("--collection-version",choices=("58.6.2","58.6.2b"),default=VERSION,
                   help="Separate immutable collection archive; sampling policy unchanged")
    for n in ("history","previous","latest","expanded-previous","fresh-previous","output"): p.add_argument("--"+n)
    args=p.parse_args()
    VERSION=args.collection_version
    if args.self_test: unittest.main(argv=[__file__])
    elif args.preflight: print("Pinned historical source records:",len(history_index(args)),"; no API")
    else: run(args)
