"""V58.8.3 shadow metadata routing; never modifies edition or creates evidence."""
import argparse
from collections import Counter
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
from pathlib import Path

from evidence_selection_rules import screen
from test_source_channel_probe import CHANNELS, UTC, fetch, parse, timestamp
from test_complementary_source_probe import SOURCES, parse_feed, title_key, url_key

# Roles are channel/search intent, NOT authority, permissions or event relation.
REGISTRY = {
    "rthk_local": ("https://rthk.hk/rthk/news/rss/c_expressnews_clocal.xml", "feed", "core", {"rthk.hk"}),
    "bbc_world": (SOURCES["bbc_world"][0], "feed", "core", {"bbc.com", "bbc.co.uk"}),
    "bbc_business": (SOURCES["bbc_business"][0], "feed", "core", {"bbc.com", "bbc.co.uk"}),
    "hk_isd": (*CHANNELS["hk_isd"], "primary_lead", {"info.gov.hk"}),
    "uk_gov": (*CHANNELS["uk_gov"], "primary_lead", {"gov.uk"}),
    "tw_gov": (*CHANNELS["tw_gov"], "discovery_only", set()),
    "conversation_global": (SOURCES["conversation_global"][0], "feed", "background_lead", {"theconversation.com"}),
}
GAPS = {"primary_source": "primary_lead", "context": "background_lead"}
PER_CORE = 3
PER_TARGET = 2


def host_allowed(url, domains):
    host = urllib.parse.urlsplit(url).hostname or ""
    return not domains or any(host == d or host.endswith("." + d) for d in domains)


def prepare(rows, kind, channel, role, domains, now):
    counters = Counter()
    clean, seen = [], set()
    for title, link, date, _ in rows:
        counters["items"] += 1
        t, u = title_key(title), url_key(link)
        if not t or not u or not host_allowed(u, domains):
            counters["invalid_or_off_channel_metadata"] += 1
            continue
        if u in seen:
            counters["duplicate_url"] += 1
            continue
        seen.add(u)
        stamp = timestamp(date, kind)
        if stamp is None or stamp.tzinfo is None:
            counters["unknown_publication_time"] += 1
            if role == "discovery_only":
                counters["discovery_only_unknown_time"] += 1
            continue
        age = now - stamp.astimezone(UTC)
        if role == "discovery_only":
            counters["discovery_only_dated"] += 1
            continue
        window = dt.timedelta(days=7) if role == "background_lead" else dt.timedelta(hours=36)
        if not dt.timedelta(0) <= age <= window:
            counters["outside_window"] += 1
            continue
        # No descriptions, bodies, raw content, or real metadata emitted.
        clean.append({"channel": channel, "role": role, "title": title, "url": u,
                      "published_at": stamp.astimezone(UTC).isoformat()})
    counters["eligible"] = len(clean)
    return clean, dict(counters)


def rank(anchor, pool):
    # Use existing source_department lexical screening (metadata only).
    # Exclude identical URLs; retain at most one URL per target.
    seen = {anchor["url"]}
    candidates = []
    for c in pool:
        if c["url"] in seen or c["role"] not in GAPS.values():
            continue
        seen.add(c["url"])
        s = screen({"title": c["title"]}, [{"title": anchor["title"]}])
        if s["tier"] == "priority":
            candidates.append({**c, "score": s["score"]})
    return sorted(candidates, key=lambda c: (-c["score"], c["url"]))


def compare(anchor, pool, gap):
    # A: role-agnostic lexical ranking. B: route to requested role; don't fill a missing role.
    ranked = rank(anchor, pool)
    expected = GAPS[gap]
    a = ranked[:PER_TARGET]
    b = [c for c in ranked if c["role"] == expected][:PER_TARGET]
    # Candidate links are only research leads; even a close title can be a different episode.
    return a, b


