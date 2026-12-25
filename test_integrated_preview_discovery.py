"""V58.13.1: bounded fresh metadata discovery -> actual V57.5 source registry.
No AI, article body, fabricated Section Editor rank, event identity, or publication.
A later explicit selection and frozen source packet are required for writing.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import unittest
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit
from unittest.mock import patch

import test_editorial_integration as editorial
import test_source_channel_probe as discovery
import test_writer_official_context_pair as prior_pair
import test_writer_real_event_batch_preparation as prior_batch
import test_writer_single_event_contract as contract

VERSION="58.13.1"
CHANNEL="GOV.UK official press-release metadata"
ENDPOINT="https://www.gov.uk/api/search.json?filter_format=press_release&order=-public_timestamp&count=50&fields=title,link,public_timestamp"
MAX_ROWS=50
WINDOW_DAYS=7
MAX_REQUESTS=1
NEED,SHA,CANON,strict_json=contract.need,contract.sha,contract.canonical,contract.strict_json
# Actual tested producer/module identities, not a claim that production is integrated.
CODE_PINS={
 "test_editorial_integration.py":"be62236d1177e1f944aa88bbe69465fef909f53f",
 "test_source_channel_probe.py":"4b5c2e0c070a8ce9314c130ee1f7682622c648d9",
 "test_writer_real_event_batch_preparation.py":"66c85aebd3ccf47f52c66076d8a717783428a864",
 "test_writer_real_event_batch_recovery.py":"f4401a7ba30e0dd0cfebba6359d0e43abcbdd9d8",
 "test_writer_edition_catchup.py":"7ed301bb49aaa7b47b163b5eda0589c13a2073e3",
 "edit_news_v2.py":"39957e7fb08a4f8f199713d627819dad71d9927a",
 "partial_publish.py":"c6dafeed2b7b61c8cff7f8a12386b189d754c68c",
}
STAGES=[
 ("discovery","one official metadata query; bounded candidate pool"),
 ("section_editor","explicit later editorial selection; no recency-as-importance"),
 ("source_evidence","fresh selected source body and scoped original evidence; permission and identity checks"),
 ("writer","existing D candidate; separate live authorization and measured budget"),
 ("accuracy_editorial","critical-fact anchors and unresolved risk states; not automatic semantic clearance"),
 ("edition_preview","dated candidate/held ledger; no publication, actual frontend compatibility pending"),
]


def git_blob(path):
    raw=path.read_bytes();return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def check_code(root):
    NEED(all(git_blob(root/p)==pin for p,pin in CODE_PINS.items()),"Reviewed integration dependency drift")
    NEED("國際" in editorial.engine.TAGS,"Registry tag compatibility")
    return dict(CODE_PINS)


def excluded_paths():
    # Excludes exact previously used UK source URLs from the two recent probes,
    # NOT all possible previous storylines or semantically identical events.
    return {s["path"] for s in prior_pair.SOURCES}|{s["path"] for c in prior_batch.CASES for s in c["sources"]}


def path_for(link):
    if not isinstance(link,str):return None
    try:
        if link.startswith("/"):
            p=urlsplit(link)
            if p.scheme or p.netloc or p.query or p.fragment:return None
        else:
            p=urlsplit(link)
            if p.scheme!="https" or p.hostname not in ("www.gov.uk","gov.uk") or p.username or p.password or p.port not in (None,443) or p.query or p.fragment:return None
        return p.path if re.fullmatch(r"/government/news/[a-z0-9-]{1,220}",p.path) else None
    except ValueError:return None


def stamp(value):
    t=discovery.timestamp(value,"uk")
    return t.astimezone(timezone.utc) if t is not None and t.tzinfo is not None else None


def catalog(raw,now,exclude):
    NEED(now.tzinfo is not None and len(raw)<=discovery.LIMIT,"Discovery bounds")
    obj=strict_json(raw.decode("utf-8"))
    NEED(isinstance(obj,dict) and isinstance(obj.get("results"),list) and len(obj["results"])<=MAX_ROWS,
         "Unexpected discovery shape or row count")
    rows=obj["results"];counts=Counter(observed=len(rows)); valid=defaultdict(list)
    for pos,row in enumerate(rows,1):
        if not isinstance(row,dict):counts["invalid"]+=1;continue
        path=path_for(row.get("link"));title=row.get("title");t=stamp(row.get("public_timestamp"))
        if path is None or not isinstance(title,str) or not title.strip() or len(title)>350 or any(ord(c)<32 for c in title):
            counts["invalid"]+=1;continue
        if t is None:counts["unknown_date"]+=1;continue
        if t>now:counts["future_date"]+=1;continue
        if now-t>timedelta(days=WINDOW_DAYS):counts["outside_window"]+=1;continue
        if path in exclude:counts["previous_source_path"]+=1;continue
        valid[path].append({"title":title.strip(),"path":path,"public_timestamp":t.isoformat(),"position":pos})
    candidates=[]
    for path,entries in valid.items():
        versions={(r["title"],r["public_timestamp"]) for r in entries}
        if len(versions)!=1:
            counts["conflicting_metadata"]+=len(entries);continue
        counts["duplicate_path"]+=len(entries)-1
        candidates.append(entries[0])
    candidates.sort(key=lambda x:(-datetime.fromisoformat(x["public_timestamp"]).timestamp(),x["path"]))
    counts["candidate_records"]=len(candidates)
    NEED(sum(v for k,v in counts.items() if k!="observed")==len(rows),"Discovery disposition coverage")
    # Existing source registry receives metadata only. The source name is explicitly
    # the channel placeholder, not a verified issuing government department.
    raw_registry={"collected_at":now.isoformat(),"articles":[{"title":c["title"],"source":CHANNEL+" (issuing department unverified)",
        "published_at":c["public_timestamp"],"url":"https://www.gov.uk"+c["path"],"category":"國際","candidate_tags":["國際"]}
        for c in candidates]}
    registry=editorial.source_registry(raw_registry) if candidates else {}
    records=[]
    for i,c in enumerate(candidates,1):
        a=registry[i];stable=SHA(CANON({"url":a["url"],"title":a["title"],"timestamp":a["published_at"]}))
        records.append({"candidate_id":stable,"registry_id":i,"registry_record":a,"channel":CHANNEL,
                        "timestamp_type":"search_public_timestamp_not_event_date","search_position":c["position"],
                        "identity_status":"unreviewed_lead_exact_path_dedup_only","editorial_status":"pending_selection",
                        "importance_rank":None,"evidence_status":"metadata_only","writer_authorized":False,
                        "publication_authorized":False})
    NEED(len(records)==len({r["candidate_id"] for r in records})==len(registry),"Registry identity")
    # Comparison order is only recency/URL tie break; never editorial significance.
    return dict(counts),records


def public_summary(rid,head,now,status,attempts,code,counts=None,records=None,raw_digest=None,raw_bytes=None,http_status=None):
    rows=records or []
    return {"version":VERSION,"run_id":rid,"head_sha":head,"observed_at_utc":now.isoformat(),"channel":CHANNEL,
            "scope":"single_channel_metadata_only_bounded_discovery","window_days":WINDOW_DAYS,"row_ceiling":MAX_ROWS,
            "discovery_request_ceiling":MAX_REQUESTS,"discovery_attempts_reserved":attempts,"discovery_status":status,
            "http_status":http_status,"response_sha256":raw_digest,"response_bytes":raw_bytes,"counts":counts or {},
            "candidate_ids":[r["candidate_id"] for r in rows],"candidate_count":len(rows),
            "editorial_selected":0,"article_body_requests":0,"model_requests":0,"writer_authorized":False,
            "publication_authorized":False,"actual_event_identity_verified":False,"semantic_evaluation_complete":False,
            "edition_preview_created":False,"order_basis":"metadata_recency_not_editorial_rank",
            "stage_ledger":[{"stage":s,"purpose":purpose,"status":status if s=="discovery" else "pending"} for s,purpose in STAGES],
            "code_pins":code}


def execute(rid,head,now,code,fetch,save):
    save(public_summary(rid,head,now,"not_started",0,code),[])
    save(public_summary(rid,head,now,"attempt_reserved",1,code),[])
    digest=size=None
    try:
        raw=fetch(ENDPOINT);NEED(isinstance(raw,bytes),"Metadata bytes")
        digest=SHA(raw);size=len(raw)
        counts,rows=catalog(raw,now,excluded_paths())
        s=public_summary(rid,head,now,"parsed",1,code,counts,rows,digest,size)
    except HTTPError as e:
        rows=[];s=public_summary(rid,head,now,"http_error",1,code,http_status=e.code)
    except (URLError,TimeoutError,OSError,ValueError,TypeError,AttributeError,KeyError,UnicodeError):
        rows=[];s=public_summary(rid,head,now,"held_invalid_or_unavailable",1,code,raw_digest=digest,raw_bytes=size)
    save(s,rows);return s


def run(root,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt private reservation")
    code=check_code(root);now=datetime.now(timezone.utc);out.mkdir(parents=True,exist_ok=False)
    def save(s,rows):
        editorial.engine.atomic_json(out/"discovery-private.json",{"summary":s,"candidates":rows})
        editorial.engine.atomic_json(out/"discovery-summary.json",s)
    s=execute(rid,head,now,code,discovery.fetch,save)
    print("Discovery attempts reserved:",s["discovery_attempts_reserved"],"status:",s["discovery_status"],
          "candidate records:",s["candidate_count"],"model requests:",s["model_requests"],flush=True)
    if s["discovery_status"]!="parsed":raise SystemExit(1)


class Tests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,25,12,tzinfo=timezone.utc)
    def row(self,slug="fresh",dt="2026-12-25T09:00:00Z",title="Official fixture"):
        return {"title":title,"link":"/government/news/"+slug,"public_timestamp":dt,"description":"MUST NOT RETAIN"}
    def cat(self,rows):return catalog(CANON({"results":rows}),self.now,excluded_paths())
    def test_registry_handoff_not_editorial(self):
        counts,records=self.cat([self.row("a"),self.row("b","2026-12-24T12:00:00Z")])
        self.assertEqual(counts["candidate_records"],2);self.assertEqual([r["registry_id"] for r in records],[1,2])
        self.assertTrue(all(r["importance_rank"] is None and not r["writer_authorized"] for r in records))
        self.assertNotIn("MUST NOT RETAIN",json.dumps(records));self.assertIn("metadata_only",json.dumps(records))
    def test_old_path_excluded(self):
        x=self.row();x["link"]=sorted(p for p in excluded_paths() if path_for(p)==p)[0]
        c,r=self.cat([x]);self.assertEqual(c["previous_source_path"],1);self.assertEqual(r,[])
    def test_exact_dedup(self):
        x=self.row();c,r=self.cat([x,{**x,"link":"https://www.gov.uk"+x["link"]}])
        self.assertEqual(c["duplicate_path"],1);self.assertEqual(len(r),1)
    def test_conflicting_metadata_held(self):
        x=self.row();c,r=self.cat([x,{**x,"title":"Changed metadata"}])
        self.assertEqual(c["conflicting_metadata"],2);self.assertEqual(r,[])
    def test_date_boundary(self):
        c,r=self.cat([self.row("a","2026-12-18T12:00:00Z"),self.row("b","2026-12-18T11:59:59Z"),
                      self.row("c","2026-12-25T12:01:00Z"),self.row("d","2026-12-25T10:00:00")])
        self.assertEqual((c["candidate_records"],c["outside_window"],c["future_date"],c["unknown_date"]),(1,1,1,1))
    def test_offchannel(self):
        links=["//evil.invalid/government/news/a","https://evil.invalid/government/news/a","https://u@www.gov.uk/government/news/a",
               "/government/news/a?x=1","/government/news/a#x","/government/news/%2e%2e","/government/statistics/a"]
        c,r=self.cat([{**self.row(),"link":x} for x in links]);self.assertEqual(c["invalid"],len(links));self.assertEqual(r,[])
    def test_empty_no_fill(self):
        c,r=self.cat([]);self.assertEqual(c["candidate_records"],0);self.assertEqual(r,[])
    def test_over_bound(self):
        with self.assertRaises(ValueError):self.cat([self.row(str(i)) for i in range(51)])
    def test_duplicate_json_rejected(self):
        with self.assertRaises(ValueError):catalog(b'{"results":[],"results":[]}',self.now,set())
    def test_execution_one_request_public_redacted(self):
        calls=[];saved=[]
        def fetch(url):calls.append(url);return CANON({"results":[self.row()]})
        s=execute("1","a"*40,self.now,{},fetch,lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual(calls,[ENDPOINT]);self.assertEqual(s["candidate_count"],1)
        self.assertEqual([r[0]["discovery_status"] for r in saved],["not_started","attempt_reserved","parsed"])
        self.assertNotIn("Official fixture",json.dumps(s));self.assertEqual(s["model_requests"],0)
        self.assertFalse(s["edition_preview_created"]);self.assertEqual(s["editorial_selected"],0)
    def test_http_failure_preserved_no_retry(self):
        calls=[]
        def fetch(url):calls.append(url);raise HTTPError(url,503,"",{},None)
        s=execute("1","a"*40,self.now,{},fetch,lambda *a:None)
        self.assertEqual((len(calls),s["discovery_status"],s["http_status"]),(1,"http_error",503))
    def test_reserve_failure_no_fetch(self):
        def save(s,rows):
            if s["discovery_status"]=="attempt_reserved":raise OSError("disk")
        with self.assertRaises(OSError):execute("1","a"*40,self.now,{},lambda u:self.fail(),save)


def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--root",type=Path,default=Path("."));p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if a.preflight:
        print(json.dumps({"code_pins":check_code(a.root),"discovery_requests":0,"model_requests":0}),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output/reservation")
        run(a.root,a.output,a.reservation)


if __name__=="__main__":main()
