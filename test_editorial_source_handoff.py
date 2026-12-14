"""V57.7 event-scoped source handoff; no AI research, writing, or publishing."""
import argparse, copy, hashlib, json, os, tempfile, unittest
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import edit_news_v2 as engine
import extract_article as extractor
import test_editorial_integration as pilot
import test_editorial_efficiency as base

VERSION='57.7'
CACHE=Path('.v57_7_source_cache')
STATE='source-private-handoff.json'
REPORT=Path('editorial-source-handoff-report.json')
FROZEN_REPORT='beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d'
FROZEN_RAW='eb6d6d21ef58046f7ad970c8842bfbe5b7f78c89233c5d6b4dcde3a666299508'
# Fixed before extraction: all four primary/supplement pairs, plus four known identity/scope challenges.
SAMPLE=('E038','E063','E064','E015','E014','E022','E054','E058','E069','E032','E033','E023')
TIERS={'essential','recommended','worth_knowing','category_only'}

def need(ok,msg):
    if not ok:raise ValueError(msg)
def canonical(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def ids(v,label):
    need(isinstance(v,list) and bool(v) and all(type(i) is int and i>0 for i in v) and len(v)==len(set(v)),label)
    return set(v)

def build_jobs(plan,registry):
    """Preserve article and event ownership independently; never flatten a composite article."""
    need(plan.get('status')=='provisional_editorial_plan' and plan.get('publication_authorized') is False,'Untrusted plan status')
    ledger={}
    for row in plan['event_ledger']:
        k=row['key'];need(k not in ledger and row['status'] in ('planned','held'),'Invalid ledger key/status')
        need(ids(row['event_record']['source_ids'],'Invalid event sources')<=set(registry),'Unknown ledger source')
        ledger[k]=row
    plan_reg={}
    for s in plan['source_registry']:
        i=s['id'];need(type(i) is int and i in registry and i not in plan_reg and s==registry[i],'Registry mismatch')
        plan_reg[i]=s
    jobs={};owners=defaultdict(set);articles=set();article_map={}
    for a in plan['articles']:
        pk=a['primary_key']; aid=a['article_id']
        need(aid not in articles and a['tier'] in TIERS and a['publication_authorized'] is False,'Invalid article')
        articles.add(aid)
        members=[(pk,a['primary'],'primary')]+[(s['event_key'],s,'supplement') for s in a['supplements']]
        combined=set();article_map[aid]=[]
        for k,e,role in members:
            need(k not in jobs and k in ledger and ledger[k]['status']=='planned' and ledger[k]['article_primary_key']==pk,'Invalid event assignment')
            original=ledger[k]['event_record']
            need(all(e.get(f)==v for f,v in original.items()),'Event record changed')
            ss=ids(e['source_ids'],'Invalid assigned source list')
            need(ss<=set(plan_reg),'Source absent from plan registry')
            combined|=ss;article_map[aid].append(k)
            for i in ss:owners[i].add(k)
            jobs[k]={'event_key':k,'unit_id':e['event_id'],'article_id':aid,'primary_key':pk,'role':role,
                     'tier':a['tier'],'display_order':a['display_order'],'article_rank':a['rank'],
                     'title':e['event_title'],'source_ids':list(e['source_ids']),
                     'identity_review_required':bool(e['identity_review_required']),
                     'article_identity_review_required':bool(a['identity_review_required']),
                     'information_review_required':bool(e.get('information_review_required',False)),
                     'source_ownership_review_ids':[],'evidence_status':'unverified',
                     'supplement_relation':{f:copy.deepcopy(e[f]) for f in ('editorial_reason','planned_information','source_references','complementarity_review') if f in e} if role=='supplement' else None}
        need(combined==ids(a['source_ids'],'Invalid article source list'),'Article union mismatch')
    need(set(jobs)=={k for k,r in ledger.items() if r['status']=='planned'},'Missing or extra planned event')
    need(set(owners)==set(plan_reg),'Unexpected or missing registry sources')
    shared={i:sorted(v) for i,v in owners.items() if len(v)>1}
    documented={s['source_id']:sorted(s['event_keys']) for s in plan['source_conflicts']}
    need(len(documented)==len(plan['source_conflicts']) and documented==shared,'Shared ownership mismatch')
    for k,j in jobs.items():j['source_ownership_review_ids']=[i for i in j['source_ids'] if i in shared]
    # Held events retain provenance, but are not acquisition jobs.
    held={k:copy.deepcopy(r['event_record']) for k,r in ledger.items() if r['status']=='held'}
    return {'jobs':jobs,'article_events':article_map,'held':held,'source_owners':{str(i):sorted(v) for i,v in owners.items()},
            'shared_sources':{str(i):v for i,v in shared.items()},'publication_authorized':False}

def prepare(report,plan,raw_bytes):
    need(sha(canonical(report))==FROZEN_REPORT and report['complete'] is True,'Frozen report mismatch')
    need(sha(raw_bytes)==FROZEN_RAW and report['raw_sha256']==plan['raw_sha256']==FROZEN_RAW,'Raw snapshot mismatch')
    raw=json.loads(raw_bytes);registry=pilot.source_registry(raw)
    need(plan['version']==report['version']=='57.5' and raw['collected_at']==plan['collected_at']==report['collected_at'],'Snapshot metadata mismatch')
    for k,rk in [('articles','selected_articles'),('event_ledger','publication_ledger'),('source_conflicts','source_conflicts'),('ranking','ranking'),('storylines','storylines'),('storyline_conflicts','storyline_conflicts')]:
        need(plan[k]==report[rk],'Plan differs from frozen report: '+k)
    need(plan['identity_challenges']==report['independent_audit']['challenges'],'Identity challenges mismatch')
    need(len(registry)==report['raw_source_count']==805,'Original source census mismatch')
    handoff=build_jobs(plan,registry);jobs=handoff['jobs']
    need((len(handoff['article_events']),len(jobs),len(handoff['held']),len(handoff['source_owners']),len(handoff['shared_sources']))==(89,93,9,151,2),'Frozen handoff census mismatch')
    need(sum(j['role']=='supplement' for j in jobs.values())==4,'Supplement census mismatch')
    # Editorial importance stays separate from placement; no numeric-ID ranking.
    for k,j in jobs.items():
        a=report['assessments'][j['unit_id']]
        j['newsworthiness']={f:copy.deepcopy(a[f]) for f in ('level','dimensions','reason','uncertainty')}
    need(set(SAMPLE)<=set(jobs),'Frozen sample missing')
    sample_ids=sorted({i for k in SAMPLE for i in jobs[k]['source_ids']})
    need(len(SAMPLE)==12 and len(sample_ids)==35,'Frozen sample census mismatch')
    return raw,handoff,sample_ids

def normalize(a,result):
    need(isinstance(result,dict) and isinstance(result.get('status'),str),'Malformed extraction response')
    status=result['status'];body=result.get('text','')
    need(isinstance(body,str),'Malformed extraction text')
    # Distinguish fetched publisher body from original RSS fallback. A body is not verified relevance.
    if status=='article' and not body.strip():status='empty_article'
    if status!='article':body=a.get('summary','') or ''
    need(isinstance(body,str),'Malformed RSS fallback')
    return {'status':status,'text':body[:12000],'method':str(result.get('method','')),
            'resolved_url':result.get('resolved_url') or a['url']}

class Acquisition:
    def __init__(self,raw,handoff,sample,sample_ids,identity,path):
        self.raw=raw;self.handoff=handoff;self.sample=list(sample);self.sample_ids=sorted(sample_ids);self.path=Path(path)
        self.identity=identity
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':identity,'probes':{}}
        need(self.state.get('version')==VERSION and self.state.get('input_sha256')==identity,'Source checkpoint mismatch')
        need(set(self.state['probes'])<={str(i) for i in self.sample_ids},'Foreign cached source')
        self.reused=len(self.state['probes']);self.save()
    def save(self):engine.atomic_json(self.path,self.state)
    def run(self,fetch=extractor.extract,on_progress=lambda:None):
        def one(i):
            a=self.raw['articles'][i-1]
            return normalize(a,fetch(a))
        pending=[i for i in self.sample_ids if str(i) not in self.state['probes']]
        # A shared source ID is fetched once and its body remains unassigned evidence.
        with ThreadPoolExecutor(max_workers=4) as ex:
            futures={ex.submit(one,i):i for i in pending}
            for f in as_completed(futures):
                i=futures[f];self.state['probes'][str(i)]=f.result()
                self.save();on_progress()
    def report(self):
        probes=self.state['probes'];public={}
        for i,r in probes.items():
            public[i]={'status':r['status'],'method':r['method'],'resolved_url':r['resolved_url'],
                       'characters':len(r['text']),'text_sha256':sha(r['text'].encode()),
                       'article_body_available':r['status']=='article' and bool(r['text'].strip())}
        rows=[]
        for k in self.sample:
            job=self.handoff['jobs'][k];ss=job['source_ids']
            done=[i for i in ss if str(i) in public]
            body=[i for i in done if public[str(i)]['article_body_available']]
            rss=[i for i in done if i not in body and public[str(i)]['characters']>0]
            coverage='pending' if len(done)!=len(ss) else 'article_available' if body else 'rss_available' if rss else 'headline_only'
            rows.append({'event_key':k,'role':job['role'],'article_id':job['article_id'],'tier':job['tier'],
                         'source_ids':ss,'completed_source_ids':done,'body_source_ids':body,'rss_source_ids':rss,
                         'availability':coverage,'event_relevance_verified':False,'source_validity_verified':False,
                         'evidence_sufficiency_assessed':False,'publication_authorized':False})
        return {'version':VERSION,'complete':len(probes)==len(self.sample_ids),'input_sha256':self.identity,
                'raw_sha256':FROZEN_RAW,'integration_sha256':FROZEN_REPORT,'api_requests':0,
                'handoff':self.handoff,'sample':rows,'source_results':public,
                'counts':{'articles':len(self.handoff['article_events']),'planned_events':len(self.handoff['jobs']),
                          'held_events':len(self.handoff['held']),'assigned_unique_sources':len(self.handoff['source_owners']),
                          'shared_sources':len(self.handoff['shared_sources']),'sample_events':len(self.sample),
                          'sample_unique_sources':len(self.sample_ids),'source_assignments':sum(len(x['source_ids']) for x in rows),
                          'completed_unique_sources':len(probes),'reused_this_run':self.reused,'new_extractions':len(probes)-self.reused,
                          'source_statuses':dict(Counter(v['status'] for v in public.values())),
                          'event_availability':dict(Counter(x['availability'] for x in rows))},
                'limitations':['Fixed purposive sample, not representative whole-edition retrieval rate.',
                               'Publisher bodies are retrieved now from historical URLs; collection metadata/RSS are frozen, publisher bodies are not.',
                               'Availability does not establish identity, validity, sufficiency, corroboration or permission to publish.',
                               'One source extraction may serve multiple event-specific checks, not an automatic merge.',
                               'No external discovery, new AI calls, feedback decisions, writer or production changes.',
                               'Full fetched text and original RSS remain private in encrypted checkpoint. Public report contains metadata only.']}

def inputs(args):
    raw_bytes=Path(args.raw).read_bytes();r=json.loads(Path(args.report).read_text());p=json.loads(Path(args.plan).read_text())
    raw,handoff,sample_ids=prepare(r,p,raw_bytes)
    identity=sha(canonical([VERSION,FROZEN_RAW,sha(canonical(p)),SAMPLE,sample_ids,sha(Path(extractor.__file__).read_bytes())]))
    return raw,handoff,sample_ids,identity

class Tests(unittest.TestCase):
    def fixture(self):
        raw=pilot.Tests().fixture();raw['articles'][0]['summary']='PRIVATE RSS'
        reg=pilot.source_registry(raw)
        def event(i,ss):
            return {'event_id':f'U{i:04d}','lead_unit_id':f'U{i:04d}','unit_ids':[f'U{i:04d}'],
                    'source_ids':ss,'event_title':f'Event {i}','identity_review_required':False}
        e1,e2,e3=event(1,[1,2]),event(2,[2,3]),event(3,[4])
        plan={'status':'provisional_editorial_plan','publication_authorized':False,'source_registry':[reg[i] for i in (1,2,3)],
              'event_ledger':[{'key':k,'status':st,'article_primary_key':p,'event_record':e} for k,st,p,e in
                              [('E001','planned','E001',e1),('E002','planned','E001',e2),('E003','held',None,e3)]],
              'articles':[{'article_id':'A-E001','primary_key':'E001','primary':e1,
                           'supplements':[dict(e2,event_key='E002',planned_information='Separate development')],
                           'source_ids':[1,2,3],'tier':'category_only','display_order':1,'rank':None,
                           'identity_review_required':True,'publication_authorized':False}],
              'source_conflicts':[{'source_id':2,'event_keys':['E001','E002']}]}
        return raw,reg,plan
    def test_handoff_event_scope(self):
        _,reg,p=self.fixture();h=build_jobs(p,reg)
        self.assertEqual(h['jobs']['E001']['source_ids'],[1,2])
        self.assertEqual(h['jobs']['E002']['source_ids'],[2,3])
        self.assertEqual(h['jobs']['E002']['role'],'supplement')
        self.assertEqual(h['jobs']['E001']['tier'],'category_only')
        self.assertEqual(h['jobs']['E002']['source_ownership_review_ids'],[2])
        self.assertEqual(h['shared_sources'],{'2':['E001','E002']})
        self.assertNotIn('E003',h['jobs']);self.assertIn('E003',h['held'])
    def test_flattening_rejected(self):
        _,reg,p=self.fixture();p['articles'][0]['primary']['source_ids']=[1,2,3]
        # Copy ledger event so fixture does not accidentally mutate both sides.
        p['event_ledger'][0]['event_record']=dict(p['event_ledger'][0]['event_record'],source_ids=[1,2])
        self.assertRaises(ValueError,build_jobs,p,reg)
    def test_missing_event_rejected(self):
        _,reg,p=self.fixture();p['articles'][0]['supplements']=[]
        self.assertRaises(ValueError,build_jobs,p,reg)
    def test_unknown_source_or_conflict_rejected(self):
        _,reg,p=self.fixture();p['source_conflicts']=[]
        self.assertRaises(ValueError,build_jobs,p,reg)
        _,reg,p=self.fixture();p['source_registry'][0]=dict(p['source_registry'][0],title='invented')
        self.assertRaises(ValueError,build_jobs,p,reg)
    def test_extraction_once_and_resume(self):
        raw,reg,p=self.fixture();h=build_jobs(p,reg);calls=[]
        def fetch(a):
            calls.append(a['url'])
            if a==raw['articles'][0]:return {'status':'http_403','text':'DO NOT USE HTTP ERROR BODY'}
            if a==raw['articles'][1]:return {'status':'article','text':'PRIVATE PUBLISHER BODY'}
            return {'status':'robots_disallowed','text':''}
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/STATE
            def acq(identity='fixture'):return Acquisition(raw,h,['E001','E002'],[1,2,3],identity,path)
            x=acq();x.run(fetch);out=x.report()
            self.assertEqual(len(calls),3);self.assertTrue(out['complete'])
            self.assertEqual(out['counts']['source_assignments'],4)
            self.assertEqual([v['body_source_ids'] for v in out['sample']],[[2],[2]])
            self.assertTrue(all(not v['event_relevance_verified'] for v in out['sample']))
            self.assertNotIn('PRIVATE',json.dumps(out));self.assertNotIn('DO NOT USE',path.read_text())
            self.assertIn('PRIVATE PUBLISHER BODY',path.read_text())
            y=acq();y.run(lambda a:self.fail('Unnecessary extraction'));self.assertEqual(y.report()['counts']['reused_this_run'],3)
            self.assertRaises(ValueError,acq,'different input')
    def test_empty_body_not_article(self):
        self.assertEqual(normalize({'url':'https://example.invalid','summary':'rss'},{'status':'article','text':''})['status'],'empty_article')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--raw',default='raw_news.json')
    p.add_argument('--report');p.add_argument('--plan');p.add_argument('--prepare-only',action='store_true')
    p.add_argument('--self-test',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    base.CACHE=CACHE
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:
        raw,handoff,ss,digest=inputs(a)
        if a.prepare_only:print(json.dumps({'articles':len(handoff['article_events']),'planned_events':len(handoff['jobs']),
                   'held_events':len(handoff['held']),'unique_sources':len(handoff['source_owners']),
                   'sample':SAMPLE,'sample_sources':len(ss),'input_sha256':digest},ensure_ascii=False))
        else:
            g=Acquisition(raw,handoff,SAMPLE,ss,digest,CACHE/STATE)
            def save_report():engine.atomic_json(REPORT,g.report())
            save_report()
            try:g.run(on_progress=save_report)
            finally:save_report()
