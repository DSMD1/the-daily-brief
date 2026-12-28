"""V59.7.1a: one frozen same-batch Phase A metadata observation.
No selection, article access, Writer, rank or publication.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
import urllib.error

import test_gdelt_discovery_pilot as gdelt
import test_source_portfolio_pilot as portfolio
import test_dual_window_discovery as dual
import test_news_sitemap_discovery as sitemap
import test_newsroom_source_preparation as prep

VERSION = "59.7.1a"
DESIGN_BLOB = "762c50355b5214c0e9178a5c731fc503253bfc47"
ROUTES = ("voa_east_asia", "euronews", "hk_isd_zh", "uk_press", "row_latest")
DIRECT = {c[0]: c for c in (*portfolio.CHANNELS, *dual.CHANNELS) if c[0] in ROUTES}
SITEMAP = next(r for r in sitemap.ROUTES if r[0] == "euronews")
MAX_RETAINED, MAX_REQUESTS = 150, 6
FRESH, CONTEXT = dual.FRESH, dual.CONTEXT
PINS = {
    "docs/V59.7.1-MIXED-SOURCE-MINI-EDITION.md": DESIGN_BLOB,
    "test_gdelt_discovery_pilot.py": "65f6ce0e1d9acede440e054557670125bc6c4f9b",
    "test_source_portfolio_pilot.py": "918bbc7c924980c4962b18196461ef39e4a239ad",
    "test_dual_window_discovery.py": "c6649ac2a679b7dbff2f317251546157c340fe27",
    "test_news_sitemap_discovery.py": "c6d137692e4c12bb440401950ce683ee4299848c",
    "test_newsroom_source_preparation.py": "d168a54cc033338524e67ad805c762322a1ea1b4",
    "test_source_readiness_pilot.py": "0e9a9efd01da1e4fdbbb992e472fa52c5b01bb1e",
    "test_independent_source_expansion.py": "9a9d23f47eb9bac6ef1270b782726c818bbf7c6e",
}
def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def verify_pins(root):
    for path, expected in PINS.items():
        raw = (root / path).read_bytes()
        require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == expected,
                "dependency drift: " + path)
    require(set(DIRECT) == set(ROUTES) - {"euronews"} and portfolio.MAX_LEADS == sitemap.MAX_RETAINED == 30
            and portfolio.MAX_BYTES == gdelt.MAX_BYTES == 3_000_000 and portfolio.TIMEOUT == gdelt.TIMEOUT == 20,
            "route limits drift")

def route_metadata(name):
    if name == "euronews":
        return dict(channel=name, family_hint="Euronews", role="newsroom",
                    coverage_hint=SITEMAP[3], language_hint="unverified", discovery_method="news_sitemap",
                    attribution="Euronews", scope_reference=SITEMAP[2])
    ch = DIRECT[name]
    return dict(channel=name, family_hint=ch[1], role=ch[4], coverage_hint=ch[2],
                language_hint=ch[3], discovery_method=ch[5], attribution=ch[8], scope_reference=ch[9])

def lead(row, report, *, is_sitemap=False):
    name = report["channel"]
    item = dict(candidate_id=f'{name}:{row["position"]}', channel=name,
                family_hint=report["family_hint"], role=report["role"],
                coverage_hint=report["coverage_hint"], language_hint=report["language_hint"],
                position=row["position"], link=row["link"], declared_date_utc=row["declared_date_utc"],
                age_bucket=row.get("age_bucket", FRESH),
                date_basis=row.get("date_basis", "publisher_feed_declared_only"),
                scope="publisher_sitemap_link_only" if is_sitemap else row["scope"],
                publication_time_verified=False, original_text_ready=False)
    if "title" in row and not is_sitemap:
        require(item["scope"].endswith("_title") and name != "row_latest", "title scope")
        item["title"] = row["title"]
    return item

def census(counts, name, retained):
    # Mutually exclusive accounting; legacy detailed counts retained separately.
    if name == "euronews":
        returned = counts["returned_urls"]
        exclusions = {
            "invalid_or_out_of_scope": counts.get("out_of_scope_or_invalid_url", 0),
            "missing_news_metadata": counts.get("missing_or_multiple_news", 0) + counts.get("missing_required_news_metadata", 0),
            "duplicate_records": counts.get("duplicate_url", 0),
            "conflicting_date_urls": counts["conflicting_date_urls"],
            "outside_fresh_window_other": counts["distinct_valid_metadata_urls"] - counts["conflicting_date_urls"] - counts["fresh_eligible_before_cap"],
            "cap_excluded": counts["cap_excluded"],
        }
    elif name == "row_latest":
        returned = counts["returned"]
        exclusions = {k:counts[k] for k in ("invalid_link","out_of_scope_link","duplicate_url","outside_both_windows","fresh_cap_excluded","context_cap_excluded")}
    else:
        returned = counts["returned"]
        exclusions = {k:counts[k] for k in ("invalid_link","out_of_scope_link","duplicate_url","outside_window","invalid_title","cap_excluded")}
    require(all(type(n) is int and n >= 0 for n in (returned, retained, *exclusions.values())), "negative census")
    require(returned == retained + sum(exclusions.values()), "unaccounted records")
    return dict(returned=returned, retained=retained, excluded=exclusions)

def observe(fetch_direct, fetch_sitemap, now, rid, head):
    cutoff = now()
    require(cutoff.tzinfo is not None and cutoff.utcoffset() == dt.timedelta(0), "UTC cutoff required")
    channels, leads = [], []
    for name in ROUTES:
        start = now()
        report = {**route_metadata(name), "started_at_utc":start.isoformat(),
                  "feed_api_requests":0,"robots_requests":0,"sitemap_requests":0,
                  "retained":0,"census":None,"status":"reserved"}
        try:
            if name == "euronews":
                report.update(robots_requests=1, robots_status="unconfirmed", status="held_robots")
                raw, headers = fetch_sitemap(SITEMAP[1])
                report["robots_response_bytes"] = len(raw)
                sitemap.require(not any(prep.DIRECTIVE.search(v) for k,v in headers.items() if k.lower()=="x-robots-tag"),
                                "robots_header_directive")
                allowed = sitemap.robots_ok(raw, SITEMAP[2])
                report["robots_status"]="allowed_and_declared" if allowed else "disallowed"
                if not allowed:
                    report["status"]="held_robots"
                    continue
                report.update(sitemap_requests=1,status="held_sitemap")
                raw, headers = fetch_sitemap(SITEMAP[2])
                report["response_bytes"]=len(raw)
                sitemap.require(not any(prep.DIRECTIVE.search(v) for k,v in headers.items() if k.lower()=="x-robots-tag"),
                                "sitemap_header_directive")
                rows, counts = sitemap.parse(raw,SITEMAP,cutoff)
                extra = {}
            else:
                report["feed_api_requests"]=1
                raw = fetch_direct(DIRECT[name])
                report["response_bytes"]=len(raw)
                if name == "row_latest":
                    rows,counts,dates,total=dual.collect(raw,DIRECT[name],cutoff)
                    scopes={"publisher_feed_link_only":len(rows)}
                else:
                    rows,counts,dates,scopes,total=portfolio.collect_rows(raw,DIRECT[name],cutoff)
                extra=dict(declared_dates=dates, metadata_scopes=scopes, provider_reported_total=total)
            items=[lead(r,report,is_sitemap=name=="euronews") for r in rows]
            accounting=census(counts,name,len(items))
            report.update(status="parsed" if items else "parsed_empty", counts=counts,
                          census=accounting,retained=len(items),**extra)
            leads.extend(items)
        except urllib.error.HTTPError as e:
            report.update(status="http_error",http_status=e.code)
        except (urllib.error.URLError,TimeoutError,OSError):
            report["status"]="network_failure"
        except (gdelt.FeedError,UnicodeError):
            # Never persist arbitrary response text/error messages.
            report["status"]="rejected_metadata"
        finally:
            end=now()
            report.update(finished_at_utc=end.isoformat(),elapsed_seconds=round((end-start).total_seconds(),3))
            channels.append(report)
    private=dict(version=VERSION,design_blob=DESIGN_BLOB,run_id=rid,head_sha=head,
                 collected_at_utc=cutoff.isoformat(),finished_at_utc=now().isoformat(),
                 population="bounded_same_cohort_metadata_only",
                 limits=dict(requests=MAX_REQUESTS,retained=MAX_RETAINED,per_route=30,request_seconds=20,response_bytes=3_000_000,
                             fresh_declared_hours=36,row_context_hours=168),
                 channels=channels,leads=leads,publication_authorized=False,rank_authorized=False,selection_performed=False,
                 publisher_page_requests=0,model_calls=0,source_ready_packets=0,
                 raw_xml_archived=False,independent_origins_verified=False,event_identity_verified=False)
    membership=defaultdict(list)
    for item in leads:membership[item["link"]].append(item["candidate_id"])
    private["url_memberships"]=[dict(link=link,candidate_ids=ids) for link,ids in membership.items()]
    summary=project(private)
    validate(private,summary)
    return private,summary

def project(private):
    leads, channels=private["leads"],private["channels"]
    urls=defaultdict(set)
    for l in leads:urls[l["link"]].add(l["channel"])
    common={k:v for k,v in private.items() if k not in ("leads","url_memberships")}
    # Only summaries, not article identities, go to the public artifact.
    common.update(feed_api_requests=sum(r["feed_api_requests"] for r in channels),
                  robots_requests=sum(r["robots_requests"] for r in channels),
                  sitemap_requests=sum(r["sitemap_requests"] for r in channels),
                  retained=len(leads),distinct_retained_urls=len(urls),
                  cross_channel_shared_urls=sum(len(v)>1 for v in urls.values()),
                  retained_by_family_hint=dict(Counter(l["family_hint"] for l in leads)),
                  retained_by_role=dict(Counter(l["role"] for l in leads)),
                  retained_by_age_bucket=dict(Counter(l["age_bucket"] for l in leads)),
                  fresh_newsroom_metadata=sum(l["age_bucket"]==FRESH and l["role"]=="newsroom" for l in leads),
                  parsed_routes=sum(r["status"] in ("parsed","parsed_empty") for r in channels),
                  known_returned_records=sum(r["census"]["returned"] for r in channels if r["census"] is not None),
                  unknown_denominator_routes=[r["channel"] for r in channels if r["census"] is None],
                  next_status="stop_empty_cohort" if not leads else "candidate_review_pending",
                  diversity_status="metadata_only_not_verified")
    common["requests_attempted"]=common["feed_api_requests"]+common["robots_requests"]+common["sitemap_requests"]
    return common

def validate(private,summary):
    require(summary==project(private),"projection mismatch")
    require(private["version"]==VERSION and private["design_blob"]==DESIGN_BLOB,"design identity")
    channels=private["channels"];leads=private["leads"]
    require(tuple(r["channel"] for r in channels)==ROUTES,"route census")
    require(summary["feed_api_requests"]==4 and summary["robots_requests"]==1 and summary["sitemap_requests"] in (0,1)
            and summary["requests_attempted"]<=MAX_REQUESTS,"request limit")
    require(len(leads)==sum(r["retained"] for r in channels)<=MAX_RETAINED,"retained census")
    cutoff=dt.datetime.fromisoformat(private["collected_at_utc"])
    require(cutoff.utcoffset()==dt.timedelta(0),"invalid cutoff")
    permitted={"candidate_id","channel","family_hint","role","coverage_hint","language_hint","position","link",
               "declared_date_utc","age_bucket","date_basis","scope","publication_time_verified","original_text_ready"}
    ids=set();keys=set();membership=defaultdict(list)
    for l in leads:
        name=l["channel"];r=route_metadata(name)
        require(set(l) in (permitted, permitted|{"title"}),"lead fields")
        require(all(l[k]==r[k] for k in ("family_hint","role","coverage_hint","language_hint")),"route hint drift")
        require(type(l["position"]) is int and l["position"]>0 and l["candidate_id"]==f'{name}:{l["position"]}',"candidate identity")
        require(l["candidate_id"] not in ids and (name,l["link"]) not in keys,"duplicate lead")
        ids.add(l["candidate_id"]);keys.add((name,l["link"]));membership[l["link"]].append(l["candidate_id"])
        identity=gdelt.link_identity(l["link"])
        hosts=("www.euronews.com",) if name=="euronews" else DIRECT[name][7]
        require(identity is not None and identity[0] in hosts and identity[1]==l["link"],"link scope")
        date=dt.datetime.fromisoformat(l["declared_date_utc"])
        age=cutoff-date
        require((l["age_bucket"]==FRESH and dt.timedelta(0)<=age<=dt.timedelta(hours=36)) or
                (name=="row_latest" and l["age_bucket"]==CONTEXT and dt.timedelta(hours=36)<age<=dt.timedelta(hours=168)),
                "age mismatch")
        require(l["publication_time_verified"] is False and l["original_text_ready"] is False,"unearned readiness")
        if name in ("euronews","row_latest"):
            require("title" not in l and l["scope"]==("publisher_sitemap_link_only" if name=="euronews" else "publisher_feed_link_only"),"link-only scope")
        if "title" in l:
            require(l["scope"].endswith("_title"),"title scope")
        if name=="voa_east_asia":
            require(("title" in l)==(l["scope"]=="voa_declared_origin_title"),"VOA title scope")
    require(private["url_memberships"]==[dict(link=link,candidate_ids=ids) for link,ids in membership.items()],"membership mismatch")
    for r in channels:
        n=r["channel"]
        require(r["retained"]==sum(l["channel"]==n for l in leads)<=30,"route cap")
        require((r["feed_api_requests"],r["robots_requests"])==((0,1) if n=="euronews" else (1,0)),"route request count")
        require(r["sitemap_requests"] in ((0,1) if n=="euronews" else (0,)),"sitemap count")
        require(not r["sitemap_requests"] or r["robots_status"]=="allowed_and_declared","robots gate")
        if r["status"] in ("parsed","parsed_empty"):
            require(r["census"]==census(r["counts"],n,r["retained"]),"route census")
        else:require(r["census"] is None and r["retained"]==0,"unobserved denominator")
    require(all(private[k] is False for k in ("publication_authorized","rank_authorized","selection_performed",
                  "raw_xml_archived","independent_origins_verified","event_identity_verified")),"scope drift")
    require(all(private[k]==0 for k in ("publisher_page_requests","model_calls","source_ready_packets")),"phase drift")

def verify_outputs(folder):
    files={name:(folder/name).read_bytes() for name in ("discovery-private.json","discovery-summary.json")}
    m=json.loads((folder/"manifest.json").read_bytes())
    p,s=(json.loads(files[name]) for name in files)
    require(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],
                   files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()},
                   publication_authorized=False),"manifest mismatch")
    validate(p,s)
    return p,s

class Tests(unittest.TestCase):
    now=dt.datetime(2026,12,28,4,tzinfo=gdelt.UTC)
    def rss(self,host,dates=("Mon, 28 Dec 2026 03:00:00 GMT",),creator="VOA",same=False):
        return ("<rss><channel>"+"".join(f'<item><title>FIXTURE TITLE {i}</title><link>https://{host}/a{0 if same else i}</link><pubDate>{d}</pubDate><author>{creator}</author><description>NEVER_ARCHIVE_BODY</description></item>' for i,d in enumerate(dates))+"</channel></rss>").encode()
    def direct(self,ch):
        if ch[5]=="uk":return b'{"total":10,"results":[{"title":"FIXTURE OFFICIAL","link":"/government/news/test","public_timestamp":"2026-12-28T03:00:00Z"}]}'
        return self.rss(ch[7][0],dates=("Mon, 28 Dec 2026 03:00:00 GMT","Thu, 24 Dec 2026 03:00:00 GMT"))
    def site(self,url,dates=("2026-12-28T03:00:00Z",),links=None):
        if url==SITEMAP[1]:return ("User-agent: *\nDisallow:\nSitemap: "+SITEMAP[2]).encode(),{}
        return sitemap.Tests().doc(SITEMAP,dates,links),{}
    def run_batch(self,direct=None,site=None,now=None):
        return observe(direct or self.direct,site or self.site,now or (lambda:self.now),"1","a"*40)
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_batch_and_projection(self):
        calls=[]
        p,s=self.run_batch(lambda c:(calls.append(c[0]) or self.direct(c)),lambda u:(calls.append(u) or self.site(u)))
        self.assertEqual(calls,["voa_east_asia",SITEMAP[1],SITEMAP[2],"hk_isd_zh","uk_press","row_latest"])
        self.assertEqual((s["requests_attempted"],s["retained"],s["fresh_newsroom_metadata"]),(6,6,3))
        self.assertEqual(s["retained_by_age_bucket"],{FRESH:5,CONTEXT:1})
        self.assertNotIn("FIXTURE",str(s));self.assertNotIn("NEVER_ARCHIVE_BODY",str(p))
        self.assertEqual(len(p["url_memberships"]),6)
    def test_link_only(self):
        p,s=self.run_batch(lambda c:self.rss(c[7][0],creator="Reuters") if c[0]=="voa_east_asia" else self.direct(c))
        v=next(x for x in p["leads"] if x["channel"]=="voa_east_asia");self.assertNotIn("title",v)
        self.assertEqual(v["scope"],"third_party_marker_link_only")
        self.assertTrue(all("title" not in l for l in p["leads"] if l["channel"] in ("euronews","row_latest")))
    def test_robots_hold(self):
        calls=[]
        p,s=self.run_batch(site=lambda u:(calls.append(u) or (b"User-agent: *\nDisallow: /\n",{})))
        self.assertEqual(calls,[SITEMAP[1]]);self.assertEqual(s["requests_attempted"],5)
        self.assertEqual(s["unknown_denominator_routes"],["euronews"])
    def test_robots_disallow_declared(self):
        p,s=self.run_batch(site=lambda u:(("User-agent: *\nDisallow: /\nSitemap: "+SITEMAP[2]).encode(),{}))
        self.assertEqual(s["sitemap_requests"],0)
    def test_directive(self):
        p,s=self.run_batch(site=lambda u:(self.site(u)[0],{"X-Robots-Tag":"noai"}))
        self.assertEqual(s["sitemap_requests"],0)
    def test_network_failure_continues(self):
        def f(ch):
            if ch[0]=="voa_east_asia":raise urllib.error.HTTPError(ch[6],403,"test",{},None)
            return self.direct(ch)
        p,s=self.run_batch(f)
        self.assertEqual(s["unknown_denominator_routes"],["voa_east_asia"])
        self.assertEqual(s["requests_attempted"],6)
    def test_empty_cohort(self):
        p,s=self.run_batch(lambda c:b'{"results":[]}' if c[5]=="uk" else b"<rss><channel/></rss>",
                           lambda u:self.site(u,dates=()))
        self.assertEqual(s["next_status"],"stop_empty_cohort");self.assertEqual(s["retained"],0)
    def test_cap_and_duplicate_conflict_census(self):
        dates=("2026-12-28T03:00:00Z",)*33+("2026-12-24T00:00:00Z",)
        links=[f"https://www.euronews.com/a{i}" for i in range(33)]+["https://www.euronews.com/a0"]
        p,s=self.run_batch(site=lambda u:self.site(u,dates,links))
        r=s["channels"][1]
        self.assertEqual((r["retained"],r["census"]["returned"],r["census"]["excluded"]["conflicting_date_urls"],r["census"]["excluded"]["cap_excluded"]),(30,34,1,2))
    def test_cutoff_fixed_not_per_route(self):
        ticks=iter(self.now+dt.timedelta(hours=i) for i in range(20))
        p,s=self.run_batch(now=lambda:next(ticks))
        self.assertEqual(s["retained_by_age_bucket"],{FRESH:5,CONTEXT:1})
    def test_output_integrity(self):
        p,s=self.run_batch()
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/"o";portfolio.write_outputs(out,p,s,version=VERSION)
            self.assertEqual(verify_outputs(out),(p,s))
            with self.assertRaises(FileExistsError):portfolio.write_outputs(out,p,s,version=VERSION)
            (out/"discovery-summary.json").write_text("{}")
            with self.assertRaises(ValueError):verify_outputs(out)
    def test_invariant_rejects_leak(self):
        p,s=self.run_batch()
        p["leads"][0]["body"]="bad"
        with self.assertRaises(ValueError):validate(p,project(p))

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--output",type=Path);ap.add_argument("--reservation",type=Path);ap.add_argument("--verify",type=Path)
    args=ap.parse_args()
    if args.self_test:unittest.main(argv=[__file__]);return
    verify_pins(Path(__file__).resolve().parent)
    if args.verify:verify_outputs(args.verify);return
    if not args.output or not args.reservation:ap.error("reservation and output required")
    rid,head=gdelt.check_dispatch(os.environ,args.reservation.read_text())
    require(not args.output.exists(),"existing observation")
    os.umask(0o077)
    p,s=observe(portfolio.fetch_once,sitemap.fetch,lambda:dt.datetime.now(gdelt.UTC),rid,head)
    portfolio.write_outputs(args.output,p,s,version=VERSION)
    verify_outputs(args.output)
    print(gdelt.json_bytes(s).decode(),end="")

if __name__=="__main__":main()
