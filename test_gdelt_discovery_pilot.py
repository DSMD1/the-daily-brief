"""V59.6.1b: one bounded GDELT GAL RSS observation; research only.

No article fetch, model call, content/description persistence, or selection.
RSS date is an unverified declared timestamp, never proof of publication.
"""
import argparse
import datetime as dt
import email.utils
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

VERSION = '59.6.1b'
ENDPOINT = 'https://data.gdeltproject.org/gdeltv3/gal/feed.rss'
ATTRIBUTION = {'name': 'The GDELT Project', 'url': 'https://www.gdeltproject.org/',
               'dataset': 'GDELT Article List RSS', 'endpoint': ENDPOINT}
MAX_BYTES = 3_000_000
MAX_LEADS = 180
TIMEOUT = 20
UTC = dt.timezone.utc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class FeedError(Exception):
    pass


def timeout_handler(*_):
    raise TimeoutError('wall_clock_limit')


def fetch_once():
    # No proxy, cookies, authentication, fallback, or redirect following.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    req = urllib.request.Request(ENDPOINT, headers={
        'User-Agent': 'TheDailyBrief-DiscoveryPilot/1.0', 'Accept-Encoding': 'identity',
        'Accept': 'application/rss+xml, application/xml, text/xml'})
    previous = signal.signal(signal.SIGALRM, timeout_handler)
    signal.setitimer(signal.ITIMER_REAL, TIMEOUT)
    try:
        with opener.open(req, timeout=TIMEOUT) as response:
            if response.geturl() != ENDPOINT or response.status != 200:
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


def link_identity(link):
    if not link or len(link) > 2048 or re.search(r'[\s\x00-\x1f\x7f]', link):
        return None
    try:
        p = urllib.parse.urlsplit(link)
        host = p.hostname
        if p.scheme not in ('http', 'https') or not host or p.username is not None or p.password is not None:
            return None
        # Only DNS-like public article link metadata; no IP literals or localhost.
        host = host.encode('idna').decode('ascii').lower()
        if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', host) or '.' not in host:
            return None
        if not re.search(r'[a-z]', host.rsplit('.', 1)[-1]) or '..' in host:
            return None
        port = p.port
        if port is not None and port != (443 if p.scheme == 'https' else 80):
            return None
        return host, urllib.parse.urlunsplit((p.scheme, host, p.path or '/', p.query, ''))
    except (ValueError, UnicodeError):
        return None


def declared_time(value, observed):
    if not value or not value.strip():
        return None, 'missing'
    try:
        try:
            parsed = email.utils.parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None, 'timezone_unknown'
        parsed = parsed.astimezone(UTC)
        delta = observed - parsed
        if delta < dt.timedelta(0):
            status = 'future'
        elif delta > dt.timedelta(hours=36):
            status = 'older_than_36h'
        else:
            status = 'within_36h_declared_only'
        return parsed.isoformat(), status
    except (ValueError, TypeError, OverflowError):
        return None, 'invalid'


def parse_feed(raw, observed):
    if len(raw) > MAX_BYTES:
        raise FeedError('response_limit')
    try:
        xml = raw.decode('utf-8-sig', errors='strict')
    except UnicodeError as e:
        raise FeedError('encoding') from e
    if '\x00' in xml or re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', xml, re.I):
        raise FeedError('unsafe_xml')
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise FeedError('invalid_xml') from e
    channels = root.findall('channel')
    if root.tag != 'rss' or len(channels) != 1:
        raise FeedError('invalid_rss')
    counts = dict(items=0, invalid_metadata=0, duplicate_urls=0, unique_valid=0,
                  cap_excluded=0, retained=0, declared_date_status={k: 0 for k in (
                      'missing', 'invalid', 'timezone_unknown', 'future', 'older_than_36h',
                      'within_36h_declared_only')})
    seen, leads = set(), []
    for position, item in enumerate(channels[0].findall('item'), 1):
        counts['items'] += 1
        title = (item.findtext('title') or '').strip()
        link = (item.findtext('link') or '').strip()
        identity = link_identity(link)
        if not title or len(title) > 512 or re.search(r'[\x00-\x1f\x7f]', title) or identity is None:
            counts['invalid_metadata'] += 1
            continue
        domain, canonical = identity
        if canonical in seen:
            counts['duplicate_urls'] += 1
            continue
        seen.add(canonical)
        counts['unique_valid'] += 1
        if len(leads) >= MAX_LEADS:
            counts['cap_excluded'] += 1
            continue
        declared, date_status = declared_time(item.findtext('pubDate'), observed)
        counts['declared_date_status'][date_status] += 1
        leads.append({'lead_id': hashlib.sha256(canonical.encode()).hexdigest(),
                      'feed_position': position, 'title': title, 'url': link,
                      'domain': domain, 'declared_date_utc': declared,
                      'date_status': date_status, 'publication_time_verified': False})
    counts['retained'] = len(leads)
    assert counts['items'] == counts['invalid_metadata'] + counts['duplicate_urls'] + counts['unique_valid']
    assert counts['unique_valid'] == counts['retained'] + counts['cap_excluded']
    assert sum(counts['declared_date_status'].values()) == counts['retained']
    return leads, counts


