"""V58.8.4: paired search-metadata benchmark, no source pages or model calls."""
import argparse
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
from pathlib import Path

from test_source_channel_probe import UTC, fetch, timestamp
from test_source_locator import bing_destination
from test_complementary_source_probe import url_key
import xml.etree.ElementTree as ET

# Analyst-selected known public reference anchors, NOT examples selected by the Writer.
CASES = [
    dict(id="HK_PRIMARY", gap="primary_source",
         query="Hong Kong Christmas cross-boundary transport arrangements December 2026",
         site="info.gov.hk", start="2026-12-20",
         refs=["https://www.info.gov.hk/gia/general/202612/22/P2026122100657.htm",
               "https://www.info.gov.hk/gia/general/202612/22/P2026122100657p.htm"],
         markers=[r"christmas|聖誕", r"cross.boundary|cross.border|跨境|過境",
                  r"transport|traffic|trip|交通|安排"]),
    dict(id="UK_PRIMARY", gap="primary_source",
         query="UK council house building 60 billion fund December 2026",
         site="gov.uk", start="2026-12-15",
         refs=["https://www.gov.uk/government/news/pm-announces-60bn-fund-for-biggest-council-house-building-revolution-in-40-years-17-december-2026"],
         markers=[r"council hous|council home", r"60\s?(?:bn|billion)|£60", r"fund|invest|build"]),
    dict(id="US_CONTEXT", gap="context",
         query="US consumer price index CPI seasonal adjustment methodology",
         site="bls.gov", start="2021-12-10",
         refs=["https://www.bls.gov/cpi/seasonal-adjustment/using-seasonally-adjusted-data.htm",
               "https://www.bls.gov/cpi/seasonal-adjustment/",
               "https://www.bls.gov/cpi/seasonal-adjustment/questions-and-answers.htm",
               "https://www.bls.gov/opub/hom/cpi/calculation.htm",
               "https://www.bls.gov/cpi/technical-notes/"],
         markers=[r"consumer price index|\bcpi\b", r"seasonal(?:ly)? adjust|seasonally adjusted"]),
]
ENGINES = ("google", "bing")
TOP = 10


def endpoint(engine, q, start, now):
    # Same public endpoints and query locale as test_source_discovery.external.
    if engine == "google":
        q = f"{q} after:{start.date()} before:{(now+dt.timedelta(days=1)).date()}"
        return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            dict(q=q, hl="en-US", gl="US", ceid="US:en"))
    if engine == "bing":
        return "https://www.bing.com/news/search?" + urllib.parse.urlencode(
            dict(q=q, format="rss", setlang="en-US"))
    raise ValueError("unknown engine")


def host(url):
    if not isinstance(url, str):
        return ""
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def under(url, site):
    h = host(url)
    return h == site or h.endswith("." + site)


def ref_key(url):
    if not url_key(url):
        return None
    p = urllib.parse.urlsplit(url)
    return host(url), p.path.rstrip("/") or "/"


def inspect_feed(data, case, now):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("xml_declaration")
    root = ET.fromstring(data)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("invalid_feed")
    items = root.findall("./channel/item")
    start = dt.datetime.fromisoformat(case["start"]).replace(tzinfo=UTC)
    known = {ref_key(u): i+1 for i, u in enumerate(case["refs"])}
    records, seen = [], set()
    for rank, item in enumerate(items[:TOP], 1):
        row = dict(rank=rank)
        title, link = item.findtext("title") or "", item.findtext("link") or ""
        k = url_key(link)
        if not title.strip() or not k:
            records.append({**row, "status": "invalid_metadata"})
            continue
        if k in seen:
            records.append({**row, "status": "duplicate_link"})
            continue
        seen.add(k)
        # Only parse an explicit Bing destination string; never follow wrapper or article links.
        direct = bing_destination(link) or link
        ref_id = known.get(ref_key(direct))
        source = item.find("source")
        publisher_url = source.get("url", "") if source is not None else ""
        t = timestamp(item.findtext("pubDate"), "rss")
        date = ("unknown" if t is None or t.tzinfo is None else
                "in_window" if start <= t.astimezone(UTC) <= now else "outside_window")
        records.append({**row, "status": "candidate",
                        "date": date, "title_marker_match": all(re.search(p, title, re.I) for p in case["markers"]),
                        "target_host_in_link": under(direct, case["site"]),
                        "target_host_in_source_metadata": under(publisher_url, case["site"]),
                        "known_reference_id": ref_id})
    valid = [r for r in records if r["status"] == "candidate"]
    # Distinguish exact known reference, role hints, and lexical criteria; don't infer semantic quality.
    def in_window(r): return r["date"] == "in_window"
    def match(r): return r["title_marker_match"] and (r["target_host_in_link"] or r["target_host_in_source_metadata"])
    return {"status": "parsed", "returned": len(items), "inspected": len(records),
            "valid_unique": len(valid), "in_window": sum(in_window(r) for r in valid),
            "marker_and_role_in_window": sum(in_window(r) and match(r) for r in valid),
            "known_reference_ids_any_date": sorted({r["known_reference_id"] for r in valid if r["known_reference_id"]}),
            "known_reference_ids_in_window": sorted({r["known_reference_id"] for r in valid if r["known_reference_id"] and in_window(r)}),
            "rows": records}


