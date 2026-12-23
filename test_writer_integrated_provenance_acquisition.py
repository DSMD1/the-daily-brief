"""V58.6.5 bounded fresh acquisition, same-response provenance. No model or publication.
Private research archive only; decoded page integrity, not independent reporting proof.
"""
import argparse
import gzip
import json
import re
import unittest
from collections import Counter
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

import test_writer_integrated_fresh_acquisition as prior
import test_writer_source_provenance_capture as prov

old, multi, expansion, acquisition = prior.old, prior.multi, prior.expansion, prior.acquisition
ex, need, sha = old.ex, old.need, old.sha
VERSION = "58.6.5"
AFTER = datetime.fromisoformat("2026-12-23T08:53:22.112504+00:00")
REPEAT_EARLIEST = datetime.fromisoformat("2026-12-24T09:00:00+00:00")
EMPTY_MANIFEST_PIN = "36610297df748612e0baa3df4291485c28429aa6faf887ddd26605471e0f60a5"
MANIFEST_PIN = "17defa8cd7ac70a72694a379c9e5fd25546013e32f61f8d9b0edc520cb925bf1"
MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
POLICY = prior.POLICY + " V58.6.5 extends through .6.2b; same-response strict Person gate, no replacement or retry."
AUTH = {"source_evidence_authorized":False,"publication_authorized":False}
KNOWN_ERRORS = {"network_budget_exhausted","robots_disallowed","nosnippet","redirect_outside_allowlist",
                "redirect_limit","response_too_large","Outlet drift","Decoded page bound"}


def repeat_time_gate(now):
    need(now.tzinfo is not None and now >= REPEAT_EARLIEST,
         "Wait until 2026-12-24 17:00 HKT. No acquisition or archive reservation authorized before then.")


def read_manifest(folder, pin=None):
    p=Path(folder); raw=(p/"manifest.json").read_bytes()
    if pin is not None: need(sha(raw)==pin,"Manifest pin mismatch")
    m=json.loads(raw)
    files=m["files"]
    need(set(files)=={f.name for f in p.iterdir() if f.is_file() and f.name!="manifest.json"},"Manifest census")
    for n,v in files.items():
        need(Path(n).name==n,"Manifest filename")
        b=(p/n).read_bytes()
        need(len(b)==v["bytes"] and sha(b)==v["sha256"],"Manifest file integrity")
    return m


def extend_history(history, folder):
    m=read_manifest(folder,MANIFEST_PIN); p=Path(folder)
    plan=json.loads((p/"candidate-plan.json").read_text())
    obs=json.loads((p/"fresh-acquisition.json").read_text())
    need(m["run_id"]=="51291315319" and m["version"]==plan["version"]==obs["version"]=="58.6.2b"
         and m["acquisition_complete"] is True and m["publication_authorized"] is False,"History identity")
    need(datetime.fromisoformat(plan["collected_at"])==AFTER and
         obs["candidate_plan_sha256"]==m["files"]["candidate-plan.json"]["sha256"] and
         plan["snapshot_sha256"]==obs["snapshot_sha256"]==m["files"]["raw_news.json"]["sha256"] and
         obs["metrics"]["acquisition_complete"] is True and obs["metrics"]["gemini_api_requests"]==0,"History bindings")
    expected=[(g["group_id"],c["candidate_id"],c["article"]) for g in plan["groups"] for c in g["members"]]
    rows=obs["rows"]
    need(len(expected)==len(rows)==20 and expected==[(r["group_id"],r["candidate_id"],r["article"]) for r in rows],"History census")
    need(prior.prior.pair_screen(plan["groups"],rows)==obs["metrics"]["fixed_pair_screens"],"History screen replay")
    added=[]
    for r in rows:
        if r["status"]=="article":
            need(len(r["text"])==r["characters"] and sha(r["text"].encode())==r["text_sha256"],"History body integrity")
        else: need(not r["text"] and r["text_sha256"] is None,"History failure not evidence")
        for url in sorted({r[k] for k in ("original_url","attempted_url","resolved_url") if r[k]}):
            added.append({"event":"V58.6.2b/"+r["group_id"],"url":url,"title":r["article"]["title"],"body_sha256":r["text_sha256"]})
    need(len(added)==20 and sum(bool(r["body_sha256"]) for r in added)==13,"History observations")
    return list(history)+added


