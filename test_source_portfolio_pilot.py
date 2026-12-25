"""V59.6.1e: fixed multi-channel metadata observation, never article/model calls."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from test_gdelt_discovery_pilot import (
    UTC, NoRedirect, FeedError, timeout_handler, link_identity, declared_time,
    json_bytes, check_dispatch,
)

VERSION = '59.6.1e'
MAX_BYTES, TIMEOUT, MAX_LEADS = 3_000_000, 20, 30
# Exact endpoints from official subscription links or previously verified GOV.UK API.
# Scope is metadata-only, not permission to acquire/transfer article bodies.
CHANNELS = (
    ('voa_east_asia', 'VOA', 'East Asia', 'en', 'newsroom', 'rss',
     'https://www.voanews.com/api/zobo_l-vomx-tpepvmv',
     ('voanews.com', 'www.voanews.com'), 'Voice of America; original-only title retention',
     'https://www.voanews.com/p/5338.html'),
    ('voa_technology', 'VOA', 'Technology', 'en', 'newsroom', 'rss',
     'https://www.voanews.com/api/zyritl-vomx-tpettmq',
     ('voanews.com', 'www.voanews.com'), 'Voice of America; original-only title retention',
     'https://www.voanews.com/p/5338.html'),
    ('hk_isd_zh', 'HK ISD', 'Hong Kong', 'zh-Hant', 'official', 'rss',
     'https://www.info.gov.hk/gia/rss/general_zh.xml',
     ('www.info.gov.hk', 'info.gov.hk'), 'HKSAR Government / Information Services Department / DATA.GOV.HK',
     'https://data.gov.hk/en/terms-and-conditions'),
    ('uk_press', 'GOV.UK', 'United Kingdom', 'en', 'official', 'uk',
     'https://www.gov.uk/api/search.json?filter_format=press_release&order=-public_timestamp&count=50&fields=title,link,public_timestamp',
     ('www.gov.uk',), 'Crown copyright / GOV.UK; OGL v3.0 except as indicated',
     'https://www.gov.uk/help/terms-conditions'),
    ('eu_trade', 'EU Commission', 'Trade policy / EU', 'en', 'official', 'rss',
     'https://policy.trade.ec.europa.eu/node/2/rss_en',
     ('policy.trade.ec.europa.eu', 'ec.europa.eu', 'commission.europa.eu'),
     'European Union / European Commission; CC BY 4.0 for EU-owned material except as indicated',
     'https://commission.europa.eu/legal-notice_en'),
)
DATE_STATES = ('missing', 'invalid', 'timezone_unknown', 'future',
               'older_than_36h', 'within_36h_declared_only')
COUNTS = ('returned', 'invalid_link', 'out_of_scope_link', 'duplicate_url',
          'unique_scoped_link', 'outside_window', 'invalid_title',
          'cap_excluded', 'retained', 'retained_link_only', 'retained_title')

def fetch_once(channel):
    endpoint = channel[6]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    req = urllib.request.Request(endpoint, headers={
        'User-Agent': 'TheDailyBrief-SourcePortfolioPilot/1.0',
        'Accept-Encoding': 'identity',
        'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml, application/json',
    })
    previous = signal.signal(signal.SIGALRM, timeout_handler)
    signal.setitimer(signal.ITIMER_REAL, TIMEOUT)
    try:
        with opener.open(req, timeout=TIMEOUT) as response:
            if response.geturl() != endpoint or response.status != 200:
                raise FeedError('unexpected_response')
            if response.headers.get('Content-Encoding', 'identity').lower().strip() != 'identity':
                raise FeedError('unexpected_content_encoding')
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise FeedError('response_limit')
        return raw
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)

def text_value(value):
    return value.strip() if isinstance(value, str) else ''

def parse_rows(raw, channel):
    if len(raw) > MAX_BYTES:
        raise FeedError('response_limit')
    try:
        decoded = raw.decode('utf-8-sig')
    except UnicodeError as e:
        raise FeedError('encoding') from e
    if channel[5] == 'uk':
        try:
            data = json.loads(decoded)
        except ValueError as e:
            raise FeedError('invalid_json') from e
        if not isinstance(data, dict) or not isinstance(data.get('results'), list):
            raise FeedError('invalid_uk_results')
        result = []
        for row in data['results']:
            if not isinstance(row, dict):
                result.append(('', '', '', ''))
                continue
            link = text_value(row.get('link'))
            if link.startswith('/') and not link.startswith('//'):
                link = urllib.parse.urljoin('https://www.gov.uk', link)
            result.append((text_value(row.get('title')), link,
                           text_value(row.get('public_timestamp')), ''))
        total = data.get('total')
        return result, total if type(total) is int and total >= len(result) else None
    if '\x00' in decoded or re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', decoded, re.I):
        raise FeedError('unsafe_xml')
    try:
        root = ET.fromstring(decoded)
    except ET.ParseError as e:
        raise FeedError('invalid_xml') from e
    if root.tag == 'rss' and len(root.findall('channel')) == 1:
        rows = []
        for row in root.find('channel').findall('item'):
            # No description/content/media values read or saved. Only author/supplier markers
            # are used transiently to resolve the metadata title scope.
            markers = ' '.join(text_value(el.text) for el in row
                               if el.tag.rsplit('}', 1)[-1] in ('author','creator','source','copyright','rights'))
            rows.append((text_value(row.findtext('title')), text_value(row.findtext('link')),
                         text_value(row.findtext('pubDate')), markers))
        return rows, None
    atom = '{http://www.w3.org/2005/Atom}'
    if root.tag == atom + 'feed':
        rows = []
        for row in root.findall(atom+'entry'):
            links = [el.get('href','') for el in row.findall(atom+'link')
                     if el.get('rel','alternate') == 'alternate']
            markers = ' '.join([text_value(row.findtext(atom+'author/'+atom+'name')),
                                text_value(row.findtext(atom+'rights'))])
            rows.append((text_value(row.findtext(atom+'title')), links[0] if len(links)==1 else '',
                         text_value(row.findtext(atom+'published')), markers))
        return rows, None
    raise FeedError('unsupported_feed_format')

def meta_scope(channel, markers):
    marker = markers.casefold()
    if re.search(r'\b(?:reuters|associated press|ap|afp|agence france.presse|getty)\b', marker):
        return 'third_party_marker_link_only'
    if channel[1] == 'VOA':
        # An explicit organizational creator is only a preliminary origin signal.
        if re.fullmatch(r'(?:voa(?: news)?|voice of america)(?:\s+(?:voa(?: news)?|voice of america))*', marker.strip()):
            return 'voa_declared_origin_title'
        return 'voa_origin_unknown_link_only'
    if channel[1] == 'EU Commission' and marker and not re.search(r'european (?:union|commission)|eu commission|dg trade', marker):
        return 'unconfirmed_marker_link_only'
    return 'official_channel_title'

def collect_rows(raw, channel, observed, *, scope_fn=meta_scope):
    rows, total = parse_rows(raw, channel)
    counts = dict.fromkeys(COUNTS, 0)
    dates = dict.fromkeys(DATE_STATES, 0)
    scopes = Counter()
    seen, leads = set(), []
    for position, (title, link, date, markers) in enumerate(rows, 1):
        counts['returned'] += 1
        identity = link_identity(link)
        if identity is None:
            counts['invalid_link'] += 1
            continue
        host, canonical = identity
        if host not in channel[7]:
            counts['out_of_scope_link'] += 1
            continue
        if canonical in seen:
            counts['duplicate_url'] += 1
            continue
        seen.add(canonical)
        counts['unique_scoped_link'] += 1
        declared, status = declared_time(date, observed)
        dates[status] += 1
        scope = scope_fn(channel, markers)
        scopes[scope] += 1
        if status != 'within_36h_declared_only':
            counts['outside_window'] += 1
            continue
        if scope.endswith('_title') and (not title or len(title)>512 or re.search(r'[\x00-\x1f\x7f<>]', title)):
            counts['invalid_title'] += 1
            continue
        if len(leads) >= MAX_LEADS:
            counts['cap_excluded'] += 1
            continue
        lead = {'channel':channel[0], 'family':channel[1], 'position':position,
                'language_hint':channel[3], 'coverage_hint':channel[2], 'role':channel[4],
                'link':canonical, 'declared_date_utc':declared, 'scope':scope,
                'publication_time_verified':False, 'original_text_ready':False}
        if scope.endswith('_title'):
            lead['title'] = title
            counts['retained_title'] += 1
        else:
            counts['retained_link_only'] += 1
        leads.append(lead)
    counts['retained'] = len(leads)
    assert counts['returned'] == sum(counts[x] for x in ('invalid_link','out_of_scope_link','duplicate_url','unique_scoped_link'))
    assert counts['unique_scoped_link'] == sum(dates.values()) == sum(scopes.values())
    assert counts['unique_scoped_link'] == sum(counts[x] for x in ('outside_window','invalid_title','cap_excluded','retained'))
    assert counts['retained'] == counts['retained_link_only'] + counts['retained_title']
    return leads, counts, dates, dict(scopes), total

def overlap(leads):
    urls, titles = defaultdict(set), defaultdict(set)
    for lead in leads:
        urls[lead['link']].add(lead['channel'])
        if 'title' in lead:
            normalized = unicodedata.normalize('NFKC', lead['title']).casefold()
            normalized = ''.join(ch for ch in normalized if ch.isalnum())
            if normalized:
                titles[normalized].add(lead['channel'])
    return {'distinct_retained_urls':len(urls),
            'cross_channel_shared_urls':sum(len(x)>1 for x in urls.values()),
            'cross_channel_shared_normalized_titles':sum(len(x)>1 for x in titles.values()),
            'retained_records_by_family':dict(Counter(x['family'] for x in leads)),
            'event_identity_verified':False, 'independent_origins_verified':False}

def observe(fetch, now, run_id, head_sha):
    start = now()
    leads, reports = [], []
    for ch in CHANNELS:
        report = dict(channel=ch[0], family=ch[1], coverage_hint=ch[2],
                      language_hint=ch[3], role=ch[4], attribution=ch[8],
                      scope_reference=ch[9], requests_attempted=1)
        t = now()
        try:
            raw = fetch(ch)
            report['response_bytes'] = len(raw)
            items, counts, dates, scopes, total = collect_rows(raw, ch, start)
            report.update(status='parsed' if items else 'parsed_empty', counts=counts,
                          declared_dates=dates, metadata_scope=scopes, provider_reported_total=total)
            leads.extend(items)
        except urllib.error.HTTPError as e:
            report.update(status='http_error', http_status=e.code)
        except (TimeoutError, urllib.error.URLError, OSError) as e:
            report.update(status='network_failure', error_type=type(e).__name__)
        except FeedError as e:
            report.update(status='rejected_feed', reason=str(e))
        report['elapsed_seconds'] = round((now()-t).total_seconds(), 3)
        reports.append(report)
    common = dict(version=VERSION, run_id=run_id, head_sha=head_sha,
                  collected_at_utc=start.isoformat(), finished_at_utc=now().isoformat(),
                  population='bounded source portfolio metadata; not ordinary collector or representative edition',
                  limits=dict(requests=5, seconds=TIMEOUT, bytes=MAX_BYTES,
                              retained_per_channel=MAX_LEADS, window_hours=36),
                  feed_requests_attempted=len(reports), publisher_page_requests=0,
                  model_calls=0, selection_performed=False, publication_authorized=False,
                  source_ready_packets=0, channels=reports, overlap=overlap(leads),
                  retained=len(leads))
    assert len(reports)==5 and len(leads)<=150
    return {**common,'leads':leads}, common

def write_outputs(output, private, summary, *, version=VERSION):
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    files = {name:json_bytes(data) for name,data in (
        ('discovery-private.json', private), ('discovery-summary.json', summary))}
    manifest = dict(version=version, run_id=private['run_id'], head_sha=private['head_sha'],
                    files={name:dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
                           for name,raw in files.items()}, publication_authorized=False)
    files['manifest.json'] = json_bytes(manifest)
    for name,raw in files.items():
        with (output/name).open('xb') as f:
            f.write(raw)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--output',type=Path)
    p.add_argument('--reservation',type=Path)
    args=p.parse_args()
    if args.self_test:
        import unittest
        if not unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromName('test_source_portfolio_pilot_cases')).wasSuccessful():
            raise SystemExit(1)
        return
    if not args.output or not args.reservation:
        p.error('specify --self-test or --output plus --reservation')
    run,head=check_dispatch(os.environ,args.reservation.read_text(encoding='utf-8'))
    if args.output.exists():
        raise SystemExit('Refusing to overwrite observation')
    os.umask(0o077)
    private,summary=observe(fetch_once,lambda:dt.datetime.now(UTC),run,head)
    write_outputs(args.output,private,summary)
    print(json_bytes(summary).decode(),end='')

if __name__=='__main__':
    main()
