"""V57.7.2.1 replay cached discovery and repair candidate admission, no AI."""
import argparse, json, tempfile, unittest
from pathlib import Path
from collections import Counter
from datetime import datetime,timedelta
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_source_allocation as allocation
import extract_article as extractor
import test_source_discovery as discovery
import test_source_locator as locator
from evidence_selection_rules import canon,screen

VERSION='57.7.2.1'
CACHE=Path('.v57_7_2_1_recovery_cache')
STATE='source-private-recovery.json'
REPORT=Path('editorial-source-recovery-report.json')
PREVIOUS_HASH='6bc2b447a4b0acf0b2f90e5247b395c9a38dc847364dcde3275e00d4d6548e28'
MAX_PROBES=allocation.MAX_PROBES
MAX_PER_EVENT=4
MAX_FEEDS=6
need=allocation.need
canonical=allocation.canonical
sha=allocation.sha

def prepare(previous,old,jobs,pool,h,end):
    need(sha(canonical(previous))==PREVIOUS_HASH and previous['complete'] is True,'Previous report mismatch')
    need(previous['jobs']==jobs and previous['api_requests']==0 and previous['unique_probes']==0,'Allocation baseline mismatch')
    need(old['input_sha256']==previous['input_sha256'] and not old['probes'] and old['results']==previous['recovery'],'Allocation checkpoint mismatch')
    need(all(r['status']=='recovery_unresolved' and not r['candidate_body_keys'] for r in old['results'].values()),'Unexpected prior recovery')
    qrows=old['queries'];need(len(qrows)==previous['search_queries']==4,'Query census mismatch')
    freq=Counter(w for a in pool for w in discovery.terms(a['title']))
    idx={a['id']:a for a in pool}
    keys=set();event_rows={}
    window_end=datetime.fromisoformat(end)
    for j in jobs:
        if j['route']!='source_recovery':continue
        anchors=[idx[i] for i in j['source_ids']]
        rows=[]
        for q in discovery.queries(anchors,freq):
            key=sha(canonical([q,window_end.isoformat()]))
            need(key in qrows and qrows[key]['query']==q,'Missing cached query')
            keys.add(key)
            cached=qrows[key]
            need(sum(l.get('in_window',0) for l in cached['logs'])==len(cached['rows']),'Cached search count mismatch')
            for a in cached['rows']:
                d=discovery.date(a['published_at'])
                need(d is not None and window_end-timedelta(hours=48)<=d<=window_end,'Cached result outside original window')
                rows.append(a)
        event_rows[j['id']]=rows
    need(keys==set(qrows),'Unexpected cached query')
    expected={x['query']:x['engines'] for x in previous['search_diagnostics']}
    actual={q['query']:[{k:v for k,v in l.items() if k in ('engine','status','returned','in_window')} for l in q['logs']] for q in qrows.values()}
    need(expected==actual and sum(len(q['rows']) for q in qrows.values())==22,'Search diagnostics mismatch')
    return event_rows

def eligible_feeds(names,already,limit):
    """Reuse only known allowlisted feeds of publishers relevant to the cached candidates."""
    wanted={locator.pub(n) for n in names if n}
    out=[];seen=set(already)
    for tag,publisher,url in locator.FEEDS:
        if len(out)>=limit:break
        if locator.pub(publisher) not in wanted or not extractor.allowed(url) or url in seen:continue
        seen.add(url);out.append((tag,publisher,url))
    return out

def fetch_feeds(selected):
    # Existing feed_index + existing robots/allowlist checks; limit its configured feeds locally.
    with patch.object(locator,'FEEDS',selected):
        logs,rows=locator.feed_index()
    return logs,[{**a,'_route':'publisher_feed_index'} for a in rows]

def candidate_options(a,index,known):
    """Admit a safe Google wrapper without assuming its destination or event identity."""
    u=a['url'];options=[];status='no_publisher_article_match'
    if extractor.allowed(u):
        options=[(1.0,'direct',u)];status='direct_allowed'
    else:
        options,status,_=locator.locate(a,index)
        options=[x for x in options if extractor.allowed(x[2])]
        if extractor.google_url(u):
            options.append((0.0,'google_wrapper',u))
            status='google_wrapper_available' if len(options)==1 else 'locator_and_google_wrapper'
    unique=[];seen=set();excluded=0
    for score,route,url in options:
        if not (extractor.allowed(url) or route=='google_wrapper' and extractor.google_url(url)):continue
        key=canon(url)
        if key in known or key in seen:excluded+=1;continue
        seen.add(key);unique.append((score,route,url))
    if not unique and excluded:status='already_probed_or_duplicate'
    return unique,status,excluded