def verify_empty_predecessor(folder):
    m=read_manifest(folder,EMPTY_MANIFEST_PIN)
    need(m["version"]=="58.6.5" and m["run_id"]=="51341466899" and
         m["acquisition_complete"] is True and m["publication_authorized"] is False,"Empty predecessor identity")
    p=Path(folder)
    plan=json.loads((p/"candidate-plan.json").read_text())
    obs=json.loads((p/"fresh-acquisition.json").read_text())
    need(plan["groups"]==[] and obs["rows"]==[] and
         obs["candidate_plan_sha256"]==m["files"]["candidate-plan.json"]["sha256"] and
         obs["metrics"]["planned_candidates"]==obs["metrics"]["observed_candidates"]==
         obs["metrics"]["http_fetch_calls"]==obs["metrics"]["gemini_api_requests"]==0 and
         not any(n.endswith(".html.gz") for n in m["files"]),"Predecessor is not empty")


def history_index(args):
    if VERSION=="58.6.5b":
        need(bool(args.empty_previous),"Missing pinned empty predecessor")
        verify_empty_predecessor(args.empty_previous)
    h=prior.history_index(args)
    need(len(h)==82,"Prior 82-record census")
    return extend_history(h,args.integrated_previous)


def frozen_plan(snapshot,history):
    rows=old.validate_snapshot(snapshot)
    need(datetime.fromisoformat(snapshot["collected_at"])>AFTER,"Collection not newer")
    filtered={"collected_at":snapshot["collected_at"],
              "articles":[r for r in rows if datetime.fromisoformat(r["published_at"])>AFTER]}
    if not filtered["articles"]:
        return [],dict(direct_pool=0,prior_exact_metadata_excluded=0,eligible_direct_pool=0,lexical_pair_count=0,group_count=0)
    return multi.select(filtered,history)


class ArchiveMeta(HTMLParser):
    def __init__(self):
        super().__init__(); self.denied=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot","dailybriefreader"):
            self.denied |= bool(re.search(r"\b(?:noarchive|nosnippet)\b",a.get("content") or "",re.I))


class Budget(acquisition.Budget):
    def __init__(self):
        super().__init__(); self.last_headers={}
    def fetch(self,url,limit):
        body,headers=super().fetch(url,limit)
        self.last_headers[url]={k.lower():v for k,v in headers.items()}
        return body,headers
    def permits_archive(self,url,page):
        h=self.last_headers.get(url,{})
        p=ArchiveMeta(); p.feed(page); p.close()
        return not (p.denied or re.search(r"\b(?:noarchive|nosnippet)\b",h.get("x-robots-tag",""),re.I)
                    or re.search(r"\bno-store\b",h.get("cache-control",""),re.I))


class Store:
    def __init__(self,out,budget):
        self.out=Path(out); self.budget=budget; self.bytes=0
    def put(self,cid,record,body,page,article):
        if not page: return None,"no_visible_article"
        if not self.budget.permits_archive(record["resolved_url"],page): return None,"archive_directive_hold"
        data=page.encode()
        if self.bytes+len(data)>MAX_ARCHIVE_BYTES: return None,"archive_budget_hold"
        need(re.fullmatch(r"M\d+-S\d+",cid),"Candidate id")
        filename=cid+".html.gz"; path=self.out/filename
        need(not path.exists(),"Duplicate archive")
        path.write_bytes(gzip.compress(data,mtime=0)); self.bytes+=len(data)
        pin=record["capture_sha256"]
        evidence={"filename":filename,"gzip_sha256":sha(path.read_bytes()),"capture_pin":pin,
                  "decoded_bytes":len(data)}
        need(replay(self.out,article,record,body,evidence)["replay_verified"],"Immediate saved-page replay failed")
        return evidence,"saved_replay_verified"


