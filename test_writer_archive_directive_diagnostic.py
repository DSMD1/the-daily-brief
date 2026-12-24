"""V58.6.7 bounded retrospective archive-directive diagnostic.
Uses only original 11 held URLs from pinned private research archive.
No article/page/raw-header/author/URL/title persistence, no model or source authority.
Current responses do not establish historical reasons or permission.
"""
import argparse
import json
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import test_writer_provenance_diagnostic as diag
import test_writer_integrated_provenance_acquisition as acq
import test_writer_source_provenance_capture as prov

VERSION="58.6.7"
PIN=diag.MANIFEST_PIN
ex,need=acq.ex,acq.need
MAX_HELPER_CALLS=64
EXPECTED_IDS=("M01-S1","M01-S3","M02-S1","M02-S2","M02-S3","M05-S2",
              "M06-S1","M08-S1","M08-S2","M09-S1","M10-S2")
EXPECTED_OUTLETS={"bbc":6,"theguardian.com":3,"vnexpress.net":2}
DIRECTIVE_ENUMS={"header_noarchive","header_nosnippet","header_no_store","meta_noarchive","meta_nosnippet"}
BODY_ENUMS={"article","nosnippet","headline_mismatch","paywall_declared","insufficient_visible_body"}
ERROR_ENUMS={"network_budget_exhausted","robots_disallowed","nosnippet","redirect_outside_allowlist",
             "redirect_limit","response_too_large","outlet_drift"}


def frozen_inputs(folder):
    p=Path(folder);m=acq.read_manifest(p,PIN)
    need(m["version"]==diag.INPUT_VERSION and m["run_id"]=="51551185572" and
         m["acquisition_complete"] is True and m["publication_authorized"] is False,"Input identity")
    with patch.object(acq,"VERSION",diag.INPUT_VERSION):
        need(acq.verify_archive(p),"Pinned source archive invalid")
    obs=json.loads((p/"fresh-acquisition.json").read_text())
    rows=[r for r in obs["rows"] if r["status"]=="archive_directive_hold"]
    need(tuple(r["candidate_id"] for r in rows)==EXPECTED_IDS,"Frozen hold census")
    need(Counter(acq.multi.outlet(r["original_url"]) for r in rows)==EXPECTED_OUTLETS,"Frozen outlet census")
    need(len({r["original_url"] for r in rows})==len(rows),"Duplicate source")
    for r in rows:
        need(r["original_url"]==r["article"]["url"] and r["attempted_url"]==r["original_url"] and
             acq.old.direct(r["article"]) and r["resolved_url"]==r["original_url"],"Frozen identity")
        need(r["archive_status"]=="archive_directive_hold" and not r.get("archive") and
             not r.get("capture") and not r["text"] and r["text_sha256"] is None and
             r["publication_authorized"] is False and r["source_evidence_authorized"] is False,"Input restriction")
    return rows


class Budget:
    """Wrap original fetch helper: count HTTP, capture only safe enums in memory.
    Original read_page remains responsible for robots/access/redirect handling.
    No response header string or body retained in this wrapper.
    """
    def __init__(self,fetch=None):
        self.original=fetch or ex.fetch_once; self.calls=0
        self.outlet="";self.last_flags=[];self.article_responses=0;self.last_stage="none"
    def begin(self,url):
        self.outlet=acq.multi.outlet(url);self.last_flags=[];self.article_responses=0;self.last_stage="none"
    def fetch(self,url,limit):
        if not ex.allowed(url):raise ValueError("redirect_outside_allowlist")
        if acq.multi.outlet(url)!=self.outlet:raise ValueError("outlet_drift")
        if self.calls>=MAX_HELPER_CALLS:raise ValueError("network_budget_exhausted")
        self.calls+=1
        self.last_stage="article" if limit==2_000_000 else "robots" if limit==200_000 else "other"
        body,headers=self.original(url,limit)
        # read_page uses 2,000,000 for article responses and 200,000 for robots.
        # Never report robots directives as article response directives.
        if limit==2_000_000:
            self.article_responses+=1
            self.last_flags=diag.directive_reasons(headers,"")
        return body,headers


