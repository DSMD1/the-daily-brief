"""V59.6.4 same-batch discovery snapshot; no editorial choice, body or AI call."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import os
from pathlib import Path
import unittest
import urllib.error

import test_gdelt_discovery_pilot as gdelt
import test_source_portfolio_pilot as portfolio
import test_dual_window_discovery as dual

VERSION="59.6.4"
DIRECT=tuple(portfolio.CHANNELS)+tuple(dual.CHANNELS)
GDELT="gdelt_gal"
ROUTES=(GDELT,)+tuple(x[0] for x in DIRECT)
MAX_REQUESTS=len(ROUTES)
MAX_RETAINED=gdelt.MAX_LEADS + len(DIRECT)*portfolio.MAX_LEADS
FRESH=dual.FRESH
CONTEXT=dual.CONTEXT

def require(ok,msg):
    if not ok:raise ValueError(msg)

def record_gdelt(raw,now):
    leads,counts=gdelt.parse_feed(raw,now)
    # All prior retained metadata stays in its original order, including
    # missing/older dates; GDELT's declaration is not a publisher date.
    return [{"channel":GDELT,"family_hint":x["domain"],"role":"aggregator",
             "position":x["feed_position"],"link":gdelt.link_identity(x["url"])[1],
             "title":x["title"],"declared_date_utc":x["declared_date_utc"],
             "age_bucket":x["date_status"],"date_basis":"aggregator_declared_only",
             "scope":"gdelt_discovery_metadata_only","publication_time_verified":False,
             "original_text_ready":False} for x in leads],{"counts":counts}

def record_direct(raw,ch,now):
    newsroom=ch[0] in {x[0] for x in dual.CHANNELS}
    if newsroom:
        rows,counts,dates,total=dual.collect(raw,ch,now)
        scopes={"publisher_feed_link_only":len(rows)}
    else:
        rows,counts,dates,scopes,total=portfolio.collect_rows(raw,ch,now)
        rows=[{**r,"age_bucket":FRESH} for r in rows]
    out=[]
    for row in rows:
        r={"channel":row["channel"],"family_hint":row["family"],"role":row["role"],
           "position":row["position"],"link":row["link"],"declared_date_utc":row["declared_date_utc"],
           "age_bucket":row["age_bucket"],"date_basis":"publisher_feed_declared_only",
           "scope":row["scope"],"publication_time_verified":False,"original_text_ready":False}
        if "title" in row:r["title"]=row["title"]
        out.append(r)
    return out,{"counts":counts,"declared_dates":dates,"metadata_scopes":scopes,"provider_reported_total":total}

def observe(fetch_gdelt,fetch_direct,now,rid,head):
    observed=now()
    reports=[];leads=[]
    for route in (None,)+DIRECT:
        name=GDELT if route is None else route[0]
        report={"channel":name,"requests_attempted":1,"status":"reserved",
                "attribution":gdelt.ATTRIBUTION if route is None else route[8],
                "scope_reference":gdelt.ATTRIBUTION["url"] if route is None else route[9],
                "role":"aggregator" if route is None else route[4]}
        started=now()
        try:
            raw=fetch_gdelt() if route is None else fetch_direct(route)
            report["response_bytes"]=len(raw)
            items,counts=record_gdelt(raw,observed) if route is None else record_direct(raw,route,observed)
            report.update(counts,status="parsed" if items else "parsed_empty",retained=len(items))
            leads.extend(items)
        except urllib.error.HTTPError as e:report.update(status="http_error",http_status=e.code,retained=0)
        except (TimeoutError,urllib.error.URLError,OSError) as e:report.update(status="network_failure",error_type=type(e).__name__,retained=0)
        except gdelt.FeedError as e:report.update(status="rejected_feed",reason=str(e),retained=0)
        report["elapsed_seconds"]=round((now()-started).total_seconds(),3)
        reports.append(report)
    urls=defaultdict(set)
    for l in leads:urls[l["link"]].add(l["channel"])
    summary={"version":VERSION,"run_id":rid,"head_sha":head,
             "collected_at_utc":observed.isoformat(),"finished_at_utc":now().isoformat(),
             "population":"same-batch bounded research discovery, not normal collector or representative edition",
             "limits":{"requests":MAX_REQUESTS,"retained":MAX_RETAINED,"fresh_declared_hours":36,"context_direct_newsroom_hours":168,
                       "per_response_bytes":gdelt.MAX_BYTES,"per_request_seconds":gdelt.TIMEOUT},
             "feed_requests_attempted":len(reports),"publisher_page_requests":0,"model_calls":0,
             "selection_performed":False,"publication_authorized":False,"source_ready_packets":0,
             "channels":reports,"retained":len(leads),"distinct_retained_urls":len(urls),
             "shared_cross_channel_urls":sum(len(ch)>1 for ch in urls.values()),
             "retained_by_role":dict(Counter(x["role"] for x in leads)),
             "retained_by_age_bucket":dict(Counter(x["age_bucket"] for x in leads)),
             "fresh_direct_newsroom":sum(x["role"]=="newsroom" and x["age_bucket"]==FRESH for x in leads),
             "fresh_aggregator_declared":sum(x["channel"]==GDELT and x["age_bucket"]==FRESH for x in leads),
             "independent_origins_verified":False,"event_identity_verified":False,
             "held_routes":["mongabay_all","ips_headlines"]}
    require(tuple(r["channel"] for r in reports)==ROUTES,"route census")
    require(len(leads)==sum(r["retained"] for r in reports)<=MAX_RETAINED,"retention census")
    return {**summary,"leads":leads},summary

class Tests(unittest.TestCase):
    now=dt.datetime(2026,12,26,4,tzinfo=gdelt.UTC)
    def rss(self,url,date="Sat, 26 Dec 2026 03:00:00 GMT",title="SYNTHETIC TITLE"):
        return (f"<rss><channel><item><title>{title}</title><link>{url}</link><pubDate>{date}</pubDate><description>BODY_NEVER_STORED</description></item></channel></rss>").encode()
    def direct(self,ch):
        if ch[5]=="uk":
            return b'{"total":1,"results":[{"title":"SYNTHETIC OFFICIAL","link":"/government/news/test","public_timestamp":"2026-12-26T03:00:00Z"}]}'
        return self.rss("https://"+ch[7][0]+"/"+ch[0])
    def go(self,f=None,g=None):
        return observe(g or (lambda:self.rss("https://example.invalid/test")),f or self.direct,lambda:self.now,"1","a"*40)
    def test_batch_order_and_bounds(self):
        seen=[]
        def f(ch):seen.append(ch[0]);return self.direct(ch)
        p,s=self.go(f,lambda:(seen.append(GDELT) or self.rss("https://example.invalid/test")))
        self.assertEqual(tuple(seen),ROUTES);self.assertEqual(len(seen),8)
        self.assertEqual(s["retained"],8);self.assertEqual(s["fresh_direct_newsroom"],4)
        self.assertEqual(s["fresh_aggregator_declared"],1)
        self.assertEqual(s,{k:v for k,v in p.items() if k!="leads"})
        self.assertFalse(s["publication_authorized"]);self.assertFalse(s["selection_performed"])
    def test_direct_scope(self):
        p,s=self.go()
        for row in p["leads"]:
            if row["role"]=="newsroom":self.assertNotIn("title",row)
            self.assertFalse(row["publication_time_verified"]);self.assertFalse(row["original_text_ready"])
        self.assertNotIn("BODY_NEVER_STORED",str(p))
        self.assertNotIn("SYNTHETIC",str(s))
        self.assertEqual(s["publisher_page_requests"],0);self.assertEqual(s["model_calls"],0)
    def test_context_not_fresh(self):
        def f(ch):
            if ch[0] in ("row_latest","ips_general"):
                return self.rss("https://"+ch[7][0]+"/old","Wed, 23 Dec 2026 03:00:00 GMT")
            return self.direct(ch)
        p,s=self.go(f)
        self.assertEqual(s["fresh_direct_newsroom"],2)
        self.assertEqual(s["retained_by_age_bucket"][CONTEXT],2)
    def test_declared_timestamp_not_verification(self):
        p,s=self.go(g=lambda:self.rss("https://example.invalid/test","Fri, 25 Dec 2026 20:00:00 GMT"))
        self.assertEqual(p["leads"][0]["date_basis"],"aggregator_declared_only")
        self.assertFalse(s["event_identity_verified"]);self.assertFalse(s["independent_origins_verified"])
    def test_failure_no_retry_no_substitute(self):
        seen=[]
        def f(ch):
            seen.append(ch[0])
            if ch[0]=="row_latest":raise urllib.error.HTTPError(ch[6],403,"forbidden",{},None)
            return self.direct(ch)
        p,s=self.go(f,g=lambda:b"<bad/>")
        self.assertEqual(seen,[x[0] for x in DIRECT]);self.assertEqual(s["feed_requests_attempted"],8)
        self.assertEqual(s["channels"][0]["status"],"rejected_feed")
        self.assertEqual(next(x for x in s["channels"] if x["channel"]=="row_latest")["status"],"http_error")
        self.assertEqual(s["retained"],6)
    def test_cross_channel_overlap_not_event_dedupe(self):
        url="https://"+DIRECT[0][7][0]+"/"+DIRECT[0][0]
        p,s=self.go(g=lambda:self.rss(url))
        self.assertEqual(s["shared_cross_channel_urls"],1)
        self.assertEqual(s["distinct_retained_urls"],7)
        self.assertEqual(s["retained"],8)
    def test_out_of_scope_link(self):
        p,s=self.go(lambda ch:self.rss("https://example.invalid/outside") if ch[0]=="row_latest" else self.direct(ch))
        self.assertEqual(s["retained"],7)
        self.assertEqual(next(x for x in s["channels"] if x["channel"]=="row_latest")["counts"]["out_of_scope_link"],1)
    def test_gdelt_cap_preserves_denominator(self):
        xml="<rss><channel>"+"".join(f"<item><title>Synthetic {i}</title><link>https://example.invalid/{i}</link></item>" for i in range(200))+"</channel></rss>"
        rows,report=record_gdelt(xml.encode(),self.now)
        self.assertEqual((len(rows),report["counts"]["unique_valid"],report["counts"]["cap_excluded"]),(180,200,20))
    def test_private_output_no_overwrite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"output";p,s=self.go();portfolio.write_outputs(folder,p,s,version=VERSION)
            self.assertEqual(__import__("json").loads((folder/"manifest.json").read_bytes())["version"],VERSION)
            with self.assertRaises(FileExistsError):portfolio.write_outputs(folder,p,s,version=VERSION)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if not a.output or not a.reservation:p.error("reservation and output required")
    rid,head=gdelt.check_dispatch(os.environ,a.reservation.read_text())
    require(not a.output.exists(),"existing observation")
    os.umask(0o077)
    private,summary=observe(gdelt.fetch_once,portfolio.fetch_once,lambda:dt.datetime.now(gdelt.UTC),rid,head)
    portfolio.write_outputs(a.output,private,summary,version=VERSION)
    print(gdelt.json_bytes(summary).decode(),end="")

if __name__=="__main__":main()