def replay(out,article,record,body,evidence):
    fail={"replay_verified":False,"provenance_candidate":False,"publication_authorized":False}
    try:
        name=evidence["filename"]
        need(re.fullmatch(r"M\d+-S\d+\.html\.gz",name),"Archive path")
        data=(Path(out)/name).read_bytes()
        need(sha(data)==evidence["gzip_sha256"],"Snapshot gzip pin")
        with gzip.open(Path(out)/name,"rb") as f: raw=f.read(prov.MAX_PAGE_BYTES+1)
        need(len(raw)==evidence["decoded_bytes"]<=prov.MAX_PAGE_BYTES,"Snapshot bound")
        return prov.verify(article,record,body,raw.decode(),evidence["capture_pin"])
    except (ValueError,KeyError,TypeError,OSError,EOFError): return fail


def acquire(c,index,history,store):
    a=c["article"]; row=old.missing(c,history)
    row.update(route="direct",attempted_url=a["url"],status="not_attempted",capture=None,archive=None,
               archive_status="no_visible_article",provenance_candidate=False)
    store.budget.last_headers.clear()
    try:
        need(old.direct(a),"Unsupported direct publisher")
        record,body,page=prov.capture(a)
        row.update(status=record["extract_status"],resolved_url=record["resolved_url"],capture=record,
                   text=body,text_sha256=record["body_sha256"],characters=len(body),method=record["extraction_method"],
                   at_extractor_cap=record["at_extractor_cap"],retrieved_at=record["captured_at"])
        # A noarchive/no-store page does not persist a raw page OR body.
        if page and not store.budget.permits_archive(record["resolved_url"],page):
            row.update(status="archive_directive_hold",text="",text_sha256=None,characters=0,
                       capture=None,archive_status="archive_directive_hold")
        else:
            evidence,status=store.put(c["candidate_id"],record,body,page,a)
            row.update(archive=evidence,archive_status=status,
                       provenance_candidate=bool(evidence and record["capture_status"]=="provenance_candidate"))
    except HTTPError as e: row.update(status="http_"+str(e.code))
    except ValueError as e:
        # Integrity / write failures after capture must abort, not silently pass.
        if row["capture"] is not None: raise
        row.update(status=str(e) if str(e) in KNOWN_ERRORS else "parse_or_identity_error")
    except (OSError, TimeoutError) as e:
        if row["capture"] is not None: raise
        row.update(status="unavailable_"+type(e).__name__)
    row["historical_exact_match_signals"]=acquisition.overlap(a,row["resolved_url"] or a["url"],row["text_sha256"],history)
    return row


def screen(out,groups,rows):
    base=prior.prior.pair_screen(groups,rows)
    by={r["candidate_id"]:r for r in rows}
    for s in base:
        if s["screen"]!="pending_review": continue
        pair=[by[i] for i in s["fixed_pair"]]
        if not all(r.get("provenance_candidate") and r.get("archive") for r in pair):
            s["reasons"].append("same_response_provenance_hold")
        else:
            checks=[replay(out,r["article"],r["capture"],r["text"],r["archive"]) for r in pair]
            if not all(c["provenance_candidate"] for c in checks): s["reasons"].append("replay_hold")
            if multi.outlet(pair[0]["resolved_url"])==multi.outlet(pair[1]["resolved_url"]):
                s["reasons"].append("same_outlet")
            names=[{n.casefold() for n in r["capture"]["named_bylines"]} for r in pair]
            if names[0]&names[1]: s["reasons"].append("shared_named_person")
        if s["reasons"]: s["screen"]="held"
    return base


