import unittest,os
from pathlib import Path
from unittest.mock import patch
from test_complementary_editorial_review_cases import spec,page,NOW
import test_headline_identity_refinement as p

class Cases(unittest.TestCase):
    def check(self,raw,reason,s=None):
        r=p.inspect(s or spec(),raw,[])
        self.assertEqual(r['headline_reason'],reason)
        self.assertFalse(r['source_ready'])
        self.assertFalse(r['writer_authorized'])
        self.assertNotIn('Test article paragraph',str(r))
        self.assertNotIn('Local transport policy',str(r))
        return r
    def test_exact(self):
        self.check(page(spec()),'exact_title_agreement')
    def test_brand(self):
        s=spec()
        r=self.check(page(s,title='Local transport policy announced | Euronews',heading='Local transport policy announced',schema_extra={'publisher':{'name':'Euronews'}}),'explicit_brand_suffix')
        self.assertEqual(r['old_reason'],'headline_unconfirmed')
    def test_brand_multiple_separators(self):
        s=spec()
        self.check(page(s,title='Local transport - policy announced | Euronews',heading='Local transport - policy announced',schema_extra={'publisher':{'name':'Euronews'}}),'explicit_brand_suffix')
    def test_no_brand_evidence(self):
        self.check(page(spec(),title='Local transport policy announced | Euronews',heading='Local transport policy announced'),'unresolved_declared_conflict')
    def test_conflicting_brand(self):
        raw=page(spec(),title='Local transport policy announced | Euronews',heading='Local transport policy announced',schema_extra={'publisher':{'name':'Euronews'}}).replace(b'<head>',b'<head><meta property="og:site_name" content="Other Brand">')
        self.check(raw,'unresolved_declared_conflict')
    def test_numeric_conflict(self):
        self.check(page(spec(),title='Rate rises 1.5 percent',heading='Rate rises 15 percent'),'unresolved_declared_conflict')
    def test_missing_h1(self):
        self.check(page(spec()).replace(b'<h1>',b'<h2>').replace(b'</h1>',b'</h2>'),'visible_h1_missing')
    def test_missing_declaration(self):
        raw=page(spec()).replace(b'<meta property="og:title" content="Local transport policy announced">',b'').replace(b'"headline": "Local transport policy announced", ',b'')
        self.check(raw,'declared_title_missing')
    def test_local_header(self):
        raw=page(spec()).replace(b'<h1>',b'<header><h1>').replace(b'</h1>',b'</h1></header>')
        r=self.check(raw,'exact_title_agreement')
        self.assertEqual(r['old_reason'],'headline_unconfirmed')
    def test_global_header(self):
        raw=page(spec()).replace(b'<body>',b'<body><header><h1>Site Logo</h1></header>')
        self.check(raw,'exact_title_agreement')
    def test_duplicate(self):
        raw=page(spec()).replace(b'</h1>',b'</h1><h1>Local transport policy announced</h1>')
        self.check(raw,'duplicate_identical_h1')
    def test_distinct(self):
        raw=page(spec()).replace(b'</h1>',b'</h1><h1>Different headline</h1>')
        self.check(raw,'multiple_distinct_h1')
    def test_guard(self):
        for raw in (page(spec(),canon='https://different.test/'),page(spec(),schema_extra={'isAccessibleForFree':False}),page(spec()).replace(b'<head>',b'<head><meta name="robots" content="noarchive">')):
            self.check(raw,'prior_guard_not_passed')
    def test_request_limit(self):
        cases=[]
        for i,route in zip(p.IDS,p.ALIASES):
            s=spec(route);s.update(case_id=i,target=f'https://{route}.test/story')
            cases.append(s)
        hits=[]
        def get(url,agent):
            hits.append(url)
            if url.endswith('robots.txt'):
                return b'User-agent: *\nDisallow: /' if 'thekmeal' in url else b'User-agent: *\nAllow: /'
            return page(next(s for s in cases if s['target']==url))
        with patch.object(p,'freeze',return_value=([],cases)):
            r=p.observe(None,None,get,lambda:NOW,'1','a'*40)
        self.assertEqual(len(hits),5);self.assertEqual(r['page_requests'],2)
        self.assertEqual(r['source_ready'],0)
    def test_frozen(self):
        a=Path(os.environ.get('V6015_INPUT','.v6015-actual'));b=Path(os.environ.get('V6016_INPUT','.v6016-actual'))
        if not a.exists() or not b.exists():self.skipTest('private archive not present')
        _,cases=p.freeze(a,b)
        self.assertEqual(tuple(c['case_id'] for c in cases),p.IDS)
if __name__=='__main__':unittest.main()
