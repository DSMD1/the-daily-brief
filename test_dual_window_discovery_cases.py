"""Offline fixtures for age lanes, shared cap, and restricted persistence."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error

import test_dual_window_discovery as p
from test_independent_source_expansion_cases import item,rss,NOW

def stamp(hours):
    return (NOW-dt.timedelta(hours=hours)).isoformat()

def row(n,hours):
    return item('https://restofworld.org/a/'+str(n),stamp(hours))

def collect(*rows):
    return p.collect(rss(*rows),p.CHANNELS[0],NOW)

class DualWindow(unittest.TestCase):
    def test_exact_boundaries(self):
        for hours,state in [(0,p.FRESH),(36,p.FRESH),(36.0001,p.CONTEXT),
                            (168,p.CONTEXT),(168.0001,p.OLDER),(-1,'future')]:
            with self.subTest(hours=hours):
                self.assertEqual(p.classify_date(stamp(hours),NOW)[1],state)
    def test_missing_invalid_timezone(self):
        for val,state in [('', 'missing'),('not-a-date','invalid'),('2026-12-26','timezone_unknown')]:
            self.assertEqual(p.classify_date(val,NOW)[1],state)
    def test_partition_census(self):
        leads,c,d,_=collect(row(1,0),row(2,36),row(3,37),row(4,168),row(5,169),row(6,-1),
                             item('https://restofworld.org/no-date',''))
        self.assertEqual((c['returned'],c['fresh_eligible'],c['context_eligible'],c['outside_both_windows']),(7,2,2,3))
        self.assertEqual((c['fresh_retained'],c['context_retained']),(2,2))
        self.assertEqual(d[p.OLDER],1)
        self.assertEqual([x['age_bucket'] for x in leads],[p.FRESH,p.FRESH,p.CONTEXT,p.CONTEXT])
    def test_fresh_not_displaced_by_older(self):
        leads,c,*_=collect(*(row(n,48) for n in range(35)),row('fresh',1))
        self.assertEqual(len(leads),30)
        self.assertEqual((c['fresh_retained'],c['context_retained'],c['context_cap_excluded']),(1,29,6))
        self.assertEqual(leads[0]['position'],36)
    def test_fresh_over_cap(self):
        leads,c,*_=collect(row('context',48),*(row(n,1) for n in range(32)))
        self.assertEqual((c['fresh_retained'],c['fresh_cap_excluded'],c['context_cap_excluded']),(30,2,1))
    def test_link_scope_and_duplicates(self):
        a='https://restofworld.org/a/1'
        leads,c,*_=collect(item(a),item(a+'#dup'),item('https://outside.test/a'),item('bad'))
        self.assertEqual((c['duplicate_url'],c['out_of_scope_link'],c['invalid_link'],c['retained']),(1,1,1,1))
        self.assertNotIn('DO_NOT_RETAIN',json.dumps(leads))
        self.assertFalse(leads[0]['original_text_ready'])
    def test_fixed_routes_and_failures(self):
        calls=[]
        def fetch(ch):
            calls.append(ch[6])
            if ch[0]=='row_latest':
                raise urllib.error.HTTPError(ch[6],301,'test',{},None)
            return rss(item('https://www.ipsnews.net/a/test',stamp(80)))
        private,s=p.observe(fetch,lambda:NOW,'123','a'*40)
        self.assertEqual(calls,['https://restofworld.org/feed/latest/','https://www.ipsnews.net/feed/'])
        self.assertEqual([r['status'] for r in s['channels']],['http_error','parsed','held_unconfirmed_canonical_redirect_target'])
        self.assertEqual(s['context_retained'],1)
        self.assertEqual(s['feed_requests_attempted'],2)
        self.assertEqual(s['publisher_page_requests'],0)
        self.assertEqual(s['model_calls'],0)
        self.assertFalse(s['selection_performed'])
        self.assertFalse(s['publication_authorized'])
        self.assertEqual(s['source_ready_packets'],0)
    def test_archive_projection_and_hash(self):
        private,s=p.observe(lambda ch:rss(item('https://'+ch[7][0]+'/synthetic-lead',stamp(40))),
                            lambda:NOW,'123','a'*40)
        self.assertEqual({k:v for k,v in private.items() if k!='leads'},s)
        self.assertNotIn('synthetic-lead',json.dumps(s))
        self.assertNotIn('DO_NOT_RETAIN',json.dumps(private))
        self.assertFalse(s['overlap']['independent_origins_verified'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'out'
            p.write_outputs(path,private,s,version=p.VERSION)
            m=json.loads((path/'manifest.json').read_bytes())
            self.assertEqual(m['version'],p.VERSION)
            for name,record in m['files'].items():
                raw=(path/name).read_bytes()
                self.assertEqual(record,{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    def test_dispatch_guard(self):
        env={'GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/dev/v58-writer',
             'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_RUN_ATTEMPT':'1',
             'GITHUB_RUN_ID':'123','GITHUB_SHA':'a'*40}
        self.assertEqual(p.check_dispatch(env,'123\n'),('123','a'*40))
        with self.assertRaises(SystemExit):
            p.check_dispatch(env,'124\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(dict(env,GITHUB_RUN_ATTEMPT='2'),'123\n')
        with self.assertRaises(SystemExit):
            p.check_dispatch(dict(env,GITHUB_REF='refs/heads/main'),'123\n')

if __name__=='__main__':
    unittest.main()
