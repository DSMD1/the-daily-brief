"""V58.4.5: paired metadata diagnostic; unchanged production collection."""
import argparse
import json
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
from urllib.error import HTTPError
import collect_news_v2 as collector
import extract_article as ex
import test_writer_direct_source_fresh as old
import test_writer_multisource_fresh as multi
import test_writer_fresh_acquisition as acquisition

VERSION = "58.4.5"
EARLIEST = datetime.fromisoformat("2026-12-19T00:07:12+00:00")
PINS = {"candidate-plan.json":"2d4e0211a05c06faf90c4bdd427be8b36aa4b7e0fd6db0980e0926124cc09c14",
        "fresh-acquisition.json":"38b0a6f98398374f36ae5a308088f3eaa5ba61f3db65758ebf7e8e42dd9fe992"}
# Endpoint discovery: https://www.theguardian.com/help/feeds
# https://www.scmp.com/rss ; https://e.vnexpress.net/rss ; https://en.antaranews.com/rss
# Availability and article suitability are NOT assumed.
FEEDS = [
    ("國際","The Guardian","theguardian.com","https://www.theguardian.com/world/rss"),
    ("商業經濟","The Guardian","theguardian.com","https://www.theguardian.com/business/rss"),
    ("香港","South China Morning Post","scmp.com","https://www.scmp.com/rss/2/feed"),
    ("中國","South China Morning Post","scmp.com","https://www.scmp.com/rss/4/feed"),
    ("國際","South China Morning Post","scmp.com","https://www.scmp.com/rss/5/feed"),
    ("東南亞","VnExpress","vnexpress.net","https://e.vnexpress.net/rss/news.rss"),
    ("國際","VnExpress","vnexpress.net","https://e.vnexpress.net/rss/world.rss"),
    ("東南亞","ANTARA","antaranews.com","https://en.antaranews.com/rss/latest-news.xml"),
]
FEED_HTTP_LIMIT=40
PER_FEED=30

def time_gate(now):
    old.need(now>=EARLIEST,"Wait until 2026-12-19 08:07:12 HKT for the next collection cycle")

def history_index(args):
    history=multi.prior_index(args.history,args.previous)
    files={}
    for name,pin in PINS.items():
        raw=(Path(args.latest)/name).read_bytes()
        old.need(old.sha(raw)==pin,"V58.4.4 archive pin mismatch")
        files[name]=json.loads(raw)
    plan,acq=(files[k] for k in PINS)
    old.need(plan["snapshot_sha256"]==acq["snapshot_sha256"] and acq["metrics"]["acquisition_complete"] is True,"V58.4.4 identity")
    members={m["candidate_id"]:m["article"] for g in plan["groups"] for m in g["members"]}
    old.need(len(members)==len(acq["rows"])==4,"V58.4.4 census")
    for r in acq["rows"]:
        old.need(members[r["candidate_id"]]==r["article"],"Historical article drift")
        for u in sorted({r[k] for k in ("original_url","resolved_url","attempted_url") if r[k]}):
            history.append({"event":r["group_id"],"url":u,"title":r["article"]["title"],"body_sha256":r["text_sha256"]})
    return history

def parse_feed(xml,feed,at):
    cat,source,domain,_=feed
    # Reject DTD/entity declarations rather than processing untrusted expansion.
    old.need("<!doctype" not in xml.lower() and "<!entity" not in xml.lower(),"Unsafe XML")
    root=ET.fromstring(xml)
    old.need(root.tag=="rss","Expected RSS")
    items=root.findall("./channel/item")
    rows=[]; seen=set(); rejected=Counter()
    # Scan at most 100 feed records; take first 30 admissible distinct URLs.
    for item in items[:100]:
        title=collector.clean(item.findtext("title"))
        url=(item.findtext("link") or "").strip()
        try:
            pub=parsedate_to_datetime(item.findtext("pubDate"))
            if pub.tzinfo is None:raise ValueError("missing timezone")
        except (ValueError,TypeError,AttributeError,OverflowError):
            rejected["invalid_date"]+=1;continue
        if not at-timedelta(hours=36)<=pub<=at+timedelta(hours=1):
            rejected["outside_window"]+=1;continue
        if not title or not ex.allowed(url) or multi.outlet(url)!=domain:
            rejected["invalid_or_external_url"]+=1;continue
        key=collector.url_key(url)
        if key in seen:
            rejected["duplicate_url"]+=1;continue
        seen.add(key)
        rows.append(dict(category=cat,source=source,title=title,url=url,published_at=pub.isoformat(),summary=""))
        if len(rows)>=PER_FEED:break
    return rows,{"feed_items":len(items),"accepted":len(rows),"rejected":dict(rejected)}

