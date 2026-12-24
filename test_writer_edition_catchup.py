"""V58.11.2 shadow-only separation of edition, placement and catch-up authority.
Never writes legacy snapshots/editions or calls AI. Synthetic approvals are fixtures,
not real editorial clearance. Actual archived draft outcomes remain held.
"""
import argparse
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import partial_publish as legacy_partial
import test_writer_editorial_boundary as boundary

VERSION="58.11.2"
PREVIOUS_RUN="51633034083"
PREVIOUS_PIN="6a7b19427c898cd29a13971ca6b231e4e29f02807946310d2c744f3117fafdd1"
LEGACY_BLOBS={"edit_news_v2.py":"39957e7fb08a4f8f199713d627819dad71d9927a",
              "partial_publish.py":"c6dafeed2b7b61c8cff7f8a12386b189d754c68c"}
NEED,SHA,CANON,strict_json=boundary.NEED,boundary.SHA,boundary.CANON,boundary.strict_json
ORIGIN="synthetic_editorial_decision_fixture"
PLACEMENTS={"essential","recommended","worth_knowing","category_only"}


def day(s):
    NEED(isinstance(s,str),"Date type")
    d=date.fromisoformat(s)
    NEED(d.isoformat()==s,"Exact calendar date")
    return d


def valid_days(n):
    return type(n) is int and 1<=n<=30


def identity(article):
    NEED(set(article)=={"event","edition_date","content_sha256","content_status","original_outcome","writer_relevance_present",
                       "writer_relevance_raw","metadata_origin"},"Article shape")
    NEED(isinstance(article["event"],str) and article["event"].strip() and
         isinstance(article["content_sha256"],str) and len(article["content_sha256"])==64 and
         all(c in "0123456789abcdef" for c in article["content_sha256"]),"Article identity")
    day(article["edition_date"])
    NEED(article["content_status"] in ("content_candidate","diagnostic_only_metadata_hold","held_invalid_content","brief_pending") and
         article["original_outcome"] in ("structurally_accepted","invalid_response","fixture_content_valid","brief_pending") and
         type(article["writer_relevance_present"]) is bool and
         article["metadata_origin"] in ("writer","missing","legacy_fallback","fixture"),"Article status")
    NEED(article["writer_relevance_present"] or article["writer_relevance_raw"] is None,"Missing metadata inconsistency")
    # Bind exact content, status, date and unmodified metadata; no stale decision can cross this boundary.
    return SHA(CANON(article))


def decision_matches(article,d,kind):
    if not isinstance(d,dict):return False
    common={"origin","kind","article_sha256","reason"}
    fields=common|({"source","accuracy","editorial","placement","rank"} if kind=="edition" else {"decision","days"})
    return (set(d)==fields and d["origin"]==ORIGIN and d["kind"]==kind and
            d["article_sha256"]==identity(article) and isinstance(d["reason"],str) and bool(d["reason"].strip()))


def shadow(article,edition_decision=None,catchup_decision=None,as_of=None,read=None):
    key=identity(article);raw=article["writer_relevance_raw"]
    current=day(as_of or article["edition_date"]);original_day=day(article["edition_date"])
    NEED(current>=original_day and (read is None or type(read) is bool),"Reader/date input")
    # No implicit promotion of a rejected draft or a pending brief. A future approved
    # metadata-only candidate must first be independently cleared under a real contract.
    # This experiment recognizes only structurally accepted content or synthetic valid content.
    content_ready=(article["content_status"]=="content_candidate" and
                   article["original_outcome"] in ("structurally_accepted","fixture_content_valid"))
    base={"event":article["event"],"article_sha256":key,"edition_date":article["edition_date"],
          "original_outcome":article["original_outcome"],"writer_relevance_present":article["writer_relevance_present"],
          "writer_relevance_raw":copy.deepcopy(raw),"metadata_origin":article["metadata_origin"],
          "writer_metadata_status":("missing" if not article["writer_relevance_present"] else
                                    "legacy_unapproved" if article["metadata_origin"]=="legacy_fallback" else
                                    "proposed_in_range" if valid_days(raw) else "held_invalid"),
          "edition_status":"held_content" if not content_ready else "held_authority",
          "placement":None,"editorial_rank":None,"catchup_status":"held_edition",
          "effective_relevance_days":None,"historical_retention":"not_in_shadow_edition",
          "publication_authorized":False,"shadow_only":True}
    if not content_ready or not decision_matches(article,edition_decision,"edition"):return base
    # The only decision authority presently implemented is synthetic. Never let it clear a real original.
    if article["original_outcome"]!="fixture_content_valid" or article["metadata_origin"]!="fixture":return base
    d=edition_decision
    if not all(d[k]=="approved" for k in ("source","accuracy","editorial")):return base
    if d["placement"] not in PLACEMENTS or type(d["rank"]) is not int or d["rank"]<1:return base
    base.update(edition_status="eligible_in_shadow",placement=d["placement"],editorial_rank=d["rank"],
                catchup_status="held_metadata_authority",historical_retention="retain_in_dated_shadow_edition")
    # Catch-up authority is optional and cannot alter dated edition or placement.
    if not decision_matches(article,catchup_decision,"catchup"):return base
    c=catchup_decision
    if c["decision"]=="hold" and c["days"] is None:return base
    if c["decision"]!="approve" or not valid_days(c["days"]):return base
    days=c["days"];elapsed=(current-original_day).days
    base["effective_relevance_days"]=days
    # Window is a controlled trial convention: elapsed days 1..N inclusive.
    # Never treat expiration as archive deletion or evidence of low significance.
    if elapsed==0:status="current_edition"
    elif read is True:status="already_read"
    elif read is None:status="held_reader_status_unknown"
    elif elapsed<=days:status="candidate_unread_within_window"
    else:status="outside_estimate_reassess_if_significant"
    base["catchup_status"]=status
    return base


