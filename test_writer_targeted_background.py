"""V58.3.5e: bounded known-gap retrieval diagnostic, not automatic discovery."""
import argparse,json,unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from collections import Counter
from unittest.mock import patch
from urllib.parse import urlsplit
import extract_article as ex
import test_source_discovery as discovery
import test_source_locator as locator
import test_writer_fresh_acquisition as ac
import test_writer_background_gap_live as gap
import test_writer_multisource_reference as ref
import test_writer_ab_comparison as ab
import edit_news_v2 as engine
VERSION='58.3.5e'
REF_PIN='d03fbaf3c16254e7ee9dd7e2b01acd7a7d21338a66d1e59fba85b5efcbb27260'
HTTP_LIMIT=32
RSS_LIMIT=4
NEWS_LIMIT=4
need=ref.need
QUERIES=('UK TV licence live television iPlayer on demand rules','UK TV licence who needs one streaming exemption')
# Manually located public HTML references; distinct from automated RSS results.
# Exact URL only; isolated permission, never modify production domains.
DIRECT=[
 {'url':'https://www.gov.uk/government/consultations/consultation-on-decriminalising-tv-licence-evasion/consultation-on-decriminalising-tv-licence-evasion','title':'Consultation on decriminalising TV licence evasion','source':'GOV.UK'},
 {'url':'https://commonslibrary.parliament.uk/research-briefings/cbp-9145/','title':'An online e-petition session, prompted by e-petition 300118, “Revoke the TV licence using legislation”','source':'House of Commons Library'},
 {'url':'https://commonslibrary.parliament.uk/research-briefings/sn06860/','title':'TV licence fee non-payment: should it be decriminalised?','source':'House of Commons Library'}]
def load(a):
    d=gap.load_inputs(a.inputs);r=ref.load(a.reference,REF_PIN);orig=ab.load_inputs(a.original)
    need(r['version']=='58.3.5d' and r['input_sha256']==gap.PIN and r['publication_authorized'] is False,'Reference identity')
    row=next(x for x in r['rows'] if x['event']=='T04' and x['arm']=='reduced')
    q=next(x for x in row['questions'] if x['question_id']=='Q1')
    need(q['coverage']=='partial' and any(x['question_id']=='Q1' and x['route']=='candidate_context_research' and x['search_authorized'] is False for x in row['routes']),'Gap mismatch')
    c=next(x for x in d['cases'] if x['event']=='T04')
    t=next(x for x in orig['tasks'] if x['event']=='T04')
    end=gap.cutoff(c['full'])
    old=[{'event':'T04','url':s['url'],'title':s['title'],'body_sha256':s['body_sha256']} for s in t['sources']]
    return q,c,end,old
def scoped_allowed(url):
    return ORIGINAL_ALLOWED(url) or url in {a['url'] for a in DIRECT}
ORIGINAL_ALLOWED=ex.allowed
class Budget:
    def __init__(self):
        self.calls=0;self.original=ex.fetch_once;self.pages={}
    def fetch(self,url,limit):
        if self.calls>=HTTP_LIMIT:raise ValueError('network_budget_exhausted')
        self.calls+=1
        page,headers=self.original(url,limit)
        if not url.endswith('/robots.txt') and ORIGINAL_ALLOWED(url) or url in {a['url'] for a in DIRECT}:
            # Keep publisher metadata, not raw HTML; dates are hints only.
            p=ex.ArticleParser();p.feed(page);p.close()
            nodes=list(ex.article_nodes(p.jsonld))
            self.pages[url]={'article_dates':[{k:n[k] for k in ('headline','datePublished','dateModified') if k in n} for n in nodes],
              'last_modified_header':next((v for k,v in headers.items() if k.lower()=='last-modified'),'')}
        return page,headers
def candidates(rows,end,old):
    seen=set();out=[]
    for a in rows:
        d=discovery.date(a.get('published_at',''))
        if not d or not end-timedelta(days=730)<=d<=end:continue
        url=a['url'];key=discovery.key(url)
        if key in seen:continue
        seen.add(key)
        if ac.overlap(a,url,None,old):continue
        # Rank lexical topic relevance, not evidence or semantic suitability.
        terms=discovery.terms(a['title'])
        score=len(terms&{'tv','licence','license','television','iplayer','streaming','rules','fee'})
        out.append({**a,'topic_score':score})
    out.sort(key=lambda a:(-a['topic_score'],not ORIGINAL_ALLOWED(a['url']),a['url']))
    return out
def probe(a,route,old,budget):
    c={'candidate_id':a['candidate_id'],'article':a}
    if route=='rss' and not (ORIGINAL_ALLOWED(a['url']) or ex.google_url(a['url'])):
        dest=locator.bing_destination(a['url'])
        if dest and ORIGINAL_ALLOWED(dest):c={'candidate_id':a['candidate_id'],'article':{**a,'url':dest}}
    r=ac.acquire(c,[],old)
    r.update(discovery_route=route,discovered_url=a['url'],
      page_metadata=budget.pages.get(r['resolved_url'] or r['attempted_url'],{}),
      as_of_status='pending_manual_temporal_review',semantic_review_required=True,
      new_background_verified=False)
    # Exact match signals block treating recovered originals as new sources.
    if r['historical_exact_match_signals']:r['as_of_status']='original_overlap_hold'
    return r