def fetch_sidecar(at):
    budget=acquisition.Budget()
    def bounded(url,limit):
        old.need(budget.calls<FEED_HTTP_LIMIT,"Feed budget exhausted")
        return budget.fetch(url,limit)
    results=[]; rows=[]
    ex.robots.cache_clear()
    with patch.object(ex,"fetch_once",bounded):
        for feed in FEEDS:
            start=budget.calls
            detail={"publisher":feed[1],"feed":feed[3]}
            try:
                xml,resolved=ex.read_page(feed[3])
                old.need(multi.outlet(resolved)==feed[2],"Feed redirected to other outlet")
                batch,stats=parse_feed(xml,feed,at)
                rows.extend(batch); detail.update(status="ok",**stats)
            except Exception as e:
                detail.update(status="failed",reason=type(e).__name__,http_status=e.code if isinstance(e,HTTPError) else None)
            detail["http_calls"]=budget.calls-start
            results.append(detail)
    return rows,results,budget.calls

def merge(snapshot,rows):
    all_rows=list(snapshot["articles"])
    urls={collector.url_key(a["url"]) for a in all_rows}
    titles={collector.title_key(a["title"],a["source"]) for a in all_rows if old.direct(a)}
    added=[]
    for a in rows:
        u=collector.url_key(a["url"]); t=collector.title_key(a["title"],a["source"])
        # Do not mistake a Google wrapper for an available direct article.
        if u in urls or t in titles:continue
        urls.add(u);titles.add(t);added.append(a)
    return {"collected_at":snapshot["collected_at"],"articles":all_rows+added},added

def outlets(snapshot):
    return dict(sorted(Counter(multi.outlet(a["url"]) for a in snapshot["articles"] if old.direct(a)).items()))

def pair_plan(snapshot,rows,history):
    expanded,added=merge(snapshot,rows)
    a,am=multi.select(snapshot,history);b,bm=multi.select(expanded,history)
    urls={x["url"] for x in added}
    def keys(groups):
        return {tuple(sorted(m["article"]["url"] for m in g["members"])) for g in groups}
    metrics={"baseline":{**am,"outlets":outlets(snapshot)},
             "expanded":{**bm,"outlets":outlets(expanded)},
             "added_direct_urls":len(added),"new_group_signatures":len(keys(b)-keys(a)),
             "expanded_groups_using_added_urls":sum(any(m["article"]["url"] in urls for m in g["members"]) for g in b)}
    return expanded,a,b,metrics