def inspect(row,budget):
    article=row["article"];url=row["original_url"];budget.begin(url);start=budget.calls
    status="not_attempted";body_status="not_evaluated";flags=[];page_returned=False
    if budget.calls>=MAX_HELPER_CALLS:
        status="network_budget_exhausted"
    else:
        try:
            page,resolved=ex.read_page(url)
            page_returned=True
            flags=sorted(set(budget.last_flags)|set(diag.directive_reasons({},page)))
            if not ex.allowed(resolved) or acq.multi.outlet(resolved)!=budget.outlet:
                status="outlet_drift"
            elif len(page.encode())>prov.MAX_PAGE_BYTES:
                status="decoded_page_bound"
            else:
                # Existing extractor respects declared paywall and nosnippet.
                # It returns only a safe category here; no text or digest retained.
                body,_,parsed,_=ex.parse_page(page,article,resolved)
                need(parsed in BODY_ENUMS,"Unknown extraction status")
                body_status="article_at_cap" if parsed=="article" and len(body)>=ex.MAX_ARTICLE_CHARS else parsed
                status="response_diagnosed"
                del body
            del page
        except HTTPError as e:
            status="http_"+str(e.code) if type(e.code) is int and 100<=e.code<=599 else "http_error"
        except ValueError as e:
            status=str(e) if str(e) in ERROR_ENUMS else "parse_or_identity_error"
        except (URLError,OSError,TimeoutError):
            status="transport_unavailable"
        except (TypeError,AttributeError,RecursionError,UnicodeError):
            status="parse_or_identity_error"
    flags=sorted(set(flags)|set(budget.last_flags))
    need(set(flags)<=DIRECTIVE_ENUMS,"Unexpected directive enum")
    # A stopped read cannot imply absence of directives; a returned page may
    # contain no recognized flags but that alone does not establish permission.
    if flags: directive_status="recognized_flags_present"
    elif status=="response_diagnosed":directive_status="no_recognized_flags_observed"
    else:directive_status="unknown_or_not_observed"
    return {"candidate_id":row["candidate_id"],"outlet":budget.outlet,
            "probe_status":status,"body_status":body_status,"directive_status":directive_status,
            "directive_reasons":flags,"page_returned_to_diagnostic":page_returned,
            "helper_calls":budget.calls-start,"successful_article_responses":budget.article_responses,"last_helper_stage":budget.last_stage,
            "storage_authorized":False,"source_evidence_authorized":False,"writer_authorized":False,
            "publication_authorized":False}


def survey(rows,budget):
    results=[]
    ex.robots.cache_clear()
    try:
        with patch.object(ex,"fetch_once",budget.fetch):
            for r in rows:results.append(inspect(r,budget))
    finally:ex.robots.cache_clear()
    need(len(results)==len(rows) and budget.calls<=MAX_HELPER_CALLS and
         sum(r["helper_calls"] for r in results)==budget.calls,"Probe census")
    return results


def report(rows,budget,at):
    counts=Counter(r["probe_status"] for r in rows)
    groups={}
    for r in rows:
        g=groups.setdefault(r["outlet"],{"observed":0,"body_status_counts":Counter(),
                                        "directive_status_counts":Counter(),"directive_reason_counts":Counter()})
        g["observed"]+=1;g["body_status_counts"][r["body_status"]]+=1;g["directive_status_counts"][r["directive_status"]]+=1
        g["directive_reason_counts"].update(r["directive_reasons"])
    return {"version":VERSION,"diagnosed_at":at,"pinned_prior_manifest_sha256":PIN,
            "historical_directive_holds":len(EXPECTED_IDS),"observations":len(rows),
            "probe_status_counts":dict(counts),"body_status_counts":dict(Counter(r["body_status"] for r in rows)),
            "directive_status_counts":dict(Counter(r["directive_status"] for r in rows)),
            "directive_reason_counts":dict(Counter(f for r in rows for f in r["directive_reasons"])),
            "per_outlet_counts":groups,"rows":rows,"http_helper_calls":budget.calls,"http_helper_ceiling":MAX_HELPER_CALLS,
            "historical_directive_reason_known":False,"absence_of_flag_proves_permission":False,
            "raw_content_or_header_persisted":False,"gemini_api_requests":0,"fresh_collection":False,
            "storage_authorized":False,"source_evidence_authorized":False,"writer_authorized":False,
            "publication_authorized":False,"production_modified":False}


