"""V58.2.21 bounded fresh source acquisition; no AI, no authorization."""
import argparse,json,time,unittest
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
import extract_article as ex
import test_source_locator as locator
import test_writer_research_checkpoint as checkpoint

VERSION='58.2.21'
CHECKPOINT_PIN='76b5b7e57c8c1a9caaa169ce0988d8eac561c856394e147baec99d27ae8e60f5'
RAW_PIN='d1d6270e3521686ac423fbf7c6f5ed0cf99203acd7cf444e619b50ef2692aefe'
OLD_PIN='f498a308a9e2f25020fb1e9c6174acd790f1edb41047e1a3a82b90eed37512be'
need=checkpoint.need
sha=checkpoint.sha
canonical=checkpoint.canonical
LIMIT=16
HTTP_LIMIT=128

def load(path,pin):
    raw=Path(path).read_bytes()
    need(sha(raw)==pin,'Pinned input mismatch')
    return json.loads(raw)

def prepare(d,raw):
    need(d['version']=='58.2.20' and d['snapshot_sha256']==RAW_PIN and d['publication_authorized'] is False,'Checkpoint mismatch')
    fresh=checkpoint.sample(raw)
    need(canonical(fresh)==canonical(d['fresh']),'Frozen sample mismatch')
    need([c['candidate_id'] for c in fresh['candidates']]==[f'F{i:03d}' for i in range(1,LIMIT+1)],'Candidate census mismatch')
    return fresh['candidates']

def url_key(url):
    p=urlsplit(url)
    return ((p.hostname or '').removeprefix('www.'),p.path.rstrip('/'),p.query)

def old_index(old):
    rows=[]
    for e in old['events']:
        for s in e['detail_sources']:
            rows.append({'event':e['event_key'],'url':s['url'],'title':s['title'],'body_sha256':s['body_sha256']})
        for arm in ('A','C'):
            for inp in e['writer_inputs'][arm]:
                for s in inp['evidence']:
                    rows.append({'event':e['event_key'],'url':s['url'],'title':'','body_sha256':''})
    return rows

def overlap(a,url,body_hash,old):
    hits=[]
    for s in old:
        reasons=[]
        if any(u and s['url'] and url_key(u)==url_key(s['url']) for u in (a['url'],url)):reasons.append('exact_url_key')
        if s['title'] and locator.norm(a['title']) and locator.norm(a['title'])==locator.norm(s['title']):reasons.append('exact_normalized_title')
        if body_hash and body_hash==s['body_sha256']:reasons.append('exact_body_hash')
        if reasons:hits.append({'event':s['event'],'signals':reasons})
    return list({(h['event'],tuple(h['signals'])):h for h in hits}.values())

class Budget:
    def __init__(self):self.calls=0;self.original=ex.fetch_once
    def fetch(self,url,limit):
        if self.calls>=HTTP_LIMIT:raise ValueError('network_budget_exhausted')
        self.calls+=1
        return self.original(url,limit)