def summary(rows,logs,budget,complete):
    return {'version':VERSION,'complete':complete,'query_count':len(QUERIES),
      'rss_endpoint_ceiling':RSS_LIMIT,'rss_endpoint_observations':len(logs),
      'http_fetch_calls':budget.calls,'http_fetch_ceiling':HTTP_LIMIT,
      'status_counts':dict(Counter(r['status'] for r in rows)),
      'route_counts':dict(Counter(r['discovery_route'] for r in rows)),
      'body_available':sum(r['status']=='article' for r in rows),
      'gemini_api_requests':0,'new_background_verified':False,'publication_authorized':False}
def run(a):
    q,c,end,old=load(a);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    budget=Budget();rows=[];logs=[];found=[]
    def save(complete):
        m=summary(rows,logs,budget,complete)
        engine.atomic_json(out/'targeted-background-review.json',{'version':VERSION,'reference_sha256':REF_PIN,'input_sha256':gap.PIN,'event':'T04','question':q,'cutoff':end.isoformat(),'queries':QUERIES,'search_logs':logs,'discovered_metadata':found,'rows':rows,'metrics':m})
        engine.atomic_json(Path('writer-targeted-background-report.json'),m)
    save(False)
    ex.robots.cache_clear();ex.resolve_google.cache_clear()
    for query in QUERIES:
        rs,ls=discovery.external(query,end-timedelta(days=730),end)
        found+=rs;logs+=ls;save(False)
    ranked=candidates(found,end,old)
    # Direct reference probes first, to reserve capacity for both routes.
    with patch.object(ex,'allowed',scoped_allowed),patch.object(ex,'fetch_once',budget.fetch):
        for i,a in enumerate(DIRECT,1):
            r=probe({**a,'candidate_id':f'D{i:02d}','summary':'','published_at':''},'manual_direct',old,budget)
            rows.append(r);save(False);print(r['candidate_id'],r['status'],r['characters'],flush=True)
    # News discovery keeps original allowlist; no official-domain expansion.
    with patch.object(ex,'fetch_once',budget.fetch):
        for i,a in enumerate(ranked[:NEWS_LIMIT],1):
            r=probe({**a,'candidate_id':f'N{i:02d}'},'rss',old,budget)
            rows.append(r);save(False);print(r['candidate_id'],r['status'],r['characters'],flush=True)
    save(True)
class Tests(unittest.TestCase):
    def fixture(self):
        return {'title':'TV licence rules','source':'BBC','url':'https://bbc.co.uk/news/a','published_at':'2026-01-01T00:00:00+00:00'}
    def end(self):return datetime.fromisoformat('2026-12-16T09:09:00+00:00')
    def test_scope(self):
        self.assertTrue(scoped_allowed(DIRECT[0]['url']));self.assertFalse(scoped_allowed('https://www.gov.uk/other'));self.assertFalse(ORIGINAL_ALLOWED(DIRECT[0]['url']))
    def test_after_cutoff(self):
        a=self.fixture();a['published_at']='2026-12-17T00:00:00+00:00';self.assertEqual(candidates([a],self.end(),[]),[])
    def test_old(self):
        a=self.fixture();a['published_at']='2020-01-01T00:00:00+00:00';self.assertEqual(candidates([a],self.end(),[]),[])
    def test_duplicate(self):
        a=self.fixture();self.assertEqual(len(candidates([a,a],self.end(),[])),1)
    def test_original(self):
        a=self.fixture();self.assertEqual(candidates([a],self.end(),[{'event':'T04','url':a['url'],'title':a['title'],'body_sha256':''}]),[])
    def test_budget(self):
        b=Budget();b.calls=HTTP_LIMIT
        with self.assertRaises(ValueError):b.fetch('https://example.invalid',1)
    def test_no_authorization(self):
        self.assertFalse(summary([],[],Budget(),True)['new_background_verified'])
    def test_probe_hold(self):
        a={**self.fixture(),'candidate_id':'N01'}
        with patch.object(ex,'extract',return_value={'status':'article','text':'body','resolved_url':a['url']}):
            r=probe(a,'rss',[],Budget())
        self.assertEqual(r['as_of_status'],'pending_manual_temporal_review');self.assertFalse(r['source_evidence_authorized'])
    def test_original_redirect_hold(self):
        a={**self.fixture(),'candidate_id':'N01'};u='https://bbc.co.uk/news/b'
        with patch.object(ex,'extract',return_value={'status':'article','text':'body','resolved_url':u}):
            r=probe(a,'rss',[{'event':'T04','url':u,'title':'','body_sha256':''}],Budget())
        self.assertEqual(r['as_of_status'],'original_overlap_hold')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','reference','original','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Targeted background acquisition failed:',type(e).__name__);raise SystemExit(1)