def shadow_edition(rows):
    NEED(isinstance(rows,list) and len({r["event"] for r in rows})==len(rows),"Unique edition events")
    NEED(len({r["edition_date"] for r in rows})<=1,"Single dated edition")
    eligible=[r for r in rows if r["edition_status"]=="eligible_in_shadow"]
    NEED(len({r["editorial_rank"] for r in eligible})==len(eligible),"Unique explicit editorial ranks")
    eligible.sort(key=lambda r:r["editorial_rank"])
    essentials=[r["event"] for r in eligible if r["placement"]=="essential"]
    NEED(len(essentials)<=10,"Essential limit; never fill from other tiers")
    return {"edition_date":rows[0]["edition_date"] if rows else None,
            "dated_edition_ids":[r["event"] for r in eligible],"essential_ids":essentials,
            "catchup_candidate_ids":[r["event"] for r in eligible if r["catchup_status"]=="candidate_unread_within_window"],
            "reassessment_ids":[r["event"] for r in eligible if r["catchup_status"]=="outside_estimate_reassess_if_significant"],
            "held_ids":[r["event"] for r in rows if r["edition_status"]!="eligible_in_shadow"],
            "publication_authorized":False,"shadow_only":True}


def git_blob(path):
    raw=path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def check_legacy(root):
    NEED(all(git_blob(root/p)==sha for p,sha in LEGACY_BLOBS.items()),"Legacy producer version drift")
    return {"producer_blob_pins":LEGACY_BLOBS,"legacy_schema_version":2,
            "full_producer":"source_inspected_not_executed","frontend_compatibility":"unverified",
            "legacy_outputs_modified":False}


def legacy_partial_probe():
    """Exercise the actual old partial producer in an isolated temporary directory."""
    raw={"collected_at":"2026-12-25T00:00:00+00:00","articles":[
        {"source":"Fixture Publisher","url":"https://example.invalid/source","published_at":"2026-12-24T12:00:00Z",
         "title":"Synthetic event","category":"fixture"}]}
    with tempfile.TemporaryDirectory() as d,patch.object(legacy_partial,"SNAPSHOT",Path(d)/"snapshot.json"):
        p=legacy_partial.PartialEdition(raw)
        p.select([{"id":"pending","source_ids":[1],"tags":["fixture"]}])
        before=legacy_partial.SNAPSHOT.read_bytes();snapshot=strict_json(before.decode())
        NEED(snapshot["schema_version"]==2 and snapshot["essential_ids"]==["pending"] and
             snapshot["publication"]["preview_only"] is True and snapshot["stories"][0]["relevance_days"]==7 and
             snapshot["stories"][0]["publication_status"]=="brief_pending","Legacy pending fixture drift")
        s=snapshot["stories"][0]
        a={"event":s["id"],"edition_date":snapshot["date"],"content_sha256":SHA(CANON(s)),
           "content_status":"brief_pending","original_outcome":"brief_pending","writer_relevance_present":True,
           "writer_relevance_raw":s["relevance_days"],"metadata_origin":"legacy_fallback"}
        result=shadow(a,edition_approval(a),catchup_approval(a,7),as_of="2026-12-26",read=False)
        NEED(result["edition_status"]=="held_content" and result["writer_metadata_status"]=="legacy_unapproved" and
             legacy_partial.SNAPSHOT.read_bytes()==before,"Partial preview promoted or mutated")
        return {"legacy_schema":2,"pending_fallback_days":7,"pending_status":result["edition_status"],
                "catchup_status":result["catchup_status"],"snapshot_unchanged":True,"synthetic_fixture":True}


