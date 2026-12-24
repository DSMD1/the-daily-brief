"""V58.8.5: bounded direct official metadata lead lookup; no article/model calls."""
import argparse
from collections import Counter
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
from pathlib import Path

from test_event_driven_discovery import CASES, ref_key
from test_source_channel_probe import UTC, fetch, parse, timestamp

# Same two known-reference cases as V58.8.4. Their URLs are used only for scoring.
CASES = {c["id"]: c for c in CASES if c["gap"] == "primary_source"}
HK_FEEDS = {
    "hk_en": "https://www.info.gov.hk/gia/rss/general_en.xml",
    "hk_zh": "https://www.info.gov.hk/gia/rss/general_zh.xml",
}
UK_QUERY = "council house building fund"
TOP = 3
MAX_ROWS = 200


def uk_endpoint():
    # No known article URL, ID or full title in the query.
    return "https://www.gov.uk/api/search.json?" + urllib.parse.urlencode({
        "q": UK_QUERY, "filter_format": "press_release", "count": 50,
        "filter_public_timestamp": "from:" + CASES["UK_PRIMARY"]["start"],
        "fields": "title,link,public_timestamp",
    })


def valid_item_url(url, case):
    if not isinstance(url, str):
        return False
    try:
        p = urllib.parse.urlsplit(url)
        expected = ("info.gov.hk", "/gia/general/") if case["id"] == "HK_PRIMARY" else ("gov.uk", "/government/news/")
        return (p.scheme == "https" and p.hostname in (expected[0], "www." + expected[0])
                and p.port in (None, 443) and not p.username and not p.password
                and p.path.startswith(expected[1]))
    except ValueError:
        return False


def date_status(value, kind, start, now):
    t = timestamp(value, kind)
    if t is None or t.tzinfo is None:
        return "unknown", None
    t = t.astimezone(UTC)
    return ("in_window" if start <= t <= now else "outside_window"), t


def select_metadata(rows, case, kind, now):
    """Actual in-memory lookup; known reference is not consulted by ranking."""
    start = dt.datetime.fromisoformat(case["start"]).replace(tzinfo=UTC)
    counts = Counter(items=len(rows))
    candidates, observed = [], []
    for position, (title, link, published, _) in enumerate(rows[:MAX_ROWS], 1):
        if not isinstance(title, str) or not title.strip() or not valid_item_url(link, case):
            counts["invalid_or_off_channel"] += 1
            continue
        key = ref_key(link)
        if not key:
            counts["invalid_or_off_channel"] += 1
            continue
        dstatus, stamp = date_status(published, kind, start, now)
        matched = sum(bool(re.search(p, title, re.I)) for p in case["markers"])
        item = {"position": position, "key": key, "date": dstatus, "stamp": stamp, "marker_count": matched}
        observed.append(item)
        counts[dstatus] += 1
        if dstatus == "in_window" and matched >= 2:
            candidates.append(item)
    counts["inspected"] = min(len(rows), MAX_ROWS)
    counts["candidate_records"] = len(candidates)
    # Metadata hints only. Keep <=3 distinct links, no fill if no plausible event terms.
    candidates.sort(key=lambda x: (-x["marker_count"], -x["stamp"].timestamp(), x["position"]))
    selected, seen = [], set()
    for item in candidates:
        if item["key"] in seen:
            continue
        seen.add(item["key"])
        selected.append(item)
        if len(selected) == TOP:
            break
    return observed, selected, dict(counts)


def evaluate(rows, case, kind, now):
    observed, selected, counts = select_metadata(rows, case, kind, now)
    # Gold URLs used solely AFTER selection. Report IDs, dates and ranks only.
    known = {ref_key(u): i+1 for i, u in enumerate(case["refs"])}
    matches = [
        {"reference_id": known[x["key"]], "position": x["position"], "date": x["date"],
         "marker_count": x["marker_count"]}
        for x in observed if x["key"] in known
    ]
    shortlist = [
        {"rank": i, "position": x["position"], "marker_count": x["marker_count"],
         "known_reference_id": known.get(x["key"])}
        for i, x in enumerate(selected, 1)
    ]
    return {**counts, "status": "parsed", "known_reference_matches": matches,
            "known_reference_ids_any_date": sorted({x["reference_id"] for x in matches}),
            "known_reference_ids_in_window": sorted({x["reference_id"] for x in matches if x["date"] == "in_window"}),
            "known_reference_ids_shortlisted": sorted({x["known_reference_id"] for x in shortlist if x["known_reference_id"]}),
            "shortlisted": shortlist}


