"""V58.8.2: discovery-only source roles and exact metadata overlap."""
import argparse
import datetime as dt
import json
import os
import unicodedata
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

from test_source_channel_probe import UTC, fetch, parse, summarize, timestamp

SOURCES = {
    "global_voices": ("https://globalvoices.org/feed/", "candidate"),
    "conversation_global": ("https://theconversation.com/global/home-page.atom", "candidate"),
    "bls_latest": ("https://www.bls.gov/feed/bls_latest.rss", "candidate"),
    "bbc_world": ("https://feeds.bbci.co.uk/news/world/rss.xml", "reference"),
    "bbc_business": ("https://feeds.bbci.co.uk/news/business/rss.xml", "reference"),
}
WINDOWS = {"36h": dt.timedelta(hours=36), "7d": dt.timedelta(days=7), "30d": dt.timedelta(days=30)}
ATOM = "{http://www.w3.org/2005/Atom}"


def parse_feed(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("xml_declaration")
    root = ET.fromstring(data)
    if root.tag == "rss":
        return "rss", parse(data, "rss")
    if root.tag != ATOM + "feed":
        raise ValueError("unknown_feed")
    rows = []
    for entry in root.findall(ATOM + "entry"):
        link = next((x.get("href") for x in entry.findall(ATOM + "link")
                     if x.get("rel", "alternate") == "alternate"), None)
        # Do not silently equate updated with original publication time.
        rows.append((entry.findtext(ATOM + "title"), link,
                     entry.findtext(ATOM + "published"),
                     entry.findtext(ATOM + "summary")))
    return "atom", rows


def title_key(title):
    if not isinstance(title, str):
        return ""
    return "".join(c for c in unicodedata.normalize("NFKC", title).casefold() if c.isalnum())


def url_key(link):
    if not isinstance(link, str):
        return ""
    try:
        u = urllib.parse.urlsplit(link)
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            return ""
        return urllib.parse.urlunsplit((u.scheme, u.netloc.lower(), u.path, u.query, ""))
    except ValueError:
        return ""


def eligible(rows, kind, now, window):
    selected = []
    for title, link, date, _ in rows:
        t = timestamp(date, kind)
        if t is None or t.tzinfo is None:
            continue
        if dt.timedelta(0) <= now - t.astimezone(UTC) <= window:
            k, u = title_key(title), url_key(link)
            if k and u:
                selected.append((k, u))
    return selected


def overlap(candidate, reference):
    ref_titles = {t for t, _ in reference}
    ref_urls = {u for _, u in reference}
    unique = set(candidate)
    return {
        "eligible_records": len(candidate),
        "unique_title_url_pairs": len(unique),
        "matches_exact_normalized_title": sum(t in ref_titles for t, _ in unique),
        "matches_exact_url": sum(u in ref_urls for _, u in unique),
        "matches_neither": sum(t not in ref_titles and u not in ref_urls for t, u in unique),
    }


def snapshot():
    now = dt.datetime.now(UTC)
    result = {"version": "58.8.2", "run_id": os.environ.get("GITHUB_RUN_ID"),
              "head_sha": os.environ.get("GITHUB_SHA"), "observed_at_utc": now.isoformat(),
              "model_calls": 0, "article_page_fetches": 0,
              "comparison_scope": "BBC World + Business RSS only; exact metadata, not event overlap",
              "channels": {}, "comparison": {}}
    parsed = {}
    for name, (endpoint, role) in SOURCES.items():
        try:
            data = fetch(endpoint)
            kind, rows = parse_feed(data)
            counts = summarize(rows, kind, now)
            counts["eligible_30d"] = len(eligible(rows, kind, now, WINDOWS["30d"]))
            result["channels"][name] = {"role": role, "status": "parsed",
                                        "format": kind, "bytes": len(data), **counts}
            parsed[name] = (kind, rows)
        except urllib.error.HTTPError as exc:
            result["channels"][name] = {"role": role, "status": "http_error", "http_status": exc.code}
        except Exception as exc:
            result["channels"][name] = {"role": role, "status": "failed", "error_type": type(exc).__name__}
    references = [name for name, (_, role) in SOURCES.items() if role == "reference"]
    for label in ("36h", "7d"):
        window = WINDOWS[label]
        ref_rows = [pair for name in references if name in parsed
                    for pair in eligible(parsed[name][1], parsed[name][0], now, window)]
        complete = all(name in parsed for name in references)
        result["comparison"][label] = {
            "reference_status": "complete" if complete and ref_rows else "incomplete_or_empty",
            "reference_eligible_records": len(ref_rows), "candidates": {}}
        for name, (_, role) in SOURCES.items():
            if role == "candidate" and name in parsed:
                rows = eligible(parsed[name][1], parsed[name][0], now, window)
                result["comparison"][label]["candidates"][name] = (
                    overlap(rows, ref_rows) if complete and ref_rows else
                    {"eligible_records": len(rows), "overlap": None})
    return result


def self_test():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=UTC)
    rss = b"<rss><channel><item><title>Test News!</title><link>https://example.org/x</link><pubDate>Thu, 24 Dec 2026 10:00:00 GMT</pubDate><description>x</description></item></channel></rss>"
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>test news</title><link href="https://example.org/y"/><published>2026-12-24T11:00:00Z</published><summary>x</summary></entry><entry><title>old</title><link href="https://example.org/z"/><updated>2026-12-24T11:00:00Z</updated></entry></feed>"""
    rk, rr = parse_feed(rss)
    ak, ar = parse_feed(atom)
    refs = eligible(rr, rk, now, WINDOWS["36h"])
    cand = eligible(ar, ak, now, WINDOWS["36h"])
    assert len(refs) == len(cand) == 1
    assert overlap(cand, refs)["matches_exact_normalized_title"] == 1
    assert overlap(cand, refs)["matches_exact_url"] == 0
    assert overlap([("different", "https://example.org/x")], refs)["matches_exact_url"] == 1
    assert overlap([("different", "https://example.org/z")], refs)["matches_neither"] == 1
    assert overlap(cand * 2, refs)["unique_title_url_pairs"] == 1
    assert not eligible(ar, ak, now + dt.timedelta(days=8), WINDOWS["7d"])
    assert not url_key("https://user:pass@example.org/x")
    try:
        parse_feed(b"<!DOCTYPE rss><rss/>")
    except ValueError:
        pass
    else:
        raise AssertionError("unsafe XML accepted")
    print("PASS: complementary source fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif args.output:
        result = snapshot()
        output = json.dumps(result, indent=2) + "\n"
        args.output.write_text(output, encoding="utf-8")
        print(output)
    else:
        parser.error("specify --self-test or --output")
