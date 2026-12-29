"""V59.7.2b frozen cross-channel evidence-path technical check; no source authorization."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import urllib.error

import test_mixed_source_mini_edition as phase_a
import test_newsroom_source_preparation as prep
import test_source_readiness_pilot as official
import test_sitemap_source_readiness as newsroom
from test_gdelt_discovery_pilot import UTC, FeedError, check_dispatch
from test_source_portfolio_pilot import write_outputs

VERSION = "59.7.2b"
PINS = {
    "test_mixed_source_mini_edition.py": "a02b7bded867a9998040badec6cbe6d19c6c9ea5",
    "test_sitemap_source_readiness.py": "6e5b9b950aae6558c0d61a7a40b667b22be1cdc5",
    "test_source_readiness_pilot.py": "0e9a9efd01da1e4fdbbb992e472fa52c5b01bb1e",
    "test_newsroom_source_preparation.py": "d168a54cc033338524e67ad805c762322a1ea1b4",
    "test_editorial_identity_context.py": "de83cd0a0467f898be54aa397a935d2bc02fc73f",
    "test_original_source_resolution.py": "27e96ccbbf5a8210fd891e6bee9dbaceac9785d2",
    "test_candidate_intelligence.py": "eabc2d946327219545d839cb20911d849484f699",
    "test_news_sitemap_discovery.py": "c6d137692e4c12bb440401950ce683ee4299848c",
    "test_gdelt_discovery_pilot.py": "65f6ce0e1d9acede440e054557670125bc6c4f9b",
    "test_source_portfolio_pilot.py": "918bbc7c924980c4962b18196461ef39e4a239ad",
    "test_dual_window_discovery.py": "c6649ac2a679b7dbff2f317251546157c340fe27",
    "test_independent_source_expansion.py": "9a9d23f47eb9bac6ef1270b782726c818bbf7c6e"
}
INPUTS = {
    "discovery-private.json": "02998180d947f266157522a2dddb16be97c59864",
    "prospective-selection.json": "019de5a32c84cdc8b1297b569e16ab1a56fe1795",
}
CASE_IDS = (("C1a","euronews:32"),("C1b","kyiv_independent:15"),("C2","hk_isd_zh:24"),("C3","row_latest:1"))
ROBOTS = {"euronews": newsroom.ROBOTS["euronews"], "kyiv_independent": newsroom.ROBOTS["kyiv_independent"], "hk_isd_zh": official.ROBOTS, "row_latest": prep.ROBOTS["row_latest"]}
require = phase_a.require

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

def verify_pins(root):
    phase_a.verify_pins(root)
    for name,h in PINS.items():
        require(blob((root/name).read_bytes())==h,"dependency drift: "+name)

def freeze(folder):
    data={}
    for name,h in INPUTS.items():
        raw=(folder/name).read_bytes()
        require(blob(raw)==h,"frozen input drift: "+name)
        data[name]=json.loads(raw)
    p,s=(data[name] for name in INPUTS)
    require(p["version"]=="59.7.2a" and s["version"]==VERSION and p["run_id"]==s["parent_run"]=="52476573127"
            and p["head_sha"]==s["parent_head"]=="e626563a56314dfbdb2d87aeb4e2484e4950bade"
            and s["parent_private_sha256"]==hashlib.sha256((folder/"discovery-private.json").read_bytes()).hexdigest(),"parent mismatch")
    by={r["candidate_id"]:r for r in p["leads"]}
    require(len(by)==len(p["leads"])==91,"selection census mismatch")
    require(tuple((r["case"],r["candidate_id"]) for r in s["selection"])==CASE_IDS and s["selected"]==4 and s["not_selected"]==87 and not s["article_body_reviewed"] and not s["writer_authorized"],"selection scope mismatch")
    cases=[]
    for c in s["selection"]:
        r=by[c["candidate_id"]]
        require(all(c[k]==r[k] for k in ("link","declared_date_utc","scope")) and not r["original_text_ready"],"candidate mismatch")
        ch=r["channel"]
        require(c=={**r,"case":c["case"],"hypothesis":c["hypothesis"]},"selection row drift")
        cases.append(dict(id=c["case"],candidate_id=c["candidate_id"],channel=ch,link=prep.target_url(r["link"],ch) if ch=="row_latest" else r["link"],
                          date=r["declared_date_utc"] if ch!="hk_isd_zh" else r["declared_date_utc"][:10],
                          title=r.get("title","")))
    return cases

def failure(e):
    if isinstance(e,urllib.error.HTTPError):return dict(status="http_error",http_status=e.code)
    if isinstance(e,FeedError):return dict(status="held",reason=str(e))
    if isinstance(e,(urllib.error.URLError,TimeoutError,OSError)):return dict(status="network_failure")
    return dict(status="held",reason="parse_or_validation_failure")

ERRORS=(urllib.error.HTTPError,urllib.error.URLError,TimeoutError,OSError,FeedError,UnicodeError,ValueError,TypeError,KeyError,RecursionError)

def observe(cases,get,now,rid,head):
    require(tuple((r["id"],r["candidate_id"]) for r in cases)==CASE_IDS,"case drift")
    start=now()
    robots={};reports=[]
    for ch,url in ROBOTS.items():
        try:
            raw,h=get(url)
            if not raw.strip() or any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"):raise FeedError("robots_unconfirmed")
            # Validate the format before caching; apply actual path rules separately.
            prep.robot_rules(raw,url,agent=official.AGENT)
            robots[ch]=(raw,None)
        except ERRORS as e:
            robots[ch]=(None,failure(e))
    for spec in cases:
        ch=spec["channel"]; raw,err=robots[ch]
        r=dict(id=spec["id"],candidate_id=spec["candidate_id"],channel=ch,target=spec["link"],robots_status="unconfirmed",page_requests=0,
               original_source_ready=False,writer_authorized=False)
        try:
            if err is not None:
                r.update(status="held",reason="robots_unconfirmed",robots_failure=err)
            elif not prep.robot_rules(raw,spec["link"],agent=official.AGENT):
                r.update(status="held",reason="robots_disallowed",robots_status="disallowed")
            else:
                r.update(robots_status="allowed",page_requests=1)
                raw,h=get(spec["link"])
                if ch=="row_latest":
                    r.update(prep.assess({**spec,"target":spec["link"]},raw,h))
                elif ch=="hk_isd_zh":r.update(official.assess(spec,raw,h))
                else:r.update(newsroom.inspect(spec,raw,h))
        except ERRORS as e:r.update(failure(e))
        reports.append(r)
    p=dict(version=VERSION,run_id=rid,head_sha=head,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
           parent_run="52476573127",selection_blob=INPUTS["prospective-selection.json"],robots_requests=len(robots),
           page_requests=sum(r["page_requests"] for r in reports),technical_candidates=sum(r["status"] in ("technical_candidate_pending_editorial_review","readable_identity_matched","readable_identity_date_matched") for r in reports),
           source_ready_packets=0,model_calls=0,independent_origins_verified=False,publication_authorized=False,rank_authorized=False,
           raw_body_archived=False,cases=reports)
    return p,project(p)

PUBLIC_KEYS=("id","channel","robots_status","page_requests","status","reason","http_status","canonical_status","headline_status","date_status","author_status","genre_status","body_status","body_scope","body_paragraphs","body_characters","paragraphs","characters","title_match","date_match","canonical_identity_matched","declared_publication_day_matched","declared_genre_signal","byline_signal_present","original_source_ready","writer_authorized")
def project(p):
    return {**p,"cases":[{k:r[k] for k in PUBLIC_KEYS if k in r} for r in p["cases"]]}

def verify_outputs(folder):
    names=("discovery-private.json","discovery-summary.json")
    raws={n:(folder/n).read_bytes() for n in names}
    p,s=(json.loads(raws[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    require(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in raws.items()},publication_authorized=False),"manifest mismatch")
    require(p["version"]==VERSION and p["selection_blob"]==INPUTS["prospective-selection.json"] and p["parent_run"]=="52476573127" and s==project(p),"scope mismatch")
    require(tuple((r["id"],r["candidate_id"]) for r in p["cases"])==CASE_IDS and p["robots_requests"]==4 and p["page_requests"]==sum(r["page_requests"] for r in p["cases"])<=4 and all(r["page_requests"] in (0,1) for r in p["cases"]),"budget mismatch")
    require(p["technical_candidates"]==sum(r["status"] in ("technical_candidate_pending_editorial_review","readable_identity_matched","readable_identity_date_matched") for r in p["cases"]) and p["model_calls"]==p["source_ready_packets"]==0 and not any(p[k] for k in ("raw_body_archived","publication_authorized","rank_authorized","independent_origins_verified")) and all(not r["original_source_ready"] and not r["writer_authorized"] for r in p["cases"]),"authorization mismatch")
    return p,s

class Tests(unittest.TestCase):
    def cases(self):
        return [dict(id=i,candidate_id=c,channel=c.split(":")[0],link=ROBOTS[c.split(":")[0]].replace("/robots.txt","/example-"+i),date="2026-12-28",title="fixture") for i,c in CASE_IDS]
    def run_probe(self,get):
        return observe(self.cases(),get,lambda:dt.datetime(2026,12,28,tzinfo=UTC),"1","a"*40)
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_no_substitution_or_retries(self):
        seen=[]
        def get(url):
            seen.append(url)
            if url in ROBOTS.values():return b"User-agent: *\nDisallow:\n",{}
            raise urllib.error.HTTPError(url,301,"redirect",{},None)
        p,s=self.run_probe(get)
        self.assertEqual(seen,[*ROBOTS.values(),*[c["link"] for c in self.cases()]])
        self.assertEqual(p["page_requests"],4);self.assertEqual(p["technical_candidates"],0)
        self.assertTrue(all(r["http_status"]==301 for r in s["cases"]))
    def test_robots_deny(self):
        seen=[]
        def get(url):seen.append(url);return b"User-agent: *\nDisallow: /\n",{}
        p,s=self.run_probe(get);self.assertEqual(seen,list(ROBOTS.values()));self.assertEqual(p["page_requests"],0)
    def test_robots_failure_isolated(self):
        def get(url):
            if url==ROBOTS["euronews"]:raise urllib.error.HTTPError(url,403,"denied",{},None)
            if url in (ROBOTS["hk_isd_zh"],ROBOTS["row_latest"]):return b"User-agent: *\nDisallow:\n",{}
            raise TimeoutError()
        p,s=self.run_probe(get);self.assertEqual(p["page_requests"],2);self.assertEqual(p["cases"][0]["robots_failure"]["http_status"],403)
    def test_path_rule(self):
        def get(url):
            if url in ROBOTS.values():return b"User-agent: TheDailyBrief-SourceReadinessPilot\nDisallow: /example-C1a\n",{}
            raise TimeoutError()
        p,s=self.run_probe(get);self.assertEqual(p["page_requests"],3);self.assertEqual(p["cases"][0]["robots_status"],"disallowed")
    def test_projection_and_integrity(self):
        p,s=self.run_probe(lambda u:(b"User-agent: *\nDisallow: /\n",{}))
        self.assertNotIn("target",s["cases"][0]);self.assertFalse(s["publication_authorized"])
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/"out";write_outputs(q,p,s,version=VERSION);self.assertEqual(verify_outputs(q),(p,s))
            (q/"discovery-summary.json").write_text("{}")
            with self.assertRaises(ValueError):verify_outputs(q)
    def test_frozen_inputs(self):
        folder=Path(os.environ.get("FROZEN_INPUT",".v5972b-input"))
        if folder.is_dir():
            cases=freeze(folder)
            self.assertEqual(len(cases),4)
            self.assertNotIn("?",cases[-1]["link"])
    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)
            for n in INPUTS:(q/n).write_text("{}")
            with self.assertRaises(ValueError):freeze(q)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--input",type=Path);ap.add_argument("--verify",type=Path)
    ap.add_argument("--output",type=Path);ap.add_argument("--reservation",type=Path)
    a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    verify_pins(Path(__file__).resolve().parent)
    if a.verify:verify_outputs(a.verify);return
    if not a.input:ap.error("input required")
    cases=freeze(a.input)
    if not a.output and not a.reservation:return
    if not a.output or not a.reservation:ap.error("output and reservation required")
    rid,head=check_dispatch(os.environ,a.reservation.read_text());require(not a.output.exists(),"output exists")
    os.umask(0o077)
    p,s=observe(cases,official.fetch,lambda:dt.datetime.now(UTC),rid,head)
    write_outputs(a.output,p,s,version=VERSION);verify_outputs(a.output)
    print(json.dumps(s,ensure_ascii=False))

if __name__=="__main__":main()