def snapshot():
    now = dt.datetime.now(UTC)
    result = {"version": "58.8.5", "run_id": os.environ.get("GITHUB_RUN_ID"),
              "head_sha": os.environ.get("GITHUB_SHA"), "observed_at_utc": now.isoformat(),
              "scope": "direct_official_metadata_only", "model_calls": 0, "article_page_fetches": 0,
              "actual_event_identity_verified": False, "writer_evidence_created": 0,
              "production_authorized": False, "channels": {}, "cases": {}}
    endpoints = [(name, url, "rss", "HK_PRIMARY") for name, url in HK_FEEDS.items()]
    endpoints.append(("uk_search", uk_endpoint(), "uk", "UK_PRIMARY"))
    for channel, url, kind, case_id in endpoints:
        try:
            data = fetch(url)
            rows = parse(data, kind)
            summary = evaluate(rows, CASES[case_id], kind, now)
            if kind == "uk":
                total = json.loads(data).get("total")
                if type(total) is int:
                    summary["api_reported_total"] = total
            result["channels"][channel] = {"case": case_id, **summary}
        except urllib.error.HTTPError as exc:
            result["channels"][channel] = {"case": case_id, "status": "http_error", "http_status": exc.code}
        except Exception as exc:
            result["channels"][channel] = {"case": case_id, "status": "failed", "error_type": type(exc).__name__}
    for case_id in CASES:
        reports = [r for r in result["channels"].values() if r["case"] == case_id]
        parsed = [r for r in reports if r["status"] == "parsed"]
        result["cases"][case_id] = {
            "parsed_channels": len(parsed), "attempted_channels": len(reports),
            "known_reference_ids_any_date": sorted({i for r in parsed for i in r["known_reference_ids_any_date"]}),
            "known_reference_ids_in_window": sorted({i for r in parsed for i in r["known_reference_ids_in_window"]}),
            "known_reference_ids_shortlisted": sorted({i for r in parsed for i in r["known_reference_ids_shortlisted"]}),
        }
    return result


def self_test():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=UTC)
    case = CASES["HK_PRIMARY"]
    link = case["refs"][0]
    rows = [
        ("Christmas cross-boundary transport", link, "Tue, 22 Dec 2026 12:00:00 GMT", "not retained"),
        ("Christmas cross-boundary transport", link, "Tue, 22 Dec 2026 12:00:00 GMT", "duplicate"),
        ("Christmas cross-boundary transport", "https://www.info.gov.hk.evil.invalid/gia/general/x", "Tue, 22 Dec 2026 12:00:00 GMT", ""),
        ("Christmas cross-boundary transport", case["refs"][1], "Tue, 22 Dec 2026 12:00:00", ""),
        ("Other unrelated report", "https://www.info.gov.hk/gia/general/x", "Tue, 22 Dec 2026 12:00:00 GMT", ""),
    ]
    result = evaluate(rows, case, "rss", now)
    assert result["known_reference_ids_any_date"] == [1, 2]
    assert result["known_reference_ids_in_window"] == [1]
    assert result["known_reference_ids_shortlisted"] == [1]
    assert len(result["shortlisted"]) == 1 and result["invalid_or_off_channel"] == 1
    assert result["unknown"] == 1
    altered = dict(case, refs=[])
    assert select_metadata(rows, case, "rss", now)[1] == select_metadata(rows, altered, "rss", now)[1]
    assert "Christmas" not in json.dumps(result) and "info.gov.hk" not in json.dumps(result)
    uk = CASES["UK_PRIMARY"]
    data = json.dumps({"results": [{"title": "Council house building fund 60bn", "link": urllib.parse.urlsplit(uk["refs"][0]).path,
                      "public_timestamp": "2026-12-17T12:00:00Z"}]}).encode()
    assert evaluate(parse(data, "uk"), uk, "uk", now)["known_reference_ids_shortlisted"] == [1]
    assert "17-december-2026" not in uk_endpoint()
    assert evaluate([], uk, "uk", now)["shortlisted"] == []
    assert not valid_item_url("https://user@www.gov.uk/government/news/example", uk)
    print("PASS: direct official metadata fixtures; reference IDs independent of ranking")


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