def observation(fetch, now, run_id, head_sha):
    observed = now()
    base = {'version': VERSION, 'run_id': run_id, 'head_sha': head_sha,
            'attribution': ATTRIBUTION, 'collected_at_utc': observed.isoformat(),
            'population': 'GDELT GAL rolling discovery feed; not ordinary V2 collector',
            'feed_requests_attempted': 1, 'publisher_page_requests': 0, 'model_calls': 0,
            'selection_performed': False, 'publication_authorized': False,
            'date_semantics': 'declared RSS timestamp only; publication unverified',
            'limits': {'response_bytes': MAX_BYTES, 'seconds': TIMEOUT, 'retained_leads': MAX_LEADS}}
    leads = []
    try:
        raw = fetch()
        leads, counts = parse_feed(raw, observed)
        base.update(status='parsed' if leads else 'parsed_empty', response_bytes=len(raw), counts=counts)
    except urllib.error.HTTPError as e:
        base.update(status='http_error', http_status=e.code)
    except (TimeoutError, urllib.error.URLError, OSError) as e:
        base.update(status='network_failure', error_type=type(e).__name__)
    except FeedError as e:
        base.update(status='rejected_feed', reason=str(e))  # fixed internal codes only
    base['finished_at_utc'] = now().isoformat()
    base['actual_article_publication_verified'] = 0
    private = {**base, 'leads': leads}
    # No per-item URLs, names, titles, IDs, dates, excerpts, or raw feed in public output.
    summary = {**base, 'unique_retained_domains': len({x['domain'] for x in leads})}
    return private, summary


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')


def write_outputs(output, private, summary):
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    files = {'discovery-private.json': json_bytes(private), 'discovery-summary.json': json_bytes(summary)}
    manifest = {'version': VERSION, 'run_id': private['run_id'], 'head_sha': private['head_sha'],
                'files': {name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                          for name, data in files.items()}, 'publication_authorized': False}
    files['manifest.json'] = json_bytes(manifest)
    for name, data in files.items():
        with (output / name).open('xb') as f:
            f.write(data)
    return manifest


def check_dispatch(env, reservation):
    run = env.get('GITHUB_RUN_ID', '')
    head = env.get('GITHUB_SHA', '')
    if (env.get('GITHUB_ACTIONS') != 'true' or env.get('GITHUB_REF') != 'refs/heads/dev/v58-writer'
            or env.get('GITHUB_EVENT_NAME') != 'workflow_dispatch' or env.get('GITHUB_RUN_ATTEMPT') != '1'
            or not re.fullmatch(r'[0-9]+', run) or not re.fullmatch(r'[a-f0-9]{40}', head)
            or reservation != run + '\n'):
        raise SystemExit('Refusing non-reserved or non-first manual dispatch')
    return run, head


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--reservation', type=Path)
    args = parser.parse_args()
    if args.self_test:
        import unittest
        suite = unittest.defaultTestLoader.loadTestsFromName('test_gdelt_discovery_pilot_cases')
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
        return
    if args.output is None or args.reservation is None:
        parser.error('specify --self-test or --output plus --reservation')
    run, head = check_dispatch(os.environ, args.reservation.read_text(encoding='utf-8'))
    if args.output.exists():
        raise SystemExit('Refusing to overwrite observation')
    os.umask(0o077)
    private, summary = observation(fetch_once, lambda: dt.datetime.now(UTC), run, head)
    write_outputs(args.output, private, summary)
    print(json_bytes(summary).decode(), end='')


if __name__ == '__main__':
    main()
