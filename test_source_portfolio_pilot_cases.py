"""Offline-only fixtures; no network requests."""
import datetime as dt
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from xml.sax.saxutils import escape
import test_source_portfolio_pilot as p

NOW=dt.datetime(2026,12,26,12,tzinfo=p.UTC)
FRESH='Sat, 26 Dec 2026 11:00:00 GMT'
def item(title='Test title', link='https://www.voanews.com/a/test/1.html', date=FRESH, author='VOA News'):
    return '<item><title>'+escape(title)+'</title><link>'+escape(link)+'</link><pubDate>'+date+'</pubDate><author>'+escape(author)+'</author><description>NEVER_SAVE_ME</description></item>'
def rss(*items):
    return ('<rss version="2.0"><channel>'+''.join(items)+'</channel></rss>').encode()
def uk(*rows):
    return json.dumps({'total':100,'results':rows}).encode()

class PilotContract(unittest.TestCase):
    def test_fixed_channels_and_family(self):
        self.assertEqual(len(p.CHANNELS),5)
        self.assertEqual(len({c[1] for c in p.CHANNELS}),4)
        self.assertEqual(len({c[6] for c in p.CHANNELS}),5)
        self.assertTrue(all(c[6].startswith('https://') for c in p.CHANNELS))
    def test_original_voa_title(self):
        leads,c,d,s,t=p.collect_rows(rss(item()),p.CHANNELS[0],NOW)
        self.assertEqual(leads[0]['title'],'Test title')
        self.assertFalse(leads[0]['original_text_ready'])
        self.assertEqual(c['retained_title'],1)
    def test_ambiguous_and_syndicated_link_only(self):
        leads,c,d,s,t=p.collect_rows(rss(item(author=''),item(title='Third party',link='https://www.voanews.com/a/2',author='Reuters')),p.CHANNELS[0],NOW)
        self.assertEqual(c['retained_link_only'],2)
        self.assertTrue(all('title' not in x for x in leads))
        self.assertEqual(s,{'voa_origin_unknown_link_only':1,'third_party_marker_link_only':1})
    def test_scope_url_and_duplicates(self):
        leads,c,*_=p.collect_rows(rss(item(),item(link='https://www.voanews.com/a/test/1.html#x'),item(link='https://unknown.com/a'),item(link='ftp://voanews.com/a')),p.CHANNELS[0],NOW)
        self.assertEqual((c['returned'],c['duplicate_url'],c['out_of_scope_link'],c['invalid_link'],c['retained']),(4,1,1,1,1))
    def test_window_and_cap_census(self):
        rows=[item(link=f'https://www.voanews.com/a/{n}') for n in range(35)]
        rows += [item(link='https://www.voanews.com/a/old',date='2026-12-20T12:00:00Z'),item(link='https://www.voanews.com/a/nozone',date='2026-12-26'),item(link='https://www.voanews.com/a/future',date='2026-12-27T12:00:00Z')]
        leads,c,d,*_=p.collect_rows(rss(*rows),p.CHANNELS[0],NOW)
        self.assertEqual((len(leads),c['cap_excluded'],c['outside_window']),(30,5,3))
        self.assertEqual(d['within_36h_declared_only'],35)
        self.assertEqual(d['timezone_unknown'],1)
    def test_invalid_title(self):
        leads,c,*_=p.collect_rows(rss(item(title='<b>markup</b>')),p.CHANNELS[0],NOW)
        self.assertEqual(c['invalid_title'],1)
    def test_uk_relative_and_total(self):
        leads,c,d,s,total=p.collect_rows(uk({'title':'Official','link':'/government/news/example','description':'NEVER_SAVE_ME','public_timestamp':'2026-12-26T11:30:00Z'}),p.CHANNELS[3],NOW)
        self.assertEqual(total,100)
        self.assertEqual(leads[0]['link'],'https://www.gov.uk/government/news/example')
        self.assertNotIn('description',leads[0])
    def test_uk_bad_shape(self):
        with self.assertRaises(p.FeedError):
            p.collect_rows(b'{"results":null}',p.CHANNELS[3],NOW)
    def test_hk_and_eu_official(self):
        for ch,url in [(p.CHANNELS[2],'https://www.info.gov.hk/gia/general/202612/1.htm'),(p.CHANNELS[4],'https://policy.trade.ec.europa.eu/news/a_en')]:
            with self.subTest(ch=ch[0]):
                leads,c,*_=p.collect_rows(rss(item(link=url,author='')),ch,NOW)
                self.assertEqual(c['retained_title'],1)
    def test_atom_published_not_updated(self):
        data=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>One</title><link href="https://policy.trade.ec.europa.eu/news/x"/><updated>2026-12-26T11:00:00Z</updated></entry><entry><title>Two</title><link href="https://policy.trade.ec.europa.eu/news/y"/><published>2026-12-26T11:00:00Z</published></entry></feed>'''
        leads,c,d,*_=p.collect_rows(data,p.CHANNELS[4],NOW)
        self.assertEqual((len(leads),d['missing']),(1,1))
    def test_reject_unsafe_oversize(self):
        for data in (b'<!DOCTYPE rss><rss/>',b'<garbage/>',b'x'*(p.MAX_BYTES+1)):
            with self.subTest(n=len(data)),self.assertRaises(p.FeedError):
                p.parse_rows(data,p.CHANNELS[0])
    def test_failure_no_retry_and_public_redaction(self):
        calls=[]
        def fetch(ch):
            calls.append(ch[0])
            if ch[0]=='voa_east_asia': return rss(item())
            if ch[0]=='voa_technology': raise urllib.error.HTTPError(ch[6],403,'fake',{},None)
            if ch[0]=='hk_isd_zh': raise TimeoutError()
            if ch[0]=='uk_press': return b'bad json'
            return rss()
        private,summary=p.observe(fetch,lambda:NOW,'123','a'*40)
        self.assertEqual(calls,[c[0] for c in p.CHANNELS])
        self.assertEqual([x['status'] for x in summary['channels']],['parsed','http_error','network_failure','rejected_feed','parsed_empty'])
        serialized=json.dumps(summary)
        for value in ('Test title','/a/test/1.html','NEVER_SAVE_ME','"leads"'):
            self.assertNotIn(value,serialized)
        self.assertNotIn('NEVER_SAVE_ME',json.dumps(private))
        self.assertEqual(summary['feed_requests_attempted'],5)
        self.assertEqual(summary['source_ready_packets'],0)
    def test_overlap_not_independent_origin(self):
        a=p.collect_rows(rss(item()),p.CHANNELS[0],NOW)[0]
        b=p.collect_rows(rss(item()),p.CHANNELS[1],NOW)[0]
        r=p.overlap(a+b)
        self.assertEqual(r['cross_channel_shared_urls'],1)
        self.assertEqual(r['cross_channel_shared_normalized_titles'],1)
        self.assertEqual(r['retained_records_by_family'],{'VOA':2})
        self.assertFalse(r['event_identity_verified'])
    def test_private_manifest_and_no_overwrite(self):
        x,y=p.observe(lambda c:uk() if c[5]=='uk' else rss(),lambda:NOW,'123','a'*40)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'out'
            p.write_outputs(out,x,y)
            m=json.loads((out/'manifest.json').read_bytes())
            import hashlib
            for n,v in m['files'].items():
                raw=(out/n).read_bytes()
                self.assertEqual(v,{'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)})
            with self.assertRaises(FileExistsError):
                p.write_outputs(out,x,y)
    def test_dispatch_guard(self):
        env=dict(GITHUB_ACTIONS='true',GITHUB_REF='refs/heads/dev/v58-writer',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',GITHUB_RUN_ID='123',GITHUB_SHA='a'*40)
        self.assertEqual(p.check_dispatch(env,'123\n'),('123','a'*40))
        with self.assertRaises(SystemExit):
            p.check_dispatch({**env,'GITHUB_RUN_ATTEMPT':'2'},'123\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(env,'124\n')
    def test_fetch_once_exact_endpoints_and_limits(self):
        from unittest.mock import MagicMock, patch
        for ch in p.CHANNELS:
            response=MagicMock()
            response.__enter__.return_value=response
            response.geturl.return_value=ch[6]
            response.status=200
            response.headers={'Content-Encoding':'identity'}
            response.read.return_value=b'fixture'
            opener=MagicMock()
            opener.open.return_value=response
            with patch.object(p.urllib.request,'build_opener',return_value=opener):
                self.assertEqual(p.fetch_once(ch),b'fixture')
            opener.open.assert_called_once()
            self.assertEqual(opener.open.call_args.args[0].full_url,ch[6])
            self.assertEqual(opener.open.call_args.kwargs['timeout'],20)
            response.read.assert_called_once_with(p.MAX_BYTES+1)
    def test_fetch_rejects_redirect_encoding_large(self):
        from unittest.mock import MagicMock, patch
        ch=p.CHANNELS[0]
        for url,encoding,body in [('https://other.example','identity',b'x'),(ch[6],'gzip',b'x'),(ch[6],'identity',b'x'*(p.MAX_BYTES+1))]:
            response=MagicMock()
            response.__enter__.return_value=response
            response.geturl.return_value=url
            response.status=200
            response.headers={'Content-Encoding':encoding}
            response.read.return_value=body
            opener=MagicMock()
            opener.open.return_value=response
            with patch.object(p.urllib.request,'build_opener',return_value=opener), self.assertRaises(p.FeedError):
                p.fetch_once(ch)
            opener.open.assert_called_once()
