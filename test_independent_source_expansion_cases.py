"""Offline tests only; synthetic metadata, not publisher content."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from xml.sax.saxutils import escape

import test_independent_source_expansion as p

NOW=dt.datetime(2026,12,26,12,tzinfo=p.UTC)
FRESH='Sat, 26 Dec 2026 11:00:00 GMT'
def item(link, date=FRESH):
    return ('<item><title>DO_NOT_RETAIN_TITLE</title><link>'+escape(link)+'</link>'
            '<pubDate>'+date+'</pubDate><author>DO_NOT_RETAIN_AUTHOR</author>'
            '<description>DO_NOT_RETAIN_DESCRIPTION</description></item>')
def rss(*items):
    return ('<rss version="2.0"><channel>'+''.join(items)+'</channel></rss>').encode()
def collect(*rows):
    return p.collect_rows(rss(*rows),p.CHANNELS[0],NOW,scope_fn=p.link_scope)

class ExpansionContract(unittest.TestCase):
    def test_fixed_endpoints_and_held(self):
        self.assertEqual([c[6] for c in p.CHANNELS],
                         ['https://restofworld.org/feed/latest/','https://news.mongabay.com/feed'])
        self.assertEqual(p.HELD['channel'],'ips_headlines')
        self.assertEqual(p.HELD['requests_attempted'],0)
    def test_scope_dates_dedup(self):
        a='https://restofworld.org/a/1'
        leads,c,d,s,_=collect(item(a),item(a+'#dup'),item('https://other.test/a'),
                             item('blah'),item('https://restofworld.org/old','2026-12-20T12:00:00Z'),
                             item('https://restofworld.org/no-date',''),
                             item('https://restofworld.org/future','2026-12-27T12:00:00Z'))
        self.assertEqual((c['returned'],c['duplicate_url'],c['out_of_scope_link'],
                          c['invalid_link'],c['outside_window'],c['retained']),(7,1,1,1,3,1))
        self.assertEqual(d['missing'],1)
        self.assertEqual(d['older_than_36h'],1)
        self.assertEqual(d['future'],1)
        self.assertEqual(s,{'publisher_feed_link_only':4})
        self.assertEqual(c['retained_link_only'],1)
        self.assertFalse(leads[0]['original_text_ready'])
        self.assertNotIn('DO_NOT_RETAIN',json.dumps(leads))
    def test_cap(self):
        leads,c,*_=collect(*(item(f'https://restofworld.org/{n}') for n in range(40)))
        self.assertEqual((len(leads),c['cap_excluded']),(30,10))
    def test_no_retry_or_substitution(self):
        calls=[]
        def fetch(ch):
            calls.append(ch[0])
            if ch==p.CHANNELS[0]:
                raise urllib.error.HTTPError(ch[6],301,'fake redirect',{},None)
            return b'<html/>'
        private,summary=p.observe(fetch,lambda:NOW,'123','a'*40)
        self.assertEqual(calls,['row_latest','mongabay_all'])
        self.assertEqual([x['status'] for x in summary['channels']],
                         ['held_unconfirmed_exact_headlines_feed','http_error','rejected_feed'])
        self.assertEqual(summary['retained'],0)
        self.assertEqual(summary['feed_requests_attempted'],2)
        self.assertEqual(summary['publisher_page_requests'],0)
        self.assertEqual(summary['model_calls'],0)
        self.assertEqual(summary['source_ready_packets'],0)
        self.assertFalse(summary['publication_authorized'])
    def test_private_and_public_projection(self):
        private,summary=p.observe(lambda ch:rss(item('https://'+ch[7][0]+'/synthetic-lead')),
                                  lambda:NOW,'123','a'*40)
        self.assertEqual(summary['retained'],2)
        self.assertEqual({k:v for k,v in private.items() if k!='leads'},summary)
        self.assertNotIn('synthetic-lead',json.dumps(summary))
        self.assertNotIn('DO_NOT_RETAIN',json.dumps(private))
        self.assertFalse(summary['overlap']['independent_origins_verified'])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out'
            p.write_outputs(out,private,summary,version=p.VERSION)
            m=json.loads((out/'manifest.json').read_bytes())
            self.assertEqual(m['version'],p.VERSION)
            for name,record in m['files'].items():
                raw=(out/name).read_bytes()
                self.assertEqual(record,{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    def test_dispatch(self):
        env={'GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/dev/v58-writer',
             'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_RUN_ATTEMPT':'1',
             'GITHUB_RUN_ID':'123','GITHUB_SHA':'a'*40}
        self.assertEqual(p.check_dispatch(env,'123\n'),('123','a'*40))
        with self.assertRaises(SystemExit):
            p.check_dispatch(dict(env,GITHUB_RUN_ATTEMPT='2'),'123\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(env,'124\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(dict(env,GITHUB_REF='refs/heads/main'),'123\n')

if __name__=='__main__':
    unittest.main()