def run(folder,out):
    rows=frozen_inputs(folder)
    at=datetime.now(timezone.utc).isoformat()
    b=Budget();results=survey(rows,b)
    need(tuple(r["candidate_id"] for r in results)==EXPECTED_IDS,"Output census")
    data=report(results,b,at)
    with Path(out).open("x",encoding="utf-8") as f:json.dump(data,f,indent=2);f.write("\n")
    print("Bounded directive diagnosis complete:",len(results),"observations;",b.calls,"HTTP helpers; no model requests")


class Tests(unittest.TestCase):
    def setUp(self):
        self.f=prov.Tests(); self.a=self.f.article()
        self.row={"candidate_id":"M01-S1","article":self.a,"original_url":self.a["url"]}
        self.requests=[]
    def simulated(self,headers=None,page=None,robots="User-agent: *\nAllow: /\n",error=None,redirect=None):
        headers=headers or {};page=page or self.f.page()
        def f(url,limit):
            self.requests.append((url,limit))
            if limit==200_000:return robots,{}
            if error:raise HTTPError(url,error,"synthetic",{},None)
            if redirect and url==self.a["url"]:raise HTTPError(url,302,"synthetic",{"Location":redirect},None)
            return page,headers
        return f
    def result(self,**kwargs):
        b=Budget(self.simulated(**kwargs));r=survey([self.row],b)[0]
        for k in ("storage_authorized","source_evidence_authorized","writer_authorized","publication_authorized"):self.assertFalse(r[k])
        return r,b
    def test_header_no_store_visible_body(self):
        r,b=self.result(headers={"Cache-Control":"private, no-store"})
        self.assertEqual(r["directive_reasons"],["header_no_store"])
        self.assertEqual(r["body_status"],"article");self.assertEqual(b.calls,2)
    def test_header_noarchive(self):
        r,b=self.result(headers={"X-Robots-Tag":"noarchive"})
        self.assertEqual(r["directive_reasons"],["header_noarchive"])
    def test_header_nosnippet_preserves_guard(self):
        r,b=self.result(headers={"X-Robots-Tag":"noarchive, nosnippet"})
        self.assertEqual(r["probe_status"],"nosnippet");self.assertFalse(r["page_returned_to_diagnostic"])
        self.assertEqual(r["body_status"],"not_evaluated")
        self.assertEqual(r["directive_reasons"],["header_noarchive","header_nosnippet"])
    def test_meta_noarchive(self):
        r,b=self.result(page=self.f.page(meta='<meta name="robots" content="noarchive">'))
        self.assertEqual(r["directive_reasons"],["meta_noarchive"]);self.assertEqual(r["body_status"],"article")
    def test_meta_nosnippet(self):
        r,b=self.result(page=self.f.page(meta='<meta name="robots" content="nosnippet">'))
        self.assertEqual(r["directive_reasons"],["meta_nosnippet"]);self.assertEqual(r["body_status"],"nosnippet")
    def test_multiple_flags(self):
        r,b=self.result(headers={"cache-control":"no-store"},page=self.f.page(meta='<meta name="googlebot" content="noarchive">'))
        self.assertEqual(r["directive_reasons"],["header_no_store","meta_noarchive"])
    def test_no_permission_inference(self):
        r,b=self.result()
        self.assertEqual(r["directive_status"],"no_recognized_flags_observed");self.assertFalse(r["storage_authorized"])
    def test_paywall_kept(self):
        r,b=self.result(page=self.f.page(self.f.node(isAccessibleForFree=False)),headers={"cache-control":"no-store"})
        self.assertEqual(r["body_status"],"paywall_declared");self.assertEqual(r["directive_reasons"],["header_no_store"])
    def test_robots_denied(self):
        r,b=self.result(robots="User-agent: *\nDisallow: /\n")
        self.assertEqual(r["probe_status"],"robots_disallowed");self.assertEqual(b.calls,1)
        self.assertEqual(r["directive_status"],"unknown_or_not_observed")
    def test_http403_no_retry(self):
        r,b=self.result(error=403);self.assertEqual(r["probe_status"],"http_403")
        self.assertEqual(r["last_helper_stage"],"article");self.assertEqual(b.calls,2)
    def test_robots_http403(self):
        def f(url,limit):raise HTTPError(url,403,"synthetic",{},None)
        r=survey([self.row],Budget(f))[0]
        self.assertEqual(r["last_helper_stage"],"robots");self.assertEqual(r["helper_calls"],1)
    def test_cross_outlet_redirect_stop(self):
        r,b=self.result(redirect="https://www.theguardian.com/example")
        self.assertEqual(r["probe_status"],"outlet_drift");self.assertEqual(b.calls,2)
    def test_unsupported_redirect_stop(self):
        r,b=self.result(redirect="https://example.invalid/")
        self.assertEqual(r["probe_status"],"redirect_outside_allowlist");self.assertEqual(b.calls,2)
    def test_same_outlet_redirect(self):
        r,b=self.result(redirect="https://www.bbc.co.uk/news/other")
        self.assertEqual(r["probe_status"],"response_diagnosed");self.assertEqual(b.calls,3)
    def test_budget_limit(self):
        with patch(__name__+".MAX_HELPER_CALLS",1):
            r,b=self.result()
        self.assertEqual(b.calls,1);self.assertEqual(r["probe_status"],"network_budget_exhausted")
    def test_robots_header_not_article(self):
        def f(url,limit):
            if limit==200_000:return "User-agent: *\nAllow: /\n",{"Cache-Control":"no-store"}
            return self.f.page(),{}
        r=survey([self.row],Budget(f))[0];self.assertEqual(r["directive_reasons"],[])
    def test_no_raw_values_in_report(self):
        r,b=self.result(headers={"Cache-Control":"no-store","X-Test":"SECRET_RAW_HEADER"})
        data=json.dumps(report([r],b,"fixture"))
        for value in ("SECRET_RAW_HEADER",self.a["url"],self.a["title"],"Alex Morgan","initial service is limited"):
            self.assertNotIn(value,data)
        self.assertFalse(json.loads(data)["historical_directive_reason_known"])
    def test_transport_error_sanitized(self):
        def f(url,limit):raise URLError("PRIVATE_EXCEPTION_TEXT")
        r=survey([self.row],Budget(f))[0]
        self.assertEqual(r["probe_status"],"transport_unavailable")
        self.assertNotIn("PRIVATE_EXCEPTION_TEXT",json.dumps(r))
    def test_pinned_manifest_failure(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"manifest.json").write_text("{}")
            with self.assertRaises(ValueError):frozen_inputs(tmp)
    def test_headline_mismatch(self):
        page=self.f.page(self.f.node(title="Unrelated stadium opens today")).replace(self.a["title"],"Unrelated stadium opens today")
        r,b=self.result(page=page)
        self.assertEqual(r["body_status"],"headline_mismatch")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--preflight",action="store_true")
    p.add_argument("--archive");p.add_argument("--output")
    args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    elif args.preflight:
        need(bool(args.archive),"Pinned archive required")
        print("Verified frozen directive targets:",len(frozen_inputs(args.archive)))
    else:
        need(bool(args.archive and args.output),"Pinned archive and output required")
        run(args.archive,args.output)