def article(event="fixture",raw=90,present=True,content_status="content_candidate",outcome="fixture_content_valid",origin="fixture"):
    return {"event":event,"edition_date":"2026-12-25","content_sha256":SHA(CANON({"synthetic_event":event})),
            "content_status":content_status,"original_outcome":outcome,"writer_relevance_present":present,
            "writer_relevance_raw":raw,"metadata_origin":origin}


def edition_approval(a,placement="essential",rank=1):
    return {"origin":ORIGIN,"kind":"edition","article_sha256":identity(a),"reason":"Synthetic fixture only",
            "source":"approved","accuracy":"approved","editorial":"approved","placement":placement,"rank":rank}


def catchup_approval(a,days):
    return {"origin":ORIGIN,"kind":"catchup","article_sha256":identity(a),"reason":"Synthetic fixture only",
            "decision":"approve","days":days}


def fixture_scenarios():
    a=article("metadata_only",90);c=article("category",7);bad=article("accuracy_hold",8)
    ed_bad=edition_approval(bad,"essential",2);ed_bad["accuracy"]="held"
    no_meta=shadow(a,edition_approval(a),as_of="2027-01-02",read=False)
    independently_set=shadow(a,edition_approval(a),catchup_approval(a,12),as_of="2027-01-02",read=False)
    outside=shadow(a,edition_approval(a),catchup_approval(a,7),as_of="2027-01-02",read=False)
    category=shadow(c,edition_approval(c,"category_only",3),as_of="2027-01-02",read=False)
    held=shadow(bad,ed_bad,catchup_approval(bad,8),as_of="2027-01-02",read=False)
    return {"synthetic_only":True,"metadata_only":no_meta,"explicit_catchup_authority":independently_set,
            "outside_window":outside,"accuracy_hold":held,"shadow_edition":shadow_edition([no_meta,category,held])}


def evaluate(root,source,history,latest,reference,previous):
    legacy=check_legacy(root)
    raw=previous.read_bytes()
    NEED(SHA(raw)==PREVIOUS_PIN,"Previous checked summary pin")
    old=boundary.evaluate(source,history,latest,reference)
    NEED(strict_json(raw.decode())==old,"Previous actual boundary replay mismatch")
    rows=[]
    for r in old["rows"]:
        a={"event":r["event"],"edition_date":"2026-12-25","content_sha256":r["content_sha256"],
           "content_status":r["content_status"],"original_outcome":r["original_outcome"],
           "writer_relevance_present":True,"writer_relevance_raw":r["requested_relevance_days"],"metadata_origin":"writer"}
        result=shadow(a) # No synthetic or real clearance on real archives.
        result["accuracy_review_status"]=r["accuracy"]["review_status"]
        rows.append(result)
    NEED(all(x["edition_status"]!="eligible_in_shadow" and x["catchup_status"]=="held_edition" for x in rows),"Actual draft promoted")
    return {"version":VERSION,"previous_run":PREVIOUS_RUN,"previous_summary_sha256":SHA(raw),
            "legacy":legacy,"legacy_partial_probe":legacy_partial_probe(),"actual_draft_shadow_date_is_hypothetical":True,
            "actual_rows":rows,"actual_shadow_edition":shadow_edition(rows),"controlled_scenarios":fixture_scenarios(),
            "ai_requests":0,"source_requests":0,"publication_authorized":False,"semantic_evaluation_complete":False}