class Recovery:
    def __init__(self,jobs,pool,h,end,rows,path):
        self.jobs=jobs;self.pool=pool;self.end=datetime.fromisoformat(end);self.rows=rows;self.path=Path(path)
        self.old={canon(x['resolved_url']) for x in h['source_results'].values()}
        self.old|={canon(a['url']) for a in pool if str(a['id']) in h['source_results']}
        self.digest=sha(canonical([VERSION,PREVIOUS_HASH,jobs,pool,end,rows,sorted(map(str,self.old))]))
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {'input_sha256':self.digest,'probes':{},'feeds':{},'results':{}}
        need(self.state['input_sha256']==self.digest,'Recovery checkpoint mismatch')
        need(len(self.state['probes'])<=MAX_PROBES and len(self.state['feeds'])<=MAX_FEEDS,'Checkpoint budget exceeded')
        self.save()
    def save(self):engine.atomic_json(self.path,self.state)

    def run(self,extract=extractor.extract,feeds=fetch_feeds):
        idx={a['id']:a for a in self.pool}
        for job in self.jobs:
            k=job['id']
            if job['route']!='source_recovery' or k in self.state['results']:continue
            anchors=[idx[i] for i in job['source_ids']]
            cached=self.rows[k]
            # Keep the original positive lexical screen, but do not require it of
            # query results. A score is a ranking hint, not proof of identity.
            internal=[a for a in self.pool if a['id'] not in job['source_ids'] and screen(a,anchors)['score']>0]
            inputs=[(a,'anchor') for a in anchors]+[(a,'cached_external') for a in cached]+[(a,'internal') for a in internal]
            tried=[];found=[];funnel=[];candidates={}
            def index_rows():
                rows=[a for v in self.state['feeds'].values() if v.get('done') for a in v['rows']]
                # Current feeds can be useful only for historical article-location matches.
                return self.pool+[a for a in rows if discovery.date(a.get('published_at','')) is not None
                    and self.end-timedelta(hours=48)<=discovery.date(a['published_at'])<=self.end]
            def collect(phase,subset):
                index=index_rows()
                for a,origin in subset:
                    options,status,excluded=candidate_options(a,index,self.old)
                    record={'phase':phase,'origin':origin,'publisher':a['source'],'url':a['url'],'status':status,
                            'admitted':len(options),'excluded_known_or_duplicate':excluded,
                            'routes':[r for _,r,_ in options]}
                    funnel.append(record)
                    for confidence,route,u in options:
                        key=sha(canonical(canon(u)))
                        c={**a,'url':u,'origin':origin,'route':route,'score':screen(a,anchors)['score'],'locator_confidence':confidence}
                        rank=(origin=='anchor',origin=='cached_external',route!='google_wrapper',c['score'],confidence)
                        if key not in candidates or rank>candidates[key][0]:candidates[key]=(rank,c)
            def attempt(limit):
                for key,(_,c) in sorted(candidates.items(),key=lambda kv:(kv[1][0],kv[0]),reverse=True):
                    if found or len(tried)>=limit:break
                    if key in tried:continue
                    if key not in self.state['probes']:
                        if len(self.state['probes'])>=MAX_PROBES:break
                        self.state['probes'][key]={'candidate':c,'result':None};self.save()
                    p=self.state['probes'][key]
                    if p['result'] is None:
                        # extract() uses the existing public Google resolver, and checks
                        # allowlist, redirects, robots and access restrictions itself.
                        # A cached reservation is retried after an interrupted extraction.
                        r=extract(p['candidate'])
                        p['result']={f:r.get(f,'') for f in ('status','text','method','resolved_url')};self.save()
                    tried.append(key);r=p['result']
                    u=r['resolved_url'] or p['candidate']['url']
                    if r['status']=='article' and r['text'].strip() and extractor.allowed(u) and canon(u) not in self.old:
                        found.append(key)
            collect('frozen_index',inputs)
            # Reserve two attempts for targeted feed fallback or remaining cached leads.
            attempt(2)
            if not found:
                names=[a['source'] for a in anchors+cached]
                selected=eligible_feeds(names,self.state['feeds'],MAX_FEEDS-len(self.state['feeds']))
                for tag,publisher,url in selected:
                    self.state['feeds'][url]={'publisher':publisher,'done':False,'rows':[],'logs':[]};self.save()
                pending=[(tag,publisher,url) for tag,publisher,url in locator.FEEDS
                         if url in self.state['feeds'] and not self.state['feeds'][url]['done']]
                if pending:
                    # Dedup by URL: one stored reservation per known feed.
                    pending=list({u:(tag,p,u) for tag,p,u in pending}.values())
                    logs,rows=feeds(pending)
                    for tag,publisher,url in pending:
                        self.state['feeds'][url]={'publisher':publisher,'done':True,
                            'logs':[l for l in logs if l.get('feed')==url],
                            'rows':[a for a in rows if locator.same_publisher(a.get('source'),publisher) and extractor.allowed(a['url'])]}
                    self.save()
                collect('feed_fallback',[(a,o) for a,o in inputs if o!='internal'])
                attempt(MAX_PER_EVENT)
            self.state['results'][k]={'tried':tried,'candidate_body_keys':found,
                'status':'candidate_body_available' if found else 'recovery_unresolved','semantic_acceptance':False,
                'cached_result_occurrences':len(cached),'internal_screen_positive':len(internal),
                'internal_screen_excluded':len(self.pool)-len(anchors)-len(internal),
                'admission_diagnostics':funnel,'admitted_unique_candidates':len(candidates)}
            self.save()

    def report(self):
        probes={}
        for key,p in self.state['probes'].items():
            a=p['candidate'];r=p['result'] or {}
            probes[key]={'title':a['title'],'publisher':a['source'],'url':a['url'],'origin':a['origin'],'route':a['route'],
                'score':a['score'],'status':r.get('status','pending'),'characters':len(r.get('text','')),
                'text_sha256':sha(r.get('text','').encode()),'resolved_url':r.get('resolved_url','')}
        results=self.state['results']
        return {'version':VERSION,'previous_sha256':PREVIOUS_HASH,'input_sha256':self.digest,'jobs':self.jobs,
            'complete':set(results)=={j['id'] for j in self.jobs if j['route']=='source_recovery'},
            'recovery':results,'candidate_probes':probes,'api_requests':0,'new_search_queries':0,
            'unique_probes':len(probes),'probe_ceiling':MAX_PROBES,'feed_ceiling':MAX_FEEDS,
            'feeds':[{ 'url':u,'publisher':v['publisher'],'done':v['done'],'items':len(v['rows']),
                       'logs':[{k:l[k] for k in ('status','items') if k in l} for l in v['logs']]}
                      for u,v in self.state['feeds'].items()],
            'probe_statuses':dict(Counter(p['status'] for p in probes.values())),
            'publication_authorized':False,'plan_unchanged':True,
            'limitations':['Same cached four discovery queries, no new broad search; feed reads are separate bounded network operations.',
                'Original 12 candidate-probe ceiling retained; at most 4 per event; 6 targeted known feeds at most.',
                'All admitted URLs use existing allowlist or strict Google wrapper predicate; no access-control bypass.',
                'A new publisher body is only a candidate, not semantic acceptance; no feedback change or article publication.',
                'Historical URLs and current feeds may be unavailable or updated; no whole-edition recovery estimate.',
                'Per-origin admission logs are occurrences, not globally distinct articles; resolved publisher duplicates may remain.',
                'No AI, writer, new background research or production change.']}

