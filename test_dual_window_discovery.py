"""V59.6.1h: bounded dual-window newsroom discovery, not editorial selection."""
import argparse
from collections import Counter
import datetime as dt
import os
from pathlib import Path
import urllib.error

from test_gdelt_discovery_pilot import UTC, FeedError, check_dispatch, json_bytes, declared_time, link_identity
from test_source_portfolio_pilot import (
    fetch_once, parse_rows, overlap, write_outputs, TIMEOUT, MAX_BYTES, MAX_LEADS,
)
from test_independent_source_expansion import CHANNELS as PRIOR_CHANNELS

VERSION = '59.6.1h'
CONTEXT_HOURS = 168
FRESH = 'within_36h_declared_only'
CONTEXT = 'over_36h_within_7d_declared_only'
OLDER = 'older_than_7d'
DATE_STATES = ('missing','invalid','timezone_unknown','future',FRESH,CONTEXT,OLDER)
CHANNELS = (
    PRIOR_CHANNELS[0],
    ('ips_general', 'Inter Press Service', 'Global South / international', 'en', 'newsroom', 'rss',
     'https://www.ipsnews.net/feed/', ('www.ipsnews.net','ipsnews.net'),
     'Inter Press Service', 'https://www.ipsnews.net/rss-feeds/'),
)
HELD = dict(channel='mongabay_all', family='Mongabay',
            coverage_hint='Environment / conservation / cross-regional',
            language_hint='en', role='newsroom', requests_attempted=0,
            status='held_unconfirmed_canonical_redirect_target', attribution='Mongabay',
            scope_reference='https://news.mongabay.com/',
            note='Declared footer URL returned 301 in KU125; current HTML does not confirm target.')

def classify_date(value, observed):
    declared, state = declared_time(value, observed)
    if state == 'older_than_36h':
        age = observed - dt.datetime.fromisoformat(declared)
        state = CONTEXT if age <= dt.timedelta(hours=CONTEXT_HOURS) else OLDER
    return declared, state

def collect(raw, ch, observed):
    rows, total = parse_rows(raw, ch)
    counts = dict.fromkeys(('returned','invalid_link','out_of_scope_link','duplicate_url',
                            'unique_scoped_link','outside_both_windows','fresh_eligible',
                            'context_eligible','fresh_retained','context_retained',
                            'fresh_cap_excluded','context_cap_excluded','retained'), 0)
    dates = dict.fromkeys(DATE_STATES,0)
    seen = set()
    fresh, context = [], []
    for position, (_, link, date, _) in enumerate(rows, 1):
        counts['returned'] += 1
        identity = link_identity(link)
        if identity is None:
            counts['invalid_link'] += 1
            continue
        host, canonical = identity
        if host not in ch[7]:
            counts['out_of_scope_link'] += 1
            continue
        if canonical in seen:
            counts['duplicate_url'] += 1
            continue
        seen.add(canonical)
        counts['unique_scoped_link'] += 1
        declared, state = classify_date(date, observed)
        dates[state] += 1
        if state not in (FRESH, CONTEXT):
            counts['outside_both_windows'] += 1
            continue
        lead = dict(channel=ch[0],family=ch[1],position=position,
                    language_hint=ch[3],coverage_hint=ch[2],role=ch[4],
                    link=canonical,declared_date_utc=declared,age_bucket=state,
                    scope='publisher_feed_link_only',publication_time_verified=False,
                    original_text_ready=False)
        (fresh if state==FRESH else context).append(lead)
    # Preserve feed position within each age lane. Prioritize every fresh eligible
    # lead before contextual retention; one shared cap, never editorial ranking.
    leads = (fresh+context)[:MAX_LEADS]
    retained = Counter(x['age_bucket'] for x in leads)
    counts.update(fresh_eligible=len(fresh),context_eligible=len(context),
                  fresh_retained=retained[FRESH],context_retained=retained[CONTEXT],
                  fresh_cap_excluded=len(fresh)-retained[FRESH],
                  context_cap_excluded=len(context)-retained[CONTEXT],retained=len(leads))
    assert counts['returned']==sum(counts[k] for k in ('invalid_link','out_of_scope_link','duplicate_url','unique_scoped_link'))
    assert counts['unique_scoped_link']==sum(dates.values())==sum(counts[k] for k in ('outside_both_windows','fresh_eligible','context_eligible'))
    assert counts['fresh_eligible']==dates[FRESH] and counts['context_eligible']==dates[CONTEXT]
    assert counts['retained']==counts['fresh_retained']+counts['context_retained']
    return leads,counts,dates,total

def observe(fetch,now,run_id,head_sha):
    start=now()
    leads,reports=[],[]
    for ch in CHANNELS:
        report=dict(channel=ch[0],family=ch[1],coverage_hint=ch[2],language_hint=ch[3],
                    role=ch[4],attribution=ch[8],scope_reference=ch[9],requests_attempted=1)
        t=now()
        try:
            raw=fetch(ch)
            report['response_bytes']=len(raw)
            items,counts,dates,total=collect(raw,ch,start)
            report.update(status='parsed' if items else 'parsed_empty',counts=counts,
                          declared_dates=dates,provider_reported_total=total)
            leads.extend(items)
        except urllib.error.HTTPError as e:
            report.update(status='http_error',http_status=e.code)
        except (TimeoutError,urllib.error.URLError,OSError) as e:
            report.update(status='network_failure',error_type=type(e).__name__)
        except FeedError as e:
            report.update(status='rejected_feed',reason=str(e))
        report['elapsed_seconds']=round((now()-t).total_seconds(),3)
        reports.append(report)
    reports.append(dict(HELD))
    summary=dict(version=VERSION,run_id=run_id,head_sha=head_sha,
                 collected_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
                 population='bounded dual-window newsroom metadata; not representative or editorial selection',
                 limits=dict(requests=3,seconds=TIMEOUT,bytes=MAX_BYTES,
                             retained_per_channel=MAX_LEADS,fresh_window_hours=36,
                             context_ceiling_hours=CONTEXT_HOURS),
                 feed_requests_attempted=sum(x['requests_attempted'] for x in reports),
                 publisher_page_requests=0,model_calls=0,selection_performed=False,
                 publication_authorized=False,source_ready_packets=0,
                 channels=reports,overlap=overlap(leads),retained=len(leads),
                 fresh_retained=sum(x['age_bucket']==FRESH for x in leads),
                 context_retained=sum(x['age_bucket']==CONTEXT for x in leads))
    assert summary['feed_requests_attempted']==2 and len(leads)<=60
    assert summary['retained']==summary['fresh_retained']+summary['context_retained']
    return {**summary,'leads':leads},summary

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--output',type=Path)
    p.add_argument('--reservation',type=Path)
    args=p.parse_args()
    if args.self_test:
        import unittest
        suite=unittest.defaultTestLoader.loadTestsFromName('test_dual_window_discovery_cases')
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
