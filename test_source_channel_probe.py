"""V58.8.1: bounded source discovery snapshot; no article fetch or model call."""
import argparse
import datetime as dt
import email.utils
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

UTC = dt.timezone.utc
LIMIT = 2 * 1024 * 1024
CHANNELS = {
    "hk_isd": ("https://www.info.gov.hk/gia/rss/general_zh.xml", "rss"),
    "tw_gov": ("https://www.gov.tw/govnews.json", "tw"),
    "uk_gov": ("https://www.gov.uk/api/search.json?filter_format=press_release&order=-public_timestamp&count=50&fields=title,link,description,public_timestamp", "uk"),
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "TheDailyBrief-SourceProbe/1.0", "Accept-Encoding": "identity"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("response_limit")
    return data


def parse(data, kind):
    if kind == "rss":
        if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
            raise ValueError("xml_declaration")
        root = ET.fromstring(data)
        if root.tag != "rss" or root.find("channel") is None:
            raise ValueError("invalid_feed")
        return [(x.findtext("title"), x.findtext("link"), x.findtext("pubDate"), x.findtext("description")) for x in root.findall("./channel/item")]
    obj = json.loads(data)
    items = obj if kind == "tw" else obj["results"]
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise ValueError("invalid_items")
    if kind == "tw":
        return [(x.get("title"), x.get("sourcelink"), x.get("createdate"), x.get("content")) for x in items]
    return [(x.get("title"), urllib.parse.urljoin("https://www.gov.uk", x["link"]) if isinstance(x.get("link"), str) and x["link"] else None, x.get("public_timestamp"), x.get("description")) for x in items]


def timestamp(value, kind):
    if not isinstance(value, str):
        return None
    try:
        if kind == "rss":
            return email.utils.parsedate_to_datetime(value)
        if kind == "tw":
            return dt.datetime.strptime(value, "%Y%m%dT%H%M%S")
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError, OverflowError):
        return None


def present(value):
    return isinstance(value, str) and bool(value.strip())


def summarize(rows, kind, now):
    counts = dict(items=len(rows), titles=0, https_links=0, http_links=0, duplicate_links=0,
                  dates_parsed=0, dates_without_timezone=0, future_dates=0,
                  within_36h=0, within_7d=0, nonempty_description_or_content_field=0)
    links = set()
    for title, link, date, desc in rows:
        counts["titles"] += present(title)
        if present(link):
            u = urllib.parse.urlsplit(link)
            if u.scheme in ("http", "https") and u.hostname:
                counts[u.scheme + "_links"] += 1
                counts["duplicate_links"] += link in links
                links.add(link)
        counts["nonempty_description_or_content_field"] += present(desc)
        t = timestamp(date, kind)
        if t is None:
            continue
        counts["dates_parsed"] += 1
        if t.tzinfo is None:
            counts["dates_without_timezone"] += 1
            continue  # Do not infer undocumented timestamp timezone.
        age = now - t.astimezone(UTC)
        if age < dt.timedelta(0):
            counts["future_dates"] += 1
        else:
            counts["within_36h"] += age <= dt.timedelta(hours=36)
            counts["within_7d"] += age <= dt.timedelta(days=7)
    return counts


def snapshot():
    now = dt.datetime.now(UTC)
    result = {"version": "58.8.1", "run_id": os.environ.get("GITHUB_RUN_ID"), "head_sha": os.environ.get("GITHUB_SHA"),
              "observed_at_utc": now.isoformat(), "model_calls": 0, "article_page_fetches": 0,
              "channels": {}}
    for name, (url, kind) in CHANNELS.items():
        try:
            data = fetch(url)
            rows = parse(data, kind)
            result["channels"][name] = {"status": "parsed", "bytes": len(data), **summarize(rows, kind, now)}
        except urllib.error.HTTPError as exc:
            result["channels"][name] = {"status": "http_error", "http_status": exc.code}
        except Exception as exc:
            # Never print response body, URL, or exception text.
            result["channels"][name] = {"status": "failed", "error_type": type(exc).__name__}
    return result


def self_test():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=UTC)
    rss = b"<rss><channel><item><title>x</title><link>https://example.org/x</link><pubDate>Thu, 24 Dec 2026 08:00:00 GMT</pubDate><description>y</description></item></channel></rss>"
    counts = summarize(parse(rss, "rss") * 2, "rss", now)
    assert counts["items"] == 2 and counts["duplicate_links"] == 1 and counts["within_36h"] == 2
    tw = b'[{"title":"x","sourcelink":"https://example.org/x","createdate":"20261224T080000"}]'
    counts = summarize(parse(tw, "tw"), "tw", now)
    assert counts["dates_without_timezone"] == 1 and counts["within_7d"] == 0 and counts["nonempty_description_or_content_field"] == 0
    uk = b'{"results":[{"title":"x","link":"/government/news/x","description":"y","public_timestamp":"2026-12-23T12:00:00Z"}]}'
    counts = summarize(parse(uk, "uk"), "uk", now)
    assert counts["https_links"] == 1 and counts["within_36h"] == 1
    assert summarize([], "uk", now)["items"] == 0
    try:
        parse(b"<!DOCTYPE rss><rss/>", "rss")
    except ValueError:
        pass
    else:
        raise AssertionError("unsafe XML was accepted")
    print("PASS: offline source probe fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif args.output:
        result = snapshot()
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
    else:
        parser.error("specify --self-test or --output")