def acquire(c,index,old):
    a=c['article'];url=a['url'];route='direct';status='not_attempted'
    row={'candidate_id':c['candidate_id'],'article':a,'original_url':url,'attempted_url':'','resolved_url':'',
         'route':route,'status':status,'text':'','text_sha256':None,'characters':0,'method':'',
         'retrieved_at':datetime.now(timezone.utc).isoformat(),'suitability':'pending_source_and_editorial_review',
         'source_evidence_authorized':False,'publication_authorized':False}
    start=time.monotonic()
    try:
        if ex.google_url(url):
            route='google_public_resolution'
            try:target=ex.resolve_google(url)
            except Exception:target=''
            if not target:
                # Reuse only already frozen direct links; no new search or replacement.
                opts,_,_=locator.locate(a,index)
                if opts:
                    # Require unique exact title/publisher candidate, rather than guessing.
                    exact=[u for score,_,u in opts if score==1.0]
                    if len(exact)==1:target=exact[0];route='frozen_direct_index'
            if not target:
                row.update(route=route,status='google_news_unresolved')
                return row
            url=target
        row.update(route=route,attempted_url=url)
        if not ex.allowed(url):
            row['status']='unsupported_publisher';return row
        # One body extraction attempt; existing extractor respects robots,
        # allowlist, redirects, visible body, declared paywall and nosnippet.
        result=ex.extract({**a,'url':url,'summary':''})
        row.update(status=result['status'],method=result.get('method',''),resolved_url=result.get('resolved_url',''))
        if result['status']=='article':
            body=result.get('text','')
            need(isinstance(body,str) and 0<len(body)<=ex.MAX_ARTICLE_CHARS,'Invalid extracted body')
            row.update(text=body,text_sha256=sha(body.encode()),characters=len(body),
                       at_extractor_cap=len(body)==ex.MAX_ARTICLE_CHARS,
                       suitability='body_available_pending_editorial_review')
        return row
    except Exception as e:
        row.update(status='acquisition_error_'+type(e).__name__,text='',text_sha256=None,characters=0)
        return row
    finally:
        row['seconds']=round(time.monotonic()-start,2)
        row['historical_exact_match_signals']=overlap(a,row['resolved_url'] or row['attempted_url'],row['text_sha256'],old)
        row['historical_semantic_overlap_reviewed']=False

def summary(rows,calls,complete):
    return {'version':VERSION,'candidate_count':LIMIT,'observed_candidates':len(rows),
            'acquisition_complete':complete,'status_counts':dict(Counter(r['status'] for r in rows)),
            'route_counts':dict(Counter(r['route'] for r in rows)),
            'body_available':sum(r['status']=='article' for r in rows),
            'exact_overlap_signal_count':sum(bool(r['historical_exact_match_signals']) for r in rows),
            'http_fetch_calls':calls,'http_fetch_ceiling':HTTP_LIMIT,'gemini_api_requests':0,
            'fresh_evaluation_complete':False,'publication_authorized':False}

def run(a):
    d=load(a.checkpoint,CHECKPOINT_PIN);raw=load(a.raw,RAW_PIN);old=load(a.old,OLD_PIN)
    candidates=prepare(d,raw);index=[x for x in raw['articles'] if ex.allowed(x['url'])]
    history=old_index(old);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    rows=[];budget=Budget()
    def save(complete):
        report={'version':VERSION,'checkpoint_sha256':CHECKPOINT_PIN,'snapshot_sha256':RAW_PIN,
                'historical_review_sha256':OLD_PIN,'historical_scope':'six V58.2.3 reviewed events only; not full 805-item corpus',
                'rows':rows,'metrics':summary(rows,budget.calls,complete)}
        p=out/'fresh-evidence-review.json';tmp=out/'review.tmp'
        tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(p)
    save(False)
    ex.robots.cache_clear();ex.resolve_google.cache_clear()
    with patch.object(ex,'fetch_once',budget.fetch):
        for c in candidates:
            if budget.calls>=HTTP_LIMIT:
                # Keep census intact even if remaining candidates are not probed.
                a=c['article']
                row={'candidate_id':c['candidate_id'],'article':a,'original_url':a['url'],'attempted_url':'','resolved_url':'',
                    'route':'not_attempted','status':'network_budget_exhausted','text':'','text_sha256':None,'characters':0,'method':'',
                    'suitability':'pending_source_and_editorial_review','historical_exact_match_signals':overlap(a,'',None,history),
                    'historical_semantic_overlap_reviewed':False,'source_evidence_authorized':False,'publication_authorized':False}
            else:row=acquire(c,index,history)
            rows.append(row);save(False)
            print(c['candidate_id'],row['status'],row['characters'],flush=True)
    need(len(rows)==LIMIT,'Candidate census mismatch')
    save(True)
    Path('writer-fresh-evidence-report.json').write_text(json.dumps(summary(rows,budget.calls,True),indent=2),encoding='utf-8')
    print('Fresh acquisition census:',len(rows),'candidates;',budget.calls,'HTTP fetches; zero Gemini calls',flush=True)

