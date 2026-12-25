import hashlib,json,unittest,tempfile
import datetime as dt
from pathlib import Path
from unittest.mock import patch,MagicMock
import urllib.error
import test_source_readiness_pilot as p

HK=dict(id='H1',role='public_service',family='HK ISD',position=1,channel='hk_isd_zh',link='https://www.info.gov.hk/gia/general/202612/25/P2026122500453.htm',target='https://www.info.gov.hk/gia/general/202612/25/P2026122500453.htm',title='測試公告',date='2026-12-25')
UK=dict(id='U1',role='international_statement',family='GOV.UK',position=2,channel='uk_press',link='https://www.gov.uk/government/news/example',target='https://www.gov.uk/api/content/government/news/example',title='Joint statement',date='2026-12-25')
HK_BODY='本公告內容是測試資料，提供不同公共服務資訊及具體安排以供閱讀。'*4
UK_BODY='This is a synthetic public information paragraph for testing original source extraction. '*3
def hk(title='測試公告',date='2026年12月25日',body_id='contentBody',extra=''):
    return f'<html><head><title>{title}</title>{extra}</head><body><div id="{body_id}">{HK_BODY}</div><p>{date}</p></body></html>'.encode()
def uk(path='/government/news/example',title='Joint statement',date='2026-12-25T12:00:00Z',body=UK_BODY):
    return json.dumps({'base_path':path,'title':title,'first_published_at':date,'details':{'body':'<p>'+body+'</p>'}}).encode()
class TestPilot(unittest.TestCase):
    def test_hk_scoped(self):
        a=p.assess(HK,hk(),{})
        self.assertEqual(a['status'],'readable_identity_matched')
        self.assertFalse(a['original_packet_ready'])
        self.assertNotIn(HK_BODY,json.dumps(a,ensure_ascii=False))
    def test_uk_scoped(self):
        a=p.assess(UK,uk(),{})
        self.assertEqual(a['status'],'readable_identity_matched')
        self.assertNotIn(UK_BODY,json.dumps(a))
    def test_wrong_identity(self):
        for spec,raw in [(HK,hk(title='不同公告')),(HK,hk(date='2026年12月24日')),(UK,uk(path='/government/news/other')),(UK,uk(title='Other')),(UK,uk(date='2026-12-24'))]:
            with self.subTest(spec=spec['id']),self.assertRaises(p.FeedError): p.assess(spec,raw,{})
    def test_no_whole_page_fallback(self):
        with self.assertRaises(p.FeedError): p.assess(HK,hk(body_id='other'),{})
    def test_directives_and_exception(self):
        for spec,raw,h in [(HK,hk(),{'X-Robots-Tag':'noarchive'}),(HK,hk(extra='<meta name="robots" content="nosnippet">'),{}),(UK,uk(body=UK_BODY+' All rights reserved'),{})]:
            with self.assertRaises(p.FeedError): p.assess(spec,raw,h)
    def test_robot_disallowed_no_hk_calls(self):
        calls=[]
        def get(url):
            calls.append(url)
            if url==p.ROBOTS:return b'User-agent: *\nDisallow: /gia/',{}
            return uk(),{}
        a,b=p.observe([HK,UK],get,lambda:dt.datetime(2026,12,26,tzinfo=p.UTC),'123','a'*40)
        self.assertEqual(calls,[p.ROBOTS,UK['target']])
        self.assertEqual(a['cases'][0]['reason'],'robots_unavailable_or_disallowed')
        self.assertNotIn(HK['link'],json.dumps(b))
    def test_robots_failure(self):
        def get(url):
            if url==p.ROBOTS:raise TimeoutError()
            return uk(),{}
        a,_=p.observe([HK,UK],get,lambda:dt.datetime(2026,12,26,tzinfo=p.UTC),'123','a'*40)
        self.assertEqual(a['requests_attempted'],2)
    def test_one_attempt_no_retry(self):
        calls=[]
        def get(url):
            calls.append(url)
            if url==p.ROBOTS:return b'User-agent: *\nDisallow:',{}
            if url==HK['target']:raise urllib.error.HTTPError(url,403,'fixture',{},None)
            return uk(),{}
        a,b=p.observe([HK,UK],get,lambda:dt.datetime(2026,12,26,tzinfo=p.UTC),'123','a'*40)
        self.assertEqual(calls,[p.ROBOTS,HK['target'],UK['target']])
        self.assertEqual(a['counts'],{'http_error':1,'readable_identity_matched':1})
        self.assertEqual(b['source_ready_packets'],0)
    def test_parent_hash_rejected(self):
        with self.assertRaises(p.FeedError):p.freeze(b'{}')
    def test_freeze_fixed_exact_positions(self):
        rows=[]
        for id,ch,pos,role in p.SELECTION:
            s=HK if ch=='hk_isd_zh' else UK
            rows.append(dict(channel=ch,position=pos,title=s['title'],link=s['link'],family=s['family'],declared_date_utc=s['date']))
        rows.extend([{'channel':'other','position':i} for i in range(29)])
        raw=json.dumps(dict(run_id=p.PARENT_RUN,head_sha=p.PARENT_HEAD,leads=rows)).encode()
        with patch.object(p,'PARENT_HASH',hashlib.sha256(raw).hexdigest()):
            result=p.freeze(raw)
        self.assertEqual([r['id'] for r in result],['H1','H2','U1'])
    def test_fetch_exact(self):
        response=MagicMock();response.__enter__.return_value=response;response.geturl.return_value=HK['target'];response.status=200;response.headers={};response.read.return_value=b'x'
        opener=MagicMock();opener.open.return_value=response
        with patch.object(p.urllib.request,'build_opener',return_value=opener):self.assertEqual(p.fetch(HK['target']),(b'x',{}))
        opener.open.assert_called_once();response.read.assert_called_once_with(p.MAX_BYTES+1)
    def test_archive_manifest(self):
        a,b=p.observe([HK,UK],lambda url:(b'User-agent: *\nDisallow:',{}) if url==p.ROBOTS else (hk(),{}) if url==HK['target'] else (uk(),{}),lambda:dt.datetime(2026,12,26,tzinfo=p.UTC),'123','a'*40)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out';p.write_outputs(out,a,b)
            m=json.loads((out/'manifest.json').read_bytes())
            for n,v in m['files'].items():
                raw=(out/n).read_bytes();self.assertEqual(v,dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
            with self.assertRaises(FileExistsError):p.write_outputs(out,a,b)