def run(args):
    time_gate(datetime.now(timezone.utc))
    history=history_index(args)
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    raw,snapshot,meta=old.collect_frozen(out)
    at=datetime.fromisoformat(snapshot["collected_at"]);time_gate(at)
    rows,feeds,feed_calls=fetch_sidecar(at)
    old.write_json(out/"sidecar-feed-observations.json",{"rows":rows,"feeds":feeds,"http_calls":feed_calls})
    expanded,a,b,metrics=pair_plan(snapshot,rows,history)
    old.write_json(out/"expanded-snapshot.json",expanded)
    plan={"version":VERSION,**meta,"snapshot_sha256":old.sha(raw),
          "expanded_snapshot_sha256":old.sha((out/"expanded-snapshot.json").read_bytes()),
          "sampling_policy":multi.POLICY,"selection_metrics":metrics["expanded"],"comparison":metrics,
          "baseline_groups":a,"groups":b,"source_evidence_authorized":False,"publication_authorized":False}
    old.write_json(out/"candidate-plan.json",plan)
    # No retrieval of baseline-only groups: only expanded frozen ranking,
    # even if coverage is zero or endpoint failures occur. No replacement.
    def save(observed,calls,complete):
        s=multi.summary(plan,observed,calls,complete)
        s.update(version=VERSION,comparison=metrics,feed_http_calls=feed_calls,
                 feed_http_ceiling=FEED_HTTP_LIMIT,sidecar_feeds=feeds,
                 baseline_body_retrieval_performed=False)
        old.write_json(out/"fresh-acquisition.json",{"version":VERSION,"snapshot_sha256":plan["snapshot_sha256"],
            "candidate_plan_sha256":old.sha((out/"candidate-plan.json").read_bytes()),"rows":observed,"metrics":s})
        old.write_json(out/"fresh-summary.json",s)
    old.acquire_plan(b,[x for x in expanded["articles"] if old.direct(x)],history,acquisition.Budget(),save)
    print((out/"fresh-summary.json").read_text())

class Tests(unittest.TestCase):
    def setUp(self):
        self.snapshot=multi.Tests().snapshot()
        self.at=datetime.fromisoformat(self.snapshot["collected_at"])
        self.feed=FEEDS[0]
    def test_parser(self):
        xml="<rss><channel><item><title>Bridge opens</title><link>https://www.theguardian.com/world/bridge</link><pubDate>Fri, 18 Dec 2026 13:00:00 GMT</pubDate></item><item><title>Wrong</title><link>https://bbc.com/test</link><pubDate>Fri, 18 Dec 2026 13:00:00 GMT</pubDate></item></channel></rss>"
        rows,stats=parse_feed(xml,self.feed,self.at)
        self.assertEqual(len(rows),1);self.assertEqual(stats["rejected"]["invalid_or_external_url"],1)
        self.assertEqual(rows[0]["summary"],"")
    def test_unsafe_xml(self):
        with self.assertRaises(ValueError):parse_feed("<!DOCTYPE rss><rss/>",self.feed,self.at)
    def test_old_date(self):
        rows,stats=parse_feed("<rss><channel><item><title>Old</title><link>https://www.theguardian.com/old</link><pubDate>Mon, 14 Dec 2026 13:00:00 GMT</pubDate></item></channel></rss>",self.feed,self.at)
        self.assertEqual(rows,[]);self.assertEqual(stats["rejected"]["outside_window"],1)
    def test_pair(self):
        self.snapshot["articles"]=self.snapshot["articles"][:1]
        a=dict(self.snapshot["articles"][0],source="The Guardian",url="https://www.theguardian.com/world/bridge")
        expanded,base,aug,m=pair_plan(self.snapshot,[a,a],[])
        self.assertEqual(len(base),0);self.assertEqual(len(aug),1);self.assertEqual(m["added_direct_urls"],1)
        self.assertEqual(m["expanded_groups_using_added_urls"],1)
        self.assertEqual(len(self.snapshot["articles"]),1)
    def test_wrapper_not_duplicate(self):
        a=self.snapshot["articles"][0]
        self.snapshot["articles"]=[dict(a,url="https://news.google.com/rss/articles/123")]
        self.assertEqual(len(merge(self.snapshot,[a])[1]),1)
    def test_same_title_direct_dedup(self):
        a=self.snapshot["articles"][0]
        self.assertEqual(merge(self.snapshot,[dict(a,url="https://bbc.co.uk/another")])[1],[])
    def test_gate(self):
        with self.assertRaises(ValueError):time_gate(EARLIEST-timedelta(seconds=1))
        time_gate(EARLIEST)
    def test_fixed_allowlist(self):
        self.assertEqual(len(FEEDS),8)
        self.assertTrue(all(ex.allowed(f[3]) and multi.outlet(f[3])==f[2] for f in FEEDS))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true")
    p.add_argument("--preflight",action="store_true")
    for name in ("history","previous","latest","output"):p.add_argument("--"+name)
    args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    elif args.preflight:time_gate(datetime.now(timezone.utc));history_index(args)
    else:run(args)
