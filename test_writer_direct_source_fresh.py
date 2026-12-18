"""V58.4.2 fresh ordinary collection and bounded diagnostic acquisition.

No Gemini calls, no editorial/source authorization, no live comparison.
Freeze candidate order before body access; failed candidates are never replaced.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import collect_news_v2 as collector
import extract_article as ex
import test_source_locator as locator
import test_writer_fresh_acquisition as acquisition

VERSION = "58.4.2"
AFTER = datetime.fromisoformat("2026-12-18T10:49:46+00:00")
MAX_GROUPS = 12
MULTI_TARGET = 8
PER_GROUP = 3
FLOOR = .12
HTTP_LIMIT = 128
HISTORY_PIN = "82deaa490dbad074c757c9f102b412d42f6823bd0def723aa632b55ec46851af"
POLICY = "v5842 metadata diagnostic: SHA256 URL anchor order; up to 8 lexical multi and 4 no-neighbor groups, interleaved 2:1; fill short stratum by remaining frozen order; max 3 distinct publisher members, direct first then similarity/hash; no replacement"

def need(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)

def direct(a):
    return ex.allowed(a["url"]) and not ex.google_url(a["url"])

def key(a):
    return sha(a["url"].encode())

def validate_snapshot(snapshot):
    need(set(snapshot) == {"collected_at", "articles"}, "Snapshot shape")
    at = datetime.fromisoformat(snapshot["collected_at"])
    need(at.tzinfo is not None and at > AFTER, "Not a fresh collected snapshot")
    rows = snapshot["articles"]
    need(isinstance(rows, list) and rows, "Empty snapshot")
    seen = set()
    for a in rows:
        need(all(isinstance(a.get(k), str) for k in ("category", "source", "title", "url", "published_at", "summary")),
             "Invalid article metadata")
        need(bool(a["title"].strip()) and a["url"].startswith(("https://", "http://")), "Invalid article identity")
        u = collector.url_key(a["url"])
        need(u not in seen, "Duplicate URL")
        seen.add(u)
        pub = datetime.fromisoformat(a["published_at"])
        need(pub.tzinfo is not None and at-timedelta(hours=36) <= pub <= at+timedelta(hours=1), "Outside collector window")
    return rows

def select(snapshot):
    rows = validate_snapshot(snapshot)
    # Full candidate pool is frozen metadata; lexical similarity is only a
    # retrieval hint, not event identity or source independence.
    candidates = [a for a in rows if direct(a) or ex.google_url(a["url"])]
    ranked = []
    for a in sorted((a for a in rows if direct(a)), key=key):
        opts = []
        for b in candidates:
            if a["url"] == b["url"] or locator.same_publisher(a["source"], b["source"]):
                continue
            score = locator.similarity(a["title"], b["title"])
            if score >= FLOOR:
                opts.append((not direct(b), -score, key(b), b))
        opts.sort(key=lambda x:x[:3])
        ranked.append((a, opts))
    groups, used = [], set()
    def append(entry, target):
        a, opts = entry
        if a["url"] in used:
            return False
        members = [(a, None)]
        pubs = {locator.pub(a["source"])}
        for _, neg, _, b in opts:
            if b["url"] in used or locator.pub(b["source"]) in pubs:
                continue
            members.append((b, -neg)); pubs.add(locator.pub(b["source"]))
            if len(members) == PER_GROUP:
                break
        if target == "multi" and len(members) == 1:
            return False
        if target == "no_neighbor" and opts:
            return False
        gid = f"N{len(groups)+1:02d}"
        g = {"group_id":gid, "sampling_stratum":target, "event_identity_reviewed":False,
             "members":[]}
        for i, (b, score) in enumerate(members, 1):
            used.add(b["url"])
            g["members"].append({"candidate_id":f"{gid}-S{i}", "article":b, "title_similarity":score,
                                 "role":"anchor" if i==1 else "retrieval_candidate"})
        groups.append(g)
        return True
    for target in ["multi", "multi", "no_neighbor"] * (MULTI_TARGET//2):
        for entry in ranked:
            if append(entry,target):
                break
    for entry in ranked:
        if len(groups) >= MAX_GROUPS:
            break
        append(entry,"fill")
    need(len(groups)<=MAX_GROUPS and len(used)==sum(len(g["members"]) for g in groups),"Selection census")
    return groups

def old_index(path):
    raw = Path(path).read_bytes()
    need(sha(raw)==HISTORY_PIN, "Historical pin mismatch")
    d=json.loads(raw)
    need(d["version"]=="58.2.31c" and d["publication_authorized"] is False, "Historical snapshot identity")
    return [{"event":t["event"],"url":s["url"],"title":s["title"],"body_sha256":s["body_sha256"]}
            for t in d["tasks"] for s in t["sources"]]

def collect_frozen(out):
    # Execute unmodified V2 collector in isolated working directory. Capture
    # feed failures privately, never print the raw RSS titles/URLs publicly.
    cwd = Path.cwd()
    try:
        os.chdir(out)
        with Path("collector.log").open("w",encoding="utf-8") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            collector.collect()
    finally:
        os.chdir(cwd)
    raw = (out/"raw_news.json").read_bytes()
    d=json.loads(raw); validate_snapshot(d)
    log=(out/"collector.log").read_text(encoding="utf-8")
    totals=re.findall(r"^Total: (\d+) articles; (\d+) failed feeds$",log,re.M)
    need(len(totals)==1 and int(totals[0][0])==len(d["articles"]), "Collector census mismatch")
    failed=int(totals[0][1])
    need(0<=failed<=len(collector.FEEDS),"Feed failure census")
    return raw,d,{"feed_attempts":len(collector.FEEDS),"failed_feeds":failed,
                  "snapshot_count":len(d["articles"]),"collected_at":d["collected_at"]}

def missing(c,history):
    a=c["article"]
    return {"candidate_id":c["candidate_id"],"article":a,"original_url":a["url"],
            "attempted_url":"","resolved_url":"","route":"not_attempted",
            "status":"network_budget_exhausted","text":"","text_sha256":None,"characters":0,
            "method":"","suitability":"pending_source_and_editorial_review",
            "historical_exact_match_signals":acquisition.overlap(a,"",None,history),
            "historical_semantic_overlap_reviewed":False,"source_evidence_authorized":False,
            "publication_authorized":False}

def acquire_plan(groups,index,history,budget,save,acquire=acquisition.acquire):
    rows=[]
    save(rows,budget.calls,False)
    ex.robots.cache_clear();ex.resolve_google.cache_clear()
    with patch.object(ex,"fetch_once",budget.fetch):
        for g in groups:
            for c in g["members"]:
                r=missing(c,history) if budget.calls>=HTTP_LIMIT else acquire(c,index,history)
                need(r["candidate_id"]==c["candidate_id"] and r["article"]==c["article"],"Acquisition identity changed")
                need(r["publication_authorized"] is False and r["source_evidence_authorized"] is False,"Unexpected authority")
                if r["status"]=="article":
                    need(r["characters"]==len(r["text"]) and sha(r["text"].encode())==r["text_sha256"],"Body integrity")
                    need(0<r["characters"]<=ex.MAX_ARTICLE_CHARS,"Body length")
                else:
                    need(not r["text"] and r["text_sha256"] is None,"Failure not evidence")
                r["group_id"]=g["group_id"]
                r["complete_body_verified"]=False
                r["possible_truncation_hold"]=bool(r.get("at_extractor_cap") or r["characters"]>=ex.MAX_ARTICLE_CHARS)
                rows.append(r);save(rows,budget.calls,False)
    need(len(rows)==sum(len(g["members"]) for g in groups) and budget.calls<=HTTP_LIMIT,"Acquisition census")
    save(rows,budget.calls,True)
    return rows

def public(plan,rows,calls,complete):
    groups=[]
    for g in plan["groups"]:
        subset=[r for r in rows if r["group_id"]==g["group_id"]]
        groups.append({"group_id":g["group_id"],"stratum":g["sampling_stratum"],"planned":len(g["members"]),
                       "observed":len(subset),"bodies":sum(r["status"]=="article" for r in subset),
                       "possible_truncation":sum(r["possible_truncation_hold"] for r in subset),
                       "historical_exact_signal":sum(bool(r["historical_exact_match_signals"]) for r in subset)})
    return {"version":VERSION,"snapshot_sha256":plan["snapshot_sha256"],"collected_at":plan["collected_at"],
            "snapshot_count":plan["snapshot_count"],"feed_attempts":plan["feed_attempts"],"failed_feeds":plan["failed_feeds"],
            "group_count":len(groups),"planned_candidates":sum(g["planned"] for g in groups),
            "observed_candidates":len(rows),"status_counts":dict(Counter(r["status"] for r in rows)),
            "groups":groups,"http_fetch_calls":calls,"http_fetch_ceiling":HTTP_LIMIT,
            "gemini_api_requests":0,"acquisition_complete":complete,"fresh_evaluation_complete":False,
            "publication_authorized":False,"source_evidence_authorized":False}

def run(args):
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    history=old_index(args.history)
    raw,snapshot,meta=collect_frozen(out)
    groups=select(snapshot)
    plan={"version":VERSION,"snapshot_sha256":sha(raw),**meta,"sampling_policy":POLICY,
          "historical_overlap_scope":"nine source entries from V58.2.31c only; exact signals are not semantic event review",
          "groups":groups,"event_identity_reviewed":False,"source_evidence_authorized":False,"publication_authorized":False}
    write_json(out/"candidate-plan.json",plan)
    # Freeze plan before acquisition. Existing extractor, allowlist/robots/
    # public-body rules, and old bounded acquisition helper, no new search.
    def save(rows,calls,complete):
        write_json(out/"fresh-acquisition.json",{"version":VERSION,"snapshot_sha256":plan["snapshot_sha256"],
                   "candidate_plan_sha256":sha((out/"candidate-plan.json").read_bytes()),"rows":rows,
                   "metrics":public(plan,rows,calls,complete)})
        write_json(out/"fresh-summary.json",public(plan,rows,calls,complete))
    need(acquisition.HTTP_LIMIT==HTTP_LIMIT,"Acquisition budget drift")
    budget=acquisition.Budget()
    idx=[a for a in snapshot["articles"] if direct(a)]
    acquire_plan(groups,idx,history,budget,save)
    print((out/"fresh-summary.json").read_text())
    # Less than 8 groups is a research coverage limitation, not a reason to
    # rerun/replenish this frozen pool. The owner reviews before later live work.

class Tests(unittest.TestCase):
    def fixture(self):
        def r(i,p,title):
            return {"category":"world","source":p,"title":title,"url":f"https://bbc.co.uk/news/{i}",
                    "published_at":"2026-12-18T10:00:00+00:00","summary":""}
        return {"collected_at":"2026-12-18T11:00:00+00:00","articles":[r(1,"BBC","Harbor bridge opening announced"),
                 r(2,"CNA","Harbor bridge opening delayed"),r(3,"Reuters","Harbor bridge traffic"),
                 r(4,"AP","Unrelated music album"),r(5,"NPR","Fresh astronomy discovery")]}
    def test_deterministic_order(self):
        d=self.fixture();a=select(d);d["articles"].reverse();self.assertEqual(a,select(d))
    def test_census(self):
        g=select(self.fixture());u=[m["article"]["url"] for x in g for m in x["members"]]
        self.assertEqual(len(u),len(set(u)));self.assertLessEqual(len(g),MAX_GROUPS)
        self.assertTrue(all(len(x["members"])<=PER_GROUP for x in g))
    def test_distinct_publishers(self):
        for g in select(self.fixture()):
            p=[locator.pub(m["article"]["source"]) for m in g["members"]];self.assertEqual(len(p),len(set(p)))
    def test_strata(self):
        g=select(self.fixture());self.assertIn("multi",[x["sampling_stratum"] for x in g]);self.assertIn("no_neighbor",[x["sampling_stratum"] for x in g])
    def test_old_rejected(self):
        d=self.fixture();d["collected_at"]="2026-12-18T10:00:00+00:00"
        with self.assertRaises(ValueError):select(d)
    def test_duplicate_rejected(self):
        d=self.fixture();d["articles"].append(d["articles"][0])
        with self.assertRaises(ValueError):select(d)
    def test_no_direct_is_empty(self):
        d=self.fixture()
        for i,a in enumerate(d["articles"]):a["url"]=f"https://news.google.com/rss/articles/{i}"
        self.assertEqual(select(d),[])
    def test_budget_hold_census_and_no_substitution(self):
        groups=select(self.fixture());budget=acquisition.Budget();budget.calls=HTTP_LIMIT
        rows=acquire_plan(groups,[],[],budget,lambda *args:None,lambda *a:self.fail("network"))
        self.assertEqual([r["candidate_id"] for r in rows],[c["candidate_id"] for g in groups for c in g["members"]])
        self.assertTrue(all(r["status"]=="network_budget_exhausted" for r in rows))
    def test_public_summary_no_source_text(self):
        plan={"groups":select(self.fixture()),"snapshot_sha256":"x","collected_at":"x","snapshot_count":5,"feed_attempts":1,"failed_feeds":0}
        s=public(plan,[],0,False);self.assertNotIn("Harbor",json.dumps(s));self.assertNotIn("https://",json.dumps(s))
        self.assertFalse(s["publication_authorized"])
    def test_cap_remains_held(self):
        groups=select(self.fixture());b=acquisition.Budget()
        def fake(c,*args):
            r=missing(c,[]);body="x"*ex.MAX_ARTICLE_CHARS
            r.update(status="article",text=body,text_sha256=sha(body.encode()),characters=len(body));return r
        rows=acquire_plan(groups,[],[],b,lambda *args:None,fake)
        self.assertTrue(all(r["possible_truncation_hold"] and not r["complete_body_verified"] for r in rows))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--history");p.add_argument("--output")
    args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:run(args)