class Tests(unittest.TestCase):
    def fixture(self,url='https://www.bbc.co.uk/news/example'):
        return {'candidate_id':'F001','article':{'url':url,'title':'Synthetic harbor opening','source':'BBC','summary':'RSS text only','published_at':'2026-12-15T00:00:00+00:00','category':'國際'}}
    def test_visible_body(self):
        c=self.fixture()
        with patch.object(ex,'extract',return_value={'status':'article','text':'Visible article body.','method':'article_tag','resolved_url':c['article']['url']}):
            r=acquire(c,[],[]);self.assertEqual(r['text_sha256'],sha(r['text'].encode()));self.assertFalse(r['source_evidence_authorized'])
    def test_rss_not_body(self):
        with patch.object(ex,'extract',return_value={'status':'insufficient_visible_body','text':'RSS fallback'}):
            r=acquire(self.fixture(),[],[]);self.assertEqual(r['text'],'');self.assertIsNone(r['text_sha256'])
    def test_paywall(self):
        with patch.object(ex,'extract',return_value={'status':'paywall_declared','text':''}):
            self.assertEqual(acquire(self.fixture(),[],[])['status'],'paywall_declared')
    def test_unknown_domain(self):
        with patch.object(ex,'extract') as mock:
            self.assertEqual(acquire(self.fixture('https://example.invalid/a'),[],[])['status'],'unsupported_publisher');mock.assert_not_called()
    def test_unresolved(self):
        with patch.object(ex,'resolve_google',return_value=''),patch.object(ex,'extract') as mock:
            self.assertEqual(acquire(self.fixture('https://news.google.com/rss/articles/abc'),[],[])['status'],'google_news_unresolved');mock.assert_not_called()
    def test_frozen_locator(self):
        c=self.fixture('https://news.google.com/rss/articles/abc')
        index=[{**c['article'],'url':'https://bbc.co.uk/news/example'}]
        with patch.object(ex,'resolve_google',return_value=''),patch.object(ex,'extract',return_value={'status':'article','text':'Body','method':'fixture','resolved_url':index[0]['url']}):
            self.assertEqual(acquire(c,index,[])['route'],'frozen_direct_index')
    def test_overlap_signal_not_verification(self):
        c=self.fixture();r=acquire
        with patch.object(ex,'extract',return_value={'status':'article','text':'Body','resolved_url':c['article']['url']}):
            x=r(c,[],[{'event':'E1','url':c['article']['url'],'title':'','body_sha256':''}])
            self.assertTrue(x['historical_exact_match_signals']);self.assertFalse(x['historical_semantic_overlap_reviewed'])
    def test_http_ceiling(self):
        b=Budget();b.calls=HTTP_LIMIT
        with self.assertRaises(ValueError):b.fetch('https://example.invalid',1)
    def test_public_metadata_only(self):
        r={'status':'article','route':'direct','historical_exact_match_signals':[],'text':'private source body'}
        self.assertNotIn('private source body',json.dumps(summary([r],1,False)))
    def test_no_fresh_evaluation_claim(self):
        self.assertFalse(summary([],0,False)['fresh_evaluation_complete'])
    def test_parse_declared_paywall(self):
        page='<meta property="og:title" content="Synthetic harbor opening"><script type="application/ld+json">{"@type":"NewsArticle","headline":"Synthetic harbor opening","isAccessibleForFree":false}</script>'
        self.assertEqual(ex.parse_page(page,self.fixture()['article'],'https://bbc.co.uk/a')[2],'paywall_declared')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--checkpoint');p.add_argument('--raw');p.add_argument('--old');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Fresh acquisition failed:',type(e).__name__);raise SystemExit(1)