class Tests(unittest.TestCase):
    def test_wrapper_and_known(self):
        a={'url':'https://news.google.com/rss/articles/ABC','source':'BBC','title':'Fixture','published_at':'2026-12-11T10:00:00+00:00'}
        opts,_,_=candidate_options(a,[],set());self.assertEqual(opts,[(0.0,'google_wrapper',a['url'])])
        self.assertEqual(candidate_options(a,[],{canon(a['url'])})[0],[])
        for u in ('http://news.google.com/rss/articles/ABC','https://news.google.com.evil.test/rss/articles/ABC',
                  'https://u@news.google.com/rss/articles/ABC','https://news.google.com:444/rss/articles/ABC'):
            self.assertEqual(candidate_options(dict(a,url=u),[],set())[0],[])
    def test_feed_locator_for_old_anchor(self):
        a={'url':'https://news.google.com/rss/articles/ABC','source':'BBC','title':'Fixture ferry report','published_at':'2026-12-11T10:00:00+00:00'}
        b=dict(a,url='https://www.bbc.com/news/fixture',_route='publisher_feed_index')
        opts,_,_=candidate_options(a,[b],{canon(a['url'])})
        self.assertEqual(opts,[(1.0,'publisher_feed_index',b['url'])])
    def test_feed_budget(self):
        f=[('x','BBC','https://www.bbc.com/feed1'),('x','BBC','https://www.bbc.com/feed2'),
           ('x','AP','https://apnews.com/feed'),('x','BBC','http://www.bbc.com/feed')]
        with patch.object(locator,'FEEDS',f):
            self.assertEqual(eligible_feeds(['BBC'],{'https://www.bbc.com/feed1'},1),[f[1]])
            self.assertEqual(eligible_feeds(['BBC'],set(),0),[])
    def fixture(self):
        a={'id':1,'url':'https://news.google.com/rss/articles/OLD','source':'BBC','title':'Harbor ferry fixture','published_at':'2026-12-11T10:00:00+00:00'}
        b=dict(a,url='https://news.google.com/rss/articles/NEW')
        j={'id':'E1','route':'source_recovery','source_ids':[1]}
        return [j],[a],{'source_results':{'1':{'resolved_url':a['url']}}},{'E1':[b]}
    def test_cached_wrapper_extraction_resume(self):
        jobs,pool,h,rows=self.fixture()
        with tempfile.TemporaryDirectory() as t:
            def make():return Recovery(jobs,pool,h,'2026-12-11T18:00:00+00:00',rows,Path(t)/STATE)
            calls=[]
            def extract(a):
                calls.append(a['url']);return {'status':'article','text':'PRIVATE PUBLISHER TEXT','resolved_url':'https://www.bbc.com/news/new'}
            g=make();g.run(extract,lambda a:self.fail('Unexpected feed call'));r=g.report()
            self.assertEqual(calls,[rows['E1'][0]['url']])
            self.assertTrue(r['complete']);self.assertEqual(r['unique_probes'],1)
            self.assertEqual(r['new_search_queries'],0);self.assertFalse(r['recovery']['E1']['semantic_acceptance'])
            self.assertNotIn('PRIVATE PUBLISHER TEXT',json.dumps(r))
            make().run(lambda a:self.fail('Repeated extract'),lambda a:self.fail('Repeated feed call'))
    def test_failed_wrapper_feed_fallback(self):
        jobs,pool,h,rows=self.fixture();feed='https://www.bbc.com/feed'
        direct=dict(pool[0],url='https://www.bbc.com/news/direct',_route='publisher_feed_index')
        with tempfile.TemporaryDirectory() as t,patch.object(locator,'FEEDS',[('x','BBC',feed)]):
            g=Recovery(jobs,pool,h,'2026-12-11T18:00:00+00:00',rows,Path(t)/STATE)
            def extract(a):
                if extractor.google_url(a['url']):return {'status':'google_news_unresolved','text':''}
                return {'status':'article','text':'PRIVATE BODY','resolved_url':a['url']}
            g.run(extract,lambda selected:([{'feed':feed,'status':'ok','items':1}],[direct]))
            r=g.report();self.assertEqual(r['unique_probes'],2);self.assertEqual(len(r['feeds']),1)
            self.assertEqual(r['recovery']['E1']['status'],'candidate_body_available')
    def test_unsafe_resolved_not_accepted_and_probe_bound(self):
        jobs,pool,h,rows=self.fixture()
        rows['E1']=[dict(rows['E1'][0],url='https://news.google.com/rss/articles/NEW'+str(i)) for i in range(8)]
        with tempfile.TemporaryDirectory() as t,patch.object(locator,'FEEDS',[]):
            g=Recovery(jobs,pool,h,'2026-12-11T18:00:00+00:00',rows,Path(t)/STATE)
            g.run(lambda a:{'status':'article','text':'not acceptable','resolved_url':'https://evil.test/article'})
            self.assertEqual(g.report()['unique_probes'],4)
            self.assertEqual(g.report()['recovery']['E1']['status'],'recovery_unresolved')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--previous-report');p.add_argument('--previous-checkpoint')
    p.add_argument('--validity-report');p.add_argument('--validity-checkpoint')
    p.add_argument('--self-test',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:
        base.CACHE=Path('.v57_7_2_1_validity_input');base.checkpoint('restore',a.validity_checkpoint)
        private=json.loads((base.CACHE/'source-private-validity-input.json').read_text());state=json.loads((base.CACHE/'validity.json').read_text())
        jobs,pool,h,end=allocation.prepare(json.loads(Path(a.validity_report).read_text()),private,state)
        base.CACHE=Path('.v57_7_2_1_previous_input');base.checkpoint('restore',a.previous_checkpoint)
        old=json.loads((base.CACHE/'source-private-allocation.json').read_text())
        rows=prepare(json.loads(Path(a.previous_report).read_text()),old,jobs,pool,h,end)
        base.CACHE=CACHE
        g=Recovery(jobs,pool,h,end,rows,CACHE/STATE)
        try:g.run()
        finally:engine.atomic_json(REPORT,g.report())