def run(args):
    if VERSION=="58.6.5b": repeat_time_gate(datetime.now(timezone.utc))
    history=history_index(args)
    out=Path(args.output).resolve(); out.mkdir(parents=True,exist_ok=False,mode=0o700)
    old.write_json(out/"historical-source-index.json",{"version":VERSION,"rows":history,**AUTH})
    raw,snapshot,meta=old.collect_frozen(out)
    at=datetime.fromisoformat(snapshot["collected_at"]); need(at>AFTER,"Collection not newer")
    side,feeds,feed_calls=expansion.fetch_sidecar(at)
    old.write_json(out/"sidecar-feed-observations.json",{"rows":side,"feeds":feeds,"http_calls":feed_calls})
    expanded,added=expansion.merge(snapshot,side)
    old.write_json(out/"expanded-snapshot.json",expanded)
    groups,metrics=frozen_plan(expanded,history)
    need(len(groups)<=multi.MAX_GROUPS and all(2<=len(g["members"])<=multi.PER_GROUP for g in groups),"Frozen candidate ceiling")
    plan={"version":VERSION,**meta,"snapshot_sha256":sha(raw),"expanded_snapshot_sha256":sha((out/"expanded-snapshot.json").read_bytes()),
          "historical_index_sha256":sha((out/"historical-source-index.json").read_bytes()),"sampling_policy":POLICY,
          "history_cutoff":AFTER.isoformat(),"prior_history_entries":len(history),"selection_metrics":metrics,
          "added_direct_urls":len(added),"groups":groups,"strata":list(prior.prior.STRATA),"event_identity_reviewed":False,**AUTH}
    old.write_json(out/"candidate-plan.json",plan)
    budget=Budget(); store=Store(out,budget)
    def save(rows,calls,complete):
        screens=screen(out,groups,rows)
        s=multi.summary(plan,rows,calls,complete)
        outlets={}
        for r in rows:
            k=multi.outlet(r["article"]["url"]); o=outlets.setdefault(k,Counter())
            o["observed"]+=1; o["body_available"]+=r["status"]=="article"
            o["named_person"]+=(r.get("capture") or {}).get("author_status")=="named_person"
            o["replay_candidates"]+=bool(r.get("provenance_candidate"))
        s.update(version=VERSION,feed_http_calls=feed_calls,feed_http_ceiling=expansion.FEED_HTTP_LIMIT,
                 per_outlet_counts={k:dict(v) for k,v in outlets.items()},
                 prior_history_entries=len(history),fixed_pair_screens=screens,
                 capture_status_counts=dict(Counter((r.get("capture") or {}).get("capture_status","no_capture") for r in rows)),
                 archive_status_counts=dict(Counter(r.get("archive_status","not_attempted") for r in rows)),
                 capture_candidates=sum(bool(r.get("provenance_candidate")) for r in rows),
                 archive_decoded_bytes=store.bytes,archive_decoded_ceiling=MAX_ARCHIVE_BYTES,
                 pending_editorial_pairs=sum(x["screen"]=="pending_review" for x in screens),
                 final_case_selection_complete=False,reference_ready=False,model_requests_authorized=False)
        old.write_json(out/"fresh-acquisition.json",{"version":VERSION,"snapshot_sha256":plan["snapshot_sha256"],
                       "candidate_plan_sha256":sha((out/"candidate-plan.json").read_bytes()),"rows":rows,"metrics":s})
        old.write_json(out/"fresh-summary.json",s)
    old.acquire_plan(groups,[a for a in expanded["articles"] if old.direct(a)],history,budget,save,
                     acquire=lambda c,i,h:acquire(c,i,h,store))
    print("Completed bounded acquisition; zero Gemini requests.")