def run_shadow(by_channel):
    # Auditable deterministic recent samples, NOT editorially selected Essentials.
    anchors, seen = [], set()
    for channel, (_, _, role, _) in REGISTRY.items():
        if role != "core":
            continue
        ordered = sorted(by_channel.get(channel, []), key=lambda x: (x["published_at"], x["url"]), reverse=True)
        chosen = []
        for r in ordered:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            chosen.append(r)
            if len(chosen) == PER_CORE:
                break
        anchors.extend(chosen)
    pool = [r for channel, rows in by_channel.items() if REGISTRY[channel][2] in GAPS.values() for r in rows]
    metrics = {}
    for gap, role in GAPS.items():
        totals = Counter()
        per_core = {}
        for anchor in anchors:
            a, b = compare(anchor, pool, gap)
            counts = Counter(
                targets=1, a_leads=len(a), a_role_matched=sum(c["role"] == role for c in a),
                b_leads=len(b), b_role_matched=sum(c["role"] == role for c in b),
                a_has_match=int(any(c["role"] == role for c in a)),
                b_has_match=int(bool(b)), b_no_lead=int(not b),
                b_new_exact_urls=len({c["url"] for c in b} - {c["url"] for c in a}))
            totals.update(counts)
            per_core.setdefault(anchor["channel"], Counter()).update(counts)
        metrics[gap] = {"totals": dict(totals), "by_core_channel": {k: dict(v) for k, v in per_core.items()}}
    return {"sampled_anchors": len(anchors), "sampled_anchors_by_channel": dict(Counter(a["channel"] for a in anchors)),
            "sidecar_eligible_leads_before_target_match": dict(Counter(r["channel"] for r in pool)),
            "gap_comparisons": metrics}


def snapshot():
    now = dt.datetime.now(UTC)
    results = {"version": "58.8.3", "run_id": os.environ.get("GITHUB_RUN_ID"),
               "head_sha": os.environ.get("GITHUB_SHA"), "observed_at_utc": now.isoformat(),
               "scope": "shadow_metadata_only", "model_calls": 0, "article_page_fetches": 0,
               "actual_event_identity_verified": False, "editorial_utility_verified": False,
               "production_authorized": False, "writer_evidence_created": 0, "channels": {}}
    by_channel = {}
    for channel, (endpoint, kind, role, domains) in REGISTRY.items():
        try:
            data = fetch(endpoint)
            fmt, rows = parse_feed(data) if kind == "feed" else (kind, parse(data, kind))
            clean, counts = prepare(rows, fmt, channel, role, domains, now)
            by_channel[channel] = clean
            results["channels"][channel] = {"status": "parsed", "role": role, **counts}
        except urllib.error.HTTPError as exc:
            results["channels"][channel] = {"status": "http_error", "role": role, "http_status": exc.code}
        except Exception as exc:
            results["channels"][channel] = {"status": "failed", "role": role, "error_type": type(exc).__name__}
    results["all_channels_parsed"] = len(by_channel) == len(REGISTRY)
    results["shadow"] = run_shadow(by_channel)
    return results


def self_test():
    now = dt.datetime(2026, 12, 24, 12, tzinfo=UTC)
    def row(role, title, key):
        return {"channel": role, "role": role, "title": title, "url": "https://example.invalid/" + key,
                "published_at": now.isoformat()}
    anchor = row("core", "Harbor council approves midnight ferry timetable", "a")
    context1 = row("background_lead", "Harbor council approves midnight ferry timetable", "b")
    context2 = row("background_lead", "Harbor council approves midnight ferry timetable analysis", "c")
    # An intentionally ambiguous official headline: role does not prove the same episode.
    primary = row("primary_lead", "Harbor ferry timetable notice", "d")
    duplicate = dict(primary)
    unrelated = row("primary_lead", "Mountain football champions", "e")
    discovery = row("discovery_only", anchor["title"], "f")
    pool = [context1, context2, primary, duplicate, unrelated, discovery, anchor]
    a, b = compare(anchor, pool, "primary_source")
    assert {x["url"] for x in a} == {context1["url"], context2["url"]}
    assert b == [next(x for x in rank(anchor, pool) if x["url"] == primary["url"])]
    assert compare(anchor, [context1, context2], "primary_source")[1] == []
    assert len(compare(anchor, pool, "context")[1]) == 2
    assert compare(anchor, [unrelated, discovery, anchor], "primary_source") == ([], [])
    records = [("Example", "https://example.invalid/a", "20261224T100000", None)]
    rows, counts = prepare(records, "tw", "tw_gov", "discovery_only", set(), now)
    assert not rows and counts["discovery_only_unknown_time"] == 1
    rows, counts = prepare([("x", "https://evil.invalid/a", "2026-12-24T10:00:00Z", None)],
                           "atom", "conversation_global", "background_lead", {"theconversation.com"}, now)
    assert not rows and counts["invalid_or_off_channel_metadata"] == 1
    assert run_shadow({})["sampled_anchors"] == 0
    print("PASS: shadow routing fixtures; relevance and evidence intentionally unverified")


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