def snapshot():
    now = dt.datetime.now(UTC)
    out = {"version": "58.8.4", "run_id": os.environ.get("GITHUB_RUN_ID"),
           "head_sha": os.environ.get("GITHUB_SHA"), "observed_at_utc": now.isoformat(),
           "model_calls": 0, "article_page_fetches": 0, "source_role_is_evidence": False,
           "semantic_quality_verified": False, "production_authorized": False, "cases": {}}
    for i, case in enumerate(CASES):
        start = dt.datetime.fromisoformat(case["start"]).replace(tzinfo=UTC)
        arms = out["cases"][case["id"]] = {"gap": case["gap"], "arms": {}}
        # Alternate order by case; one ordinary and one site-targeted query per engine.
        for arm in (("A", "B") if i % 2 == 0 else ("B", "A")):
            q = case["query"] + (" site:" + case["site"] if arm == "B" else "")
            results = arms["arms"][arm] = {}
            for engine in ENGINES:
                try:
                    data = fetch(endpoint(engine, q, start, now))
                    results[engine] = inspect_feed(data, case, now)
                except urllib.error.HTTPError as exc:
                    results[engine] = {"status": "http_error", "http_status": exc.code}
                except Exception as exc:
                    results[engine] = {"status": "failed", "error_type": type(exc).__name__}
        for engine in ENGINES:
            a, b = (arms["arms"][arm][engine] for arm in ("A", "B"))
            if a["status"] == b["status"] == "parsed":
                arms.setdefault("paired", {})[engine] = {
                    "new_known_reference_ids_in_window": sorted(set(b["known_reference_ids_in_window"]) - set(a["known_reference_ids_in_window"])),
                    "lost_known_reference_ids_in_window": sorted(set(a["known_reference_ids_in_window"]) - set(b["known_reference_ids_in_window"])),
                    "marker_role_delta": b["marker_and_role_in_window"] - a["marker_and_role_in_window"]}
            else:
                arms.setdefault("paired", {})[engine] = {"status": "not_comparable"}
    return out


def self_test():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=UTC)
    case = CASES[0]
    xml = b"""<rss><channel>
    <item><title>Christmas cross-boundary transport</title><link>https://www.info.gov.hk/gia/general/202612/22/P2026122100657.htm</link><pubDate>Tue, 22 Dec 2026 12:00:00 GMT</pubDate></item>
    <item><title>Christmas cross-boundary transport</title><link>https://news.google.com/rss/articles/opaque</link><source url="https://www.info.gov.hk">Government</source><pubDate>Tue, 22 Dec 2026 13:00:00 GMT</pubDate></item>
    <item><title>Christmas cross-boundary transport</title><link>https://evil-info.gov.hk/example</link><pubDate>Tue, 22 Dec 2026 13:00:00 GMT</pubDate></item>
    <item><title>Other topic</title><link>https://www.info.gov.hk/other</link><pubDate>Tue, 22 Dec 2026 12:00:00 GMT</pubDate></item>
    </channel></rss>"""
    result = inspect_feed(xml, case, now)
    assert result["known_reference_ids_in_window"] == [1]
    assert result["marker_and_role_in_window"] == 2
    assert result["rows"][1]["target_host_in_source_metadata"] and result["rows"][1]["known_reference_id"] is None
    assert not result["rows"][2]["target_host_in_link"]
    assert not result["rows"][3]["title_marker_match"]
    assert ref_key("https://www.gov.uk/a?x=1") == ref_key("https://gov.uk/a")
    assert inspect_feed(xml, case, now - dt.timedelta(days=5))["known_reference_ids_in_window"] == []
    assert not ("Christmas" in json.dumps(result) or "info.gov.hk" in json.dumps(result))
    assert "site%3Ainfo.gov.hk" in endpoint("google", case["query"]+" site:info.gov.hk", now-dt.timedelta(days=4), now)
    try:
        inspect_feed(b"<!DOCTYPE rss><rss/>", case, now)
    except ValueError:
        pass
    else:
        raise AssertionError("unsafe XML accepted")
    print("PASS: paired metadata search fixtures")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.self_test:
        self_test()
    elif args.output:
        result = snapshot()
        output = json.dumps(result, indent=2) + "\n"
        args.output.write_text(output, encoding="utf-8")
        print(output)
    else:
        p.error("specify --self-test or --output")
