"""V59.6.1g: bounded independent newsroom metadata discovery, research only."""
import argparse
import datetime as dt
import os
from pathlib import Path
import urllib.error

from test_gdelt_discovery_pilot import UTC, FeedError, check_dispatch, json_bytes
from test_source_portfolio_pilot import (
    fetch_once, collect_rows, overlap, write_outputs, TIMEOUT, MAX_BYTES, MAX_LEADS,
)

VERSION = '59.6.1g'
# Exact publisher-declared links verified on official HTML. Coverage is a hint,
# not a category assignment or proof of independent origin.
CHANNELS = (
    ('row_latest', 'Rest of World', 'Cross-regional technology', 'en', 'newsroom', 'rss',
     'https://restofworld.org/feed/latest/',
     ('restofworld.org', 'www.restofworld.org'), 'Rest of World',
     'https://restofworld.org/platforms/'),
    ('mongabay_all', 'Mongabay', 'Environment / conservation / cross-regional', 'en', 'newsroom', 'rss',
     'https://news.mongabay.com/feed',
     ('news.mongabay.com',), 'Mongabay',
     'https://news.mongabay.com/'),
)
HELD = dict(channel='ips_headlines', family='Inter Press Service',
            coverage_hint='Global South / international', language_hint='en',
            role='newsroom', status='held_unconfirmed_exact_headlines_feed',
            requests_attempted=0, attribution='Inter Press Service',
            scope_reference='https://www.ipsnews.net/rss-feeds/',
            note='General site RSS declared; exact Headlines feed scope not confirmed.')

def link_scope(channel, markers):
    # Both sources offer feeds; retain link/date only for private discovery.
    # No blanket title, body, translation, or downstream model scope inferred.
    return 'publisher_feed_link_only'

def observe(fetch, now, run_id, head_sha):
    start = now()
    leads, reports = [], [dict(HELD)]
    for ch in CHANNELS:
        report = dict(channel=ch[0], family=ch[1], coverage_hint=ch[2],
                      language_hint=ch[3], role=ch[4], attribution=ch[8],
                      scope_reference=ch[9], requests_attempted=1)
        t = now()
        try:
            raw = fetch(ch)
            report['response_bytes'] = len(raw)
            items, counts, dates, scopes, total = collect_rows(
                raw, ch, start, scope_fn=link_scope)
            report.update(status='parsed' if items else 'parsed_empty', counts=counts,
                          declared_dates=dates, metadata_scope=scopes,
                          provider_reported_total=total)
            leads.extend(items)
        except urllib.error.HTTPError as e:
            report.update(status='http_error', http_status=e.code)
        except (TimeoutError, urllib.error.URLError, OSError) as e:
            report.update(status='network_failure', error_type=type(e).__name__)
        except FeedError as e:
            report.update(status='rejected_feed', reason=str(e))
        report['elapsed_seconds'] = round((now()-t).total_seconds(), 3)
        reports.append(report)
    summary = dict(version=VERSION, run_id=run_id, head_sha=head_sha,
                   collected_at_utc=start.isoformat(), finished_at_utc=now().isoformat(),
                   population='bounded additional newsroom metadata only; nonrepresentative and nonconcurrent with V59.6.1e',
                   limits=dict(requests=3, seconds=TIMEOUT, bytes=MAX_BYTES,
                               retained_per_channel=MAX_LEADS, window_hours=36),
                   feed_requests_attempted=sum(x['requests_attempted'] for x in reports),
                   publisher_page_requests=0, model_calls=0, selection_performed=False,
                   publication_authorized=False, source_ready_packets=0,
                   channels=reports, overlap=overlap(leads), retained=len(leads))
    assert len(reports)==3 and summary['feed_requests_attempted']==2
    assert len(leads)<=60 and all('title' not in x for x in leads)
    return {**summary, 'leads':leads}, summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--output',type=Path)
    p.add_argument('--reservation',type=Path)
    args=p.parse_args()
    if args.self_test:
        import unittest
        suite=unittest.defaultTestLoader.loadTestsFromName('test_independent_source_expansion_cases')
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
        return
    if not args.output or not args.reservation:
        p.error('specify --self-test or --output plus --reservation')
    run,head=check_dispatch(os.environ,args.reservation.read_text(encoding='utf-8'))
    if args.output.exists():
        raise SystemExit('Refusing to overwrite observation')
    os.umask(0o077)
    private,summary=observe(fetch_once,lambda:dt.datetime.now(UTC),run,head)
    write_outputs(args.output,private,summary,version=VERSION)
    print(json_bytes(summary).decode(),end='')

if __name__=='__main__':
    main()