class Tests(unittest.TestCase):
    def test_metadata_only_does_not_exclude_edition(self):
        a=article();r=shadow(a,edition_approval(a))
        self.assertEqual((r["edition_status"],r["catchup_status"],r["writer_relevance_raw"]),
                         ("eligible_in_shadow","held_metadata_authority",90))
        self.assertIsNone(r["effective_relevance_days"]);self.assertFalse(r["publication_authorized"])
    def test_missing_wrong_metadata_without_losing_edition(self):
        for raw,present in [(None,False),("7",True),(True,True),(0,True),(31,True)]:
            a=article(raw=raw,present=present)
            r=shadow(a,edition_approval(a))
            self.assertEqual(r["edition_status"],"eligible_in_shadow")
            self.assertEqual(r["catchup_status"],"held_metadata_authority")
            self.assertEqual(r["writer_relevance_raw"],raw)
    def test_in_range_not_effective(self):
        a=article(raw=7);r=shadow(a,edition_approval(a))
        self.assertIsNone(r["effective_relevance_days"]);self.assertEqual(r["catchup_status"],"held_metadata_authority")
    def test_explicit_decision_not_clamp(self):
        a=article(raw=90);r=shadow(a,edition_approval(a),catchup_approval(a,12),"2027-01-02",False)
        self.assertEqual((r["writer_relevance_raw"],r["effective_relevance_days"],r["catchup_status"]),(90,12,"candidate_unread_within_window"))
    def test_bad_catchup_decision(self):
        a=article()
        for n in (90,0,True,"7",None):
            self.assertIsNone(shadow(a,edition_approval(a),catchup_approval(a,n))["effective_relevance_days"])
    def test_no_authority_or_stale(self):
        a=article();b=copy.deepcopy(a);b["content_sha256"]="f"*64
        self.assertEqual(shadow(a)["edition_status"],"held_authority")
        self.assertEqual(shadow(b,edition_approval(a))["edition_status"],"held_authority")
        self.assertIsNone(shadow(b,edition_approval(b),catchup_approval(a,7))["effective_relevance_days"])
    def test_stale_date_or_raw_metadata(self):
        a=article();d=edition_approval(a)
        for change in ({"edition_date":"2026-12-26"},{"writer_relevance_raw":7}):
            self.assertEqual(shadow({**a,**change},d)["edition_status"],"held_authority")
    def test_accuracy_source_editorial_holds(self):
        a=article()
        for k in ("accuracy","source","editorial"):
            d=edition_approval(a);d[k]="held"
            r=shadow(a,d,catchup_approval(a,7))
            self.assertEqual((r["edition_status"],r["catchup_status"]),("held_authority","held_edition"))
    def test_rejected_draft_never_promoted(self):
        a=article(content_status="diagnostic_only_metadata_hold",outcome="invalid_response")
        self.assertEqual(shadow(a,edition_approval(a),catchup_approval(a,7))["edition_status"],"held_content")
    def test_synthetic_approval_cannot_clear_real_content(self):
        a=article(raw=7,outcome="structurally_accepted",origin="writer")
        self.assertEqual(shadow(a,edition_approval(a),catchup_approval(a,7))["edition_status"],"held_authority")
    def test_invalid_and_partial_never_promoted(self):
        for s,o in [("held_invalid_content","invalid_response"),("brief_pending","brief_pending")]:
            a=article(content_status=s,outcome=o)
            self.assertEqual(shadow(a,edition_approval(a))["edition_status"],"held_content")
    def test_window_boundary_and_archive(self):
        a=article();ed=edition_approval(a);ca=catchup_approval(a,7)
        edge=shadow(a,ed,ca,"2027-01-01",False);outside=shadow(a,ed,ca,"2027-01-02",False)
        self.assertEqual(edge["catchup_status"],"candidate_unread_within_window")
        self.assertEqual(outside["catchup_status"],"outside_estimate_reassess_if_significant")
        self.assertEqual(shadow_edition([edge])["dated_edition_ids"],shadow_edition([outside])["dated_edition_ids"])
        self.assertEqual(shadow_edition([outside])["reassessment_ids"],["fixture"])
    def test_read_unknown_today(self):
        a=article();ed=edition_approval(a);ca=catchup_approval(a,7)
        for when,read,status in [("2026-12-25",False,"current_edition"),("2026-12-26",True,"already_read"),
                                   ("2026-12-26",None,"held_reader_status_unknown")]:
            self.assertEqual(shadow(a,ed,ca,when,read)["catchup_status"],status)
    def test_independent_placement_no_fill(self):
        a=article("a");b=article("b",7)
        rows=[shadow(b,edition_approval(b,"category_only",2),catchup_approval(b,7),"2026-12-27",False),
              shadow(a,edition_approval(a,"essential",1),as_of="2026-12-27",read=False)]
        r=shadow_edition(rows)
        self.assertEqual(r["dated_edition_ids"],["a","b"])
        self.assertEqual(r["essential_ids"],["a"]);self.assertEqual(r["catchup_candidate_ids"],["b"])
    def test_legacy_partial_unchanged(self):
        r=legacy_partial_probe();self.assertTrue(r["snapshot_unchanged"]);self.assertEqual(r["pending_fallback_days"],7)
    def test_duplicate_rank_and_event(self):
        a=article("a");b=article("b")
        rows=[shadow(a,edition_approval(a)),shadow(b,edition_approval(b))]
        with self.assertRaises(ValueError):shadow_edition(rows)
        with self.assertRaises(ValueError):shadow_edition([rows[0],rows[0]])
    def test_metadata_does_not_mutate_inputs(self):
        a=article();ed=edition_approval(a);ca=catchup_approval(a,7);original=copy.deepcopy((a,ed,ca))
        shadow(a,ed,ca,"2026-12-26",False);self.assertEqual((a,ed,ca),original)


def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."))
    for n in ("source","history","latest","reference","previous","output"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(all(x is not None for x in (a.source,a.history,a.latest,a.reference,a.previous,a.output)),"Offline inputs required")
    result=evaluate(a.root,a.source,a.history,a.latest,a.reference,a.previous)
    a.output.parent.mkdir(parents=True,exist_ok=True);boundary.candidate.atomic(a.output,result)
    print("Edition/catch-up shadow:",len(result["actual_rows"]),"actual draft records; AI requests:",result["ai_requests"],flush=True)


if __name__=="__main__":main()