def verify_archive(folder):
    p=Path(folder); m=read_manifest(p)
    need(m["version"]==VERSION and m["publication_authorized"] is False,"Archive identity")
    if not m["acquisition_complete"]: return False
    plan=json.loads((p/"candidate-plan.json").read_text()); obs=json.loads((p/"fresh-acquisition.json").read_text())
    need(plan["version"]==obs["version"]==VERSION and obs["candidate_plan_sha256"]==m["files"]["candidate-plan.json"]["sha256"],"Archive binding")
    need(obs["metrics"]["acquisition_complete"] is True and obs["metrics"]["gemini_api_requests"]==0 and
         obs["metrics"]["publication_authorized"] is False and obs["metrics"]["source_evidence_authorized"] is False and
         obs["metrics"]["http_fetch_calls"]<=old.HTTP_LIMIT and obs["metrics"]["feed_http_calls"]<=expansion.FEED_HTTP_LIMIT,"Archive counters")
    need(json.loads((p/"fresh-summary.json").read_text())==obs["metrics"],"Archive summary binding")
    for k,n in (("snapshot_sha256","raw_news.json"),("expanded_snapshot_sha256","expanded-snapshot.json"),("historical_index_sha256","historical-source-index.json")):
        need(plan[k]==m["files"][n]["sha256"],"Archive plan input binding")
    expected=[(g["group_id"],c["candidate_id"],c["article"]) for g in plan["groups"] for c in g["members"]]
    need(expected==[(r["group_id"],r["candidate_id"],r["article"]) for r in obs["rows"]],"Archive census")
    paths=set(); total=0
    for r in obs["rows"]:
        e=r.get("archive")
        if e:
            need(e["filename"]==r["candidate_id"]+".html.gz" and e["filename"] not in paths,"Snapshot binding")
            paths.add(e["filename"]); total+=e["decoded_bytes"]
            v=replay(p,r["article"],r["capture"],r["text"],e)
            need(v["replay_verified"] and v["provenance_candidate"]==r["provenance_candidate"],"Archive replay failed")
        else: need(not r.get("provenance_candidate"),"Missing snapshot")
    need(total<=MAX_ARCHIVE_BYTES and paths=={n for n in m["files"] if n.endswith(".html.gz")},"Snapshot archive census")
    need(screen(p,plan["groups"],obs["rows"])==obs["metrics"]["fixed_pair_screens"],"Pair screen replay")
    return True


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name); self.budget=Budget(); self.store=Store(self.out,self.budget)
        self.fixture=prov.Tests(); self.a=self.fixture.article()
    def candidate(self,a=None,cid="M01-S1"):
        return {"candidate_id":cid,"article":a or self.a}
    def observe(self,a=None,page=None,cid="M01-S1",history=()):
        a=a or self.a; page=page or self.fixture.page()
        with patch.object(ex,"read_page",return_value=(page,a["url"])) as read:
            r=acquire(self.candidate(a,cid),[],history,self.store)
            read.assert_called_once_with(a["url"])
        r.update(group_id="M01",possible_truncation_hold=bool(r.get("at_extractor_cap")))
        return r
    def test_archive_replay(self):
        r=self.observe()
        self.assertTrue(r["provenance_candidate"])
        with patch.object(ex,"read_page",side_effect=AssertionError("network")):
            self.assertTrue(replay(self.out,self.a,r["capture"],r["text"],r["archive"])["provenance_candidate"])
    def test_tamper(self):
        r=self.observe(); (self.out/r["archive"]["filename"]).write_bytes(b"bad")
        self.assertFalse(replay(self.out,self.a,r["capture"],r["text"],r["archive"])["replay_verified"])
    def test_missing_author(self):
        r=self.observe(page=self.fixture.page(self.fixture.node([])))
        self.assertFalse(r["provenance_candidate"]); self.assertIsNotNone(r["archive"])
    def test_archive_directive(self):
        r=self.observe(page=self.fixture.page(meta='<meta name="robots" content="noarchive">'))
        self.assertEqual(r["status"],"archive_directive_hold"); self.assertFalse(r["text"]); self.assertFalse(list(self.out.iterdir()))
    def test_header_directive(self):
        self.budget.last_headers[self.a["url"]]={"x-robots-tag":"noarchive"}
        self.assertFalse(self.budget.permits_archive(self.a["url"],self.fixture.page()))
    def test_no_store_header(self):
        self.budget.last_headers[self.a["url"]]={"cache-control":"private, no-store"}
        self.assertFalse(self.budget.permits_archive(self.a["url"],self.fixture.page()))
    def test_archive_budget(self):
        with patch(__name__+".MAX_ARCHIVE_BYTES",1):
            r=self.observe()
        self.assertEqual(r["archive_status"],"archive_budget_hold"); self.assertFalse(r["provenance_candidate"])
    def test_paywall(self):
        r=self.observe(page=self.fixture.page(self.fixture.node(isAccessibleForFree=False)))
        self.assertEqual(r["status"],"paywall_declared"); self.assertFalse(list(self.out.iterdir()))
    def test_history_overlap(self):
        r=self.observe(history=[{"event":"old","url":self.a["url"],"title":"","body_sha256":None}])
        self.assertTrue(r["historical_exact_match_signals"])
    def test_robots(self):
        with patch.object(ex,"read_page",side_effect=ValueError("robots_disallowed")):
            r=acquire(self.candidate(),[],[],self.store)
        self.assertEqual(r["status"],"robots_disallowed"); self.assertFalse(list(self.out.iterdir()))
    def pair(self,name="Jamie Lee"):
        a=self.a; b=self.fixture.article("https://www.theguardian.com/example")
        x=self.observe(); page=self.fixture.page(self.fixture.node({"@type":"Person","name":name})).replace("weekdays","weekends")
        y=self.observe(b,page,"M01-S2")
        groups=[{"group_id":"M01","members":[self.candidate(a),self.candidate(b,"M01-S2")]}]
        return groups,[x,y]
    def test_pair(self):
        g,r=self.pair(); self.assertEqual(screen(self.out,g,r)[0]["screen"],"pending_review")
    def test_shared_author_hold(self):
        g,r=self.pair("Alex Morgan"); self.assertIn("shared_named_person",screen(self.out,g,r)[0]["reasons"])
    def test_no_substitution(self):
        g,r=self.pair(); r[1]["provenance_candidate"]=False
        self.assertEqual(screen(self.out,g,r)[0]["screen"],"held")
    def test_pair_replay_hold(self):
        g,r=self.pair(); (self.out/r[1]["archive"]["filename"]).write_bytes(b"bad")
        self.assertIn("replay_hold",screen(self.out,g,r)[0]["reasons"])
    def test_fresh_cutoff(self):
        s=prior.Tests().fixture()
        s["collected_at"]="2026-12-23T13:00:00+00:00"
        self.assertEqual(len(frozen_plan(s,[])[0]),1)
        for a in s["articles"]: a["published_at"]=AFTER.isoformat()
        self.assertEqual(frozen_plan(s,[])[0],[])
    def test_history_pin_reject(self):
        (self.out/"manifest.json").write_text("{}")
        with self.assertRaises(ValueError): extend_history([],self.out)
    def test_end_to_end_frozen_run(self):
        from types import SimpleNamespace
        s=prior.Tests().fixture(); s["collected_at"]="2026-12-23T13:00:00+00:00"
        raw=json.dumps(s).encode()
        target=self.out/"run"
        def collect(out):
            (out/"raw_news.json").write_bytes(raw); (out/"collector.log").write_text("fixture")
            return raw,s,{"collected_at":s["collected_at"],"snapshot_count":len(s["articles"]),"feed_attempts":1,"failed_feeds":0}
        def page(url):
            a=next(a for a in s["articles"] if a["url"]==url)
            return self.fixture.page(self.fixture.node(title=a["title"])),url
        with patch(__name__+".history_index",return_value=[]), patch.object(old,"collect_frozen",side_effect=collect), \
             patch.object(expansion,"fetch_sidecar",return_value=([],[],0)), patch.object(ex,"read_page",side_effect=page) as reader:
            run(SimpleNamespace(output=str(target)))
        obs=json.loads((target/"fresh-acquisition.json").read_text())
        self.assertTrue(obs["metrics"]["acquisition_complete"])
        self.assertEqual(reader.call_count,len(obs["rows"]))
        self.assertEqual(obs["metrics"]["gemini_api_requests"],0)
        self.assertTrue(all(r["publication_authorized"] is False for r in obs["rows"]))
        self.assertNotIn("text",json.loads((target/"fresh-summary.json").read_text()))
    def test_repeat_gate_before(self):
        with self.assertRaises(ValueError): repeat_time_gate(REPEAT_EARLIEST-timedelta(microseconds=1))
    def test_repeat_gate_boundary(self):
        repeat_time_gate(REPEAT_EARLIEST)
        repeat_time_gate(REPEAT_EARLIEST+timedelta(seconds=1))
        with self.assertRaises(ValueError): repeat_time_gate(REPEAT_EARLIEST.replace(tzinfo=None))
    def test_empty_predecessor_pin(self):
        (self.out/"manifest.json").write_text("{}")
        with self.assertRaises(ValueError): verify_empty_predecessor(self.out)
    def test_manifest_integrity(self):
        p=self.out/"test.json"; p.write_bytes(b"abc")
        m={"files":{"test.json":{"bytes":3,"sha256":sha(b"abc")}}}
        (self.out/"manifest.json").write_text(json.dumps(m)); self.assertEqual(read_manifest(self.out),m)
        p.write_bytes(b"bad")
        with self.assertRaises(ValueError): read_manifest(self.out)
    def test_archive_verify(self):
        g,r=self.pair()
        plan={"version":VERSION,"groups":g}
        for k,n in (("snapshot_sha256","raw_news.json"),("expanded_snapshot_sha256","expanded-snapshot.json"),("historical_index_sha256","historical-source-index.json")):
            (self.out/n).write_bytes(b"{}"); plan[k]=sha(b"{}")
        old.write_json(self.out/"candidate-plan.json",plan)
        metrics={"fixed_pair_screens":screen(self.out,g,r),"acquisition_complete":True,"gemini_api_requests":0,
                 "http_fetch_calls":2,"feed_http_calls":0,**AUTH}
        old.write_json(self.out/"fresh-summary.json",metrics)
        old.write_json(self.out/"fresh-acquisition.json",{"version":VERSION,"candidate_plan_sha256":sha((self.out/"candidate-plan.json").read_bytes()),"rows":r,"metrics":metrics})
        m={"version":VERSION,"publication_authorized":False,"acquisition_complete":True,"files":{
            p.name:{"bytes":p.stat().st_size,"sha256":sha(p.read_bytes())} for p in self.out.iterdir()}}
        old.write_json(self.out/"manifest.json",m)
        self.assertTrue(verify_archive(self.out))
        (self.out/r[0]["archive"]["filename"]).write_bytes(b"x")
        with self.assertRaises(ValueError): verify_archive(self.out)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true"); p.add_argument("--preflight",action="store_true")
    p.add_argument("--verify-archive")
    p.add_argument("--collection-version",choices=("58.6.5","58.6.5b"),default=VERSION)
    p.add_argument("--time-gate",action="store_true")
    for n in ("history","previous","latest","expanded-previous","fresh-previous","integrated-previous","empty-previous","output"):
        p.add_argument("--"+n)
    args=p.parse_args()
    VERSION=args.collection_version
    if args.time_gate:
        need(VERSION=="58.6.5b","Time gate only applies to repeat")
        repeat_time_gate(datetime.now(timezone.utc))
        print("Repeat collection time gate passed")
    elif args.self_test: unittest.main(argv=[__file__])
    elif args.preflight: print("Pinned historical source records:",len(history_index(args)),"; no API")
    elif args.verify_archive:
        need(verify_archive(args.verify_archive),"Incomplete archived acquisition")
        print("Private archived snapshot manifest and replay verified")
    else: run(args)
