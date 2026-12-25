"""Synthetic V59.6.1b fixture tests; no live networking."""
import datetime as dt
import hashlib
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch
import xml.etree.ElementTree as ET

import test_gdelt_discovery_pilot as p

NOW = dt.datetime(2026, 12, 26, 12, tzinfo=dt.timezone.utc)
HEAD = 'a' * 40


def rss(rows):
    root = ET.Element('rss', version='2.0')
    channel = ET.SubElement(root, 'channel')
    for title, link, date in rows:
        item = ET.SubElement(channel, 'item')
        ET.SubElement(item, 'title').text = title
        ET.SubElement(item, 'link').text = link
        if date is not None:
            ET.SubElement(item, 'pubDate').text = date
        ET.SubElement(item, 'description').text = 'PRIVATE_DESCRIPTION_SENTINEL'
    return ET.tostring(root, encoding='utf-8')


class PilotTests(unittest.TestCase):
    def test_feed_order_and_no_body(self):
        leads, counts = p.parse_feed(rss([('Z', 'https://a.example/z', None), ('A', 'https://b.example/a', None)]), NOW)
        self.assertEqual([x['title'] for x in leads], ['Z', 'A'])
        self.assertEqual([x['feed_position'] for x in leads], [1, 2])
        self.assertNotIn('PRIVATE_DESCRIPTION_SENTINEL', json.dumps(leads))
        self.assertEqual(counts['retained'], 2)
        self.assertTrue(all(not x['publication_time_verified'] for x in leads))

    def test_exact_duplicate_fragment_host_and_port(self):
        leads, counts = p.parse_feed(rss([('x', 'https://NEWS.example:443/path#x', None), ('y', 'https://news.example/path#y', None)]), NOW)
        self.assertEqual(counts['duplicate_urls'], 1)
        self.assertEqual(leads[0]['url'], 'https://NEWS.example:443/path#x')

    def test_query_not_erased(self):
        leads, _ = p.parse_feed(rss([('a', 'https://a.example/?id=1', None), ('b', 'https://a.example/?id=2', None)]), NOW)
        self.assertEqual(len(leads), 2)
        self.assertNotEqual(leads[0]['lead_id'], leads[1]['lead_id'])

    def test_cap_and_full_census(self):
        rows = [('x', f'https://a.example/{i}', None) for i in range(185)] + [('x', 'https://a.example/184', None), ('', 'https://a.example/no-title', None)]
        leads, counts = p.parse_feed(rss(rows), NOW)
        self.assertEqual(len(leads), 180)
        self.assertEqual(counts['items'], 187)
        self.assertEqual(counts['unique_valid'], 185)
        self.assertEqual(counts['cap_excluded'], 5)
        self.assertEqual(counts['duplicate_urls'], 1)
        self.assertEqual(counts['invalid_metadata'], 1)
        self.assertEqual(leads[-1]['feed_position'], 180)

    def test_invalid_links_and_titles(self):
        rows = [('x', u, None) for u in ('javascript:alert(1)', '/relative', 'https://user:pw@a.example/', 'https://127.0.0.1/', 'https://localhost/', 'https://a.example:8080/', 'https://a.example/a b')]
        rows.extend([('', 'https://a.example/a', None), ('x'*513, 'https://a.example/b', None)])
        leads, counts = p.parse_feed(rss(rows), NOW)
        self.assertEqual(leads, [])
        self.assertEqual(counts['invalid_metadata'], len(rows))

    def test_date_states(self):
        rows = [('x', f'https://a.example/{i}', date) for i, date in enumerate((None, 'not a date', '2026-12-26T10:00:00', '2026-12-27T10:00:00Z', '2026-12-23T10:00:00Z', 'Sat, 26 Dec 2026 09:00:00 GMT'))]
        leads, counts = p.parse_feed(rss(rows), NOW)
        self.assertEqual([x['date_status'] for x in leads], ['missing','invalid','timezone_unknown','future','older_than_36h','within_36h_declared_only'])
        self.assertEqual(leads[-1]['declared_date_utc'], '2026-12-26T09:00:00+00:00')
        self.assertEqual(sum(counts['declared_date_status'].values()), 6)
        self.assertFalse(any(x['publication_time_verified'] for x in leads))

    def test_xml_dtd_entity_utf16_and_size(self):
        for raw in (b'<!DOCTYPE rss><rss/>', b'<!ENTITY x "y"><rss/>', '<rss/>'.encode('utf-16'), b'x'*(p.MAX_BYTES+1)):
            with self.subTest(size=len(raw)):
                with self.assertRaises(p.FeedError):
                    p.parse_feed(raw, NOW)

    def test_wrong_or_malformed_rss(self):
        for raw in (b'<html/>', b'<rss>', b'<rss><channel/><channel/></rss>', b'<rss/>'):
            with self.assertRaises(p.FeedError):
                p.parse_feed(raw, NOW)

    def test_empty_observation(self):
        fetch = MagicMock(return_value=rss([]))
        private, summary = p.observation(fetch, lambda: NOW, '1', HEAD)
        fetch.assert_called_once_with()
        self.assertEqual(summary['status'], 'parsed_empty')
        self.assertEqual(private['leads'], [])
        self.assertEqual(summary['feed_requests_attempted'], 1)

    def test_http_network_timeout_and_reject(self):
        events = [(urllib.error.HTTPError(p.ENDPOINT, 302, 'sensitive', {}, None), 'http_error'), (TimeoutError('sensitive'), 'network_failure'), (urllib.error.URLError('sensitive'), 'network_failure'), (p.FeedError('response_limit'), 'rejected_feed')]
        for error, status in events:
            fetch = MagicMock(side_effect=error)
            private, summary = p.observation(fetch, lambda: NOW, '1', HEAD)
            fetch.assert_called_once_with()
            self.assertEqual(summary['status'], status)
            self.assertEqual(private['leads'], [])
            self.assertNotIn('sensitive', json.dumps(summary))

    def test_public_summary_redaction(self):
        private, summary = p.observation(lambda: rss([('TITLE_SENTINEL','https://private.example/URL_SENTINEL',None)]), lambda: NOW, '1', HEAD)
        self.assertIn('TITLE_SENTINEL', json.dumps(private))
        for sentinel in ('TITLE_SENTINEL','URL_SENTINEL','private.example','PRIVATE_DESCRIPTION_SENTINEL','lead_id'):
            self.assertNotIn(sentinel, json.dumps(summary))
        self.assertNotIn('leads', summary)
        self.assertEqual(summary['unique_retained_domains'], 1)
        self.assertEqual(summary['publisher_page_requests'], 0)
        self.assertEqual(summary['model_calls'], 0)
        self.assertFalse(summary['selection_performed'])
        self.assertFalse(summary['publication_authorized'])
        self.assertEqual(summary['actual_article_publication_verified'], 0)

    def test_manifest_exact_bytes_and_no_overwrite(self):
        private, summary = p.observation(lambda: rss([]), lambda: NOW, '1', HEAD)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'output'
            manifest = p.write_outputs(root, private, summary)
            for name, record in manifest['files'].items():
                raw = (root/name).read_bytes()
                self.assertEqual(record, {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
            self.assertEqual(json.loads((root/'manifest.json').read_bytes()), manifest)
            with self.assertRaises(FileExistsError):
                p.write_outputs(root, private, summary)

    def test_dispatch_guards(self):
        env = dict(GITHUB_ACTIONS='true', GITHUB_REF='refs/heads/dev/v58-writer', GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_ID='123', GITHUB_SHA=HEAD)
        self.assertEqual(p.check_dispatch(env, '123\n'), ('123', HEAD))
        for key, value in [('GITHUB_ACTIONS','false'),('GITHUB_REF','refs/heads/main'),('GITHUB_EVENT_NAME','schedule'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_RUN_ID','x'),('GITHUB_SHA','bad')]:
            with self.assertRaises(SystemExit):
                p.check_dispatch({**env,key:value}, '123\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(env, '999\n')

    def test_no_redirect(self):
        self.assertIsNone(p.NoRedirect().redirect_request(None,None,302,'Found',{},'https://not-gdelt.example/'))

    def test_fetch_fixed_url_limits_and_single_open(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.geturl.return_value = p.ENDPOINT
        response.status = 200
        response.headers = {'Content-Encoding':'identity'}
        response.read.return_value = b'<rss><channel/></rss>'
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(p.urllib.request,'build_opener',return_value=opener):
            self.assertEqual(p.fetch_once(), response.read.return_value)
        opener.open.assert_called_once()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, p.ENDPOINT)
        self.assertEqual(opener.open.call_args.kwargs['timeout'],20)
        response.read.assert_called_once_with(p.MAX_BYTES+1)

    def test_fetch_reject_oversize_encoding_or_redirected_response(self):
        for url, encoding, body in [(p.ENDPOINT,'identity',b'x'*(p.MAX_BYTES+1)),(p.ENDPOINT,'gzip',b'x'),('https://other.example/','identity',b'x')]:
            response = MagicMock()
            response.__enter__.return_value=response
            response.geturl.return_value=url
            response.status=200
            response.headers={'Content-Encoding':encoding}
            response.read.return_value=body
            opener=MagicMock()
            opener.open.return_value=response
            with patch.object(p.urllib.request,'build_opener',return_value=opener):
                with self.assertRaises(p.FeedError):
                    p.fetch_once()
            opener.open.assert_called_once()

if __name__ == '__main__':
    unittest.main(verbosity=2)
