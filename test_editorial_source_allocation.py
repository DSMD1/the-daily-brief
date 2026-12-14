"""V57.7.2 bounded source recovery pilot, separate from semantic evidence acceptance."""
import argparse, copy, json, tempfile, unittest
from pathlib import Path
from datetime import datetime,timedelta
from collections import Counter
from unittest.mock import patch
import edit_news_v2 as engine
import extract_article as extractor
import test_editorial_efficiency as base
import test_editorial_source_validity as validity
import test_source_discovery as discovery
import test_source_locator as locator
from evidence_selection_rules import screen,canon

VERSION='57.7.2'
CACHE=Path('.v57_7_2_allocation_cache')
REPORT=Path('editorial-source-allocation-report.json')
VALIDITY_HASH='53ffa936bdd1a6b5f780764b64f5457f007c3e5aae0f4d5e0dbac073d1c5ceb4'
MAX_SEARCH=6
MAX_PROBES=12
need=validity.need
sha=validity.sha
canonical=validity.canonical
# Known risks from J011 and V57.7.1, not model-generated corrections.
SCOPE_CASES={'E064':'Distinguish separate policy actions and shared source 281',
             'E015':'Clarify supplement relationship after recovery',
             'E014':'Separate pay decision, testimony and chip policy',
             'E022':'Check shared testimony and independent developments',
             'E069':'Distinguish selection, inauguration and reactions',
             'E032':'Distinguish incident and claim scope',
             'E023':'Clarify shared incident versus reporting angle'}
LEVEL={'exceptional':0,'high':1,'moderate':2,'low':3}
TIER={'essential':0,'recommended':1,'worth_knowing':2,'category_only':3}

def allocate(h,r,data):
    by={x['id']:x for x in data};reviews={x['id']:x for x in r['reviews']}
    need(set(by)=={x['event_key'] for x in h['sample']},'Sample mismatch')
    need(set(reviews)|set(r['pending_event_ids'])==set(by) and not set(reviews)&set(r['pending_event_ids']),'Incomplete review ledger')
    jobs=[]
    for k,d in by.items():
        j=h['handoff']['jobs'][k];v=reviews.get(k)
        body=any(x['level']=='body' for x in d['sources'])
        need([s['source_id'] for s in d['sources']]==j['source_ids'],'Source ownership mismatch')
        flags=[]
        if j['identity_review_required'] or j['article_identity_review_required']:flags.append('original_identity_flag')
        if j['information_review_required']:flags.append('original_information_flag')
        if j['source_ownership_review_ids']:flags.append('shared_source_ownership')
        if k in SCOPE_CASES:flags.append('known_scope_risk')
        if v and v['feedback_candidates']:flags.append('validity_feedback')
        gaps=[c['claim_id'] for c in v['claims'] if c['status'] in ('partial','unresolved','rss_only','contradicted','conflicting')] if v else [c['claim_id'] for c in d['claims']]
        # Failed individual source URLs alone do not justify a new research task.
        if not body:route='source_recovery'
        elif flags or gaps or not v:route='existing_evidence_review'
        else:route='no_new_research'
        jobs.append({'id':k,'article_id':j['article_id'],'role':j['role'],'tier':j['tier'],
                     'importance':j['newsworthiness']['level'],'route':route,'flags':flags,
                     'claim_gaps':gaps,'scope_objective':SCOPE_CASES.get(k),
                     'validity_review_present':v is not None,'source_ids':j['source_ids'],
                     'publication_authorized':False})
    # Importance-first within recovery, placement only breaks ties. No category quotas or weighted score.
    return sorted(jobs,key=lambda x:({'source_recovery':0,'existing_evidence_review':1,'no_new_research':2}[x['route']],LEVEL.get(x['importance'],4),TIER[x['tier']],x['id']))

def prepare(r,private,state):
    need(sha(canonical(r))==VALIDITY_HASH and r['complete'] is False,'Pinned partial validity report mismatch')
    h=private['handoff_report'];original=private['integration_report'];data=private['data']
    need(sha(canonical(h))==validity.HANDOFF_HASH and sha(canonical(original))==validity.handoff.FROZEN_REPORT,'Pinned inputs mismatch')
    need(state['input_sha256']==r['input_sha256']==sha(canonical([validity.VERSION,validity.HANDOFF_HASH,validity.PROMPT,data])),'Validity input mismatch')
    # Revalidate every private input against public acquisition evidence.
    for d in data:
        for s in d['sources']:
            p=h['source_results'][str(s['source_id'])]
            need(sha(s['text'].encode())==p['text_sha256'] and len(s['text'])==p['characters'],'Body hash mismatch')
    jobs=allocate(h,r,data)
    need({j['id'] for j in jobs if j['route']=='source_recovery'}=={'E015','E054','E058'},'Recovery census mismatch')
    registry={s['id']:s for s in original['baseline']['candidates']}
    need(len(registry)==805,'Catalog mismatch')
    pool=[{'id':i,'title':s['title'],'source':s['publisher'],'url':s['url'],'published_at':s['published_at'],'summary':''} for i,s in registry.items()]
    return jobs,pool,h,original['collected_at']

class Pilot:
    def __init__(self,jobs,pool,h,end,path):
        self.jobs=jobs;self.pool=pool;self.end=datetime.fromisoformat(end);self.path=Path(path)
        self.old={canon(x['resolved_url']) for x in h['source_results'].values()}
        self.old|={canon(x['url']) for x in pool if str(x['id']) in h['source_results']}
        self.digest=sha(canonical([VERSION,VALIDITY_HASH,jobs,pool,end,sorted(map(str,self.old))]))
        self.state=json.loads(self.path.read_text()) if self.path.exists() else {'input_sha256':self.digest,'queries':{},'probes':{},'results':{}}
        need(self.state['input_sha256']==self.digest,'Allocation checkpoint mismatch')
        self.save()
    def save(self):engine.atomic_json(self.path,self.state)
    def run(self,search=discovery.external,extract=extractor.extract):
        # Existing V56 locator + lexical screen; ranking is not identity acceptance.
        idx={a['id']:a for a in self.pool}
        freq=Counter(w for a in self.pool for w in discovery.terms(a['title']))
        for j in self.jobs:
            k=j['id']
            if j['route']!='source_recovery' or k in self.state['results']:continue
            anchors=[idx[i] for i in j['source_ids']]
            candidates={}
            def add(a,origin):
                for _,route,u in ([(1,'direct',a['url'])] if extractor.allowed(a['url']) else locator.locate(a,self.pool)[0]):
                    key=canon(u)
                    if key in self.old:continue
                    # rank only; do not call a search match relevant yet.
                    rank=screen(a,anchors)
                    c={**a,'url':u,'origin':origin,'locator_route':route,'score':rank['score']}
                    if key not in candidates or candidates[key]['score']<c['score']:candidates[key]=c
            for a in self.pool:
                if a['id'] in j['source_ids'] or screen(a,anchors)['score']<=0:continue
                add(a,'internal')
            # First try the best direct original-pool leads. If body remains absent, use external discovery.
            tried=[];found=[]
            def attempt(cs,limit):
                for a in sorted(cs,key=lambda x:(-x['score'],x['url'])):
                    if len(tried)>=limit or found:break
                    key=sha(canonical(canon(a['url'])))
                    if key in tried:continue
                    if key not in self.state['probes']:
                        if len(self.state['probes'])>=MAX_PROBES:break
                        # Record reservation before network access; completed probes are reusable.
                        self.state['probes'][key]={'candidate':a,'result':None};self.save()
                    p=self.state['probes'][key]
                    if p['result'] is None:
                        raw=extract(p['candidate']);p['result']={f:raw.get(f,'') for f in ('status','text','method','resolved_url')}
                        self.save()
                    tried.append(key);r=p['result']
                    if r['status']=='article' and r['text'].strip() and canon(r['resolved_url'] or a['url']) not in self.old:found.append(key)
            attempt(list(candidates.values()),2)
            if not found:
                for q in discovery.queries(anchors,freq):
                    if found or len(tried)>=4:break
                    key=sha(canonical([q,self.end.isoformat()]))
                    if key not in self.state['queries']:
                        if len(self.state['queries'])>=MAX_SEARCH:break
                        rows,logs=search(q,self.end-timedelta(hours=48),self.end)
                        self.state['queries'][key]={'query':q,'rows':rows,'logs':logs};self.save()
                    for a in self.state['queries'][key]['rows']:add(a,'external')
                    attempt(list(candidates.values()),4)
            self.state['results'][k]={'tried':tried,'candidate_body_keys':found,
                                      'status':'candidate_body_available' if found else 'recovery_unresolved',
                                      'semantic_acceptance':False}
            self.save()
    def report(self):
        probes={}
        for k,p in self.state['probes'].items():
            a=p['candidate'];r=p['result'] or {}
            probes[k]={'title':a['title'],'publisher':a['source'],'url':a['url'],'origin':a['origin'],'score':a['score'],
                       'status':r.get('status','pending'),'characters':len(r.get('text','')),
                       'text_sha256':sha(r.get('text','').encode()),'resolved_url':r.get('resolved_url','')}
        return {'version':VERSION,'input_sha256':self.digest,'validity_sha256':VALIDITY_HASH,
                'complete':set(self.state['results'])=={j['id'] for j in self.jobs if j['route']=='source_recovery'},
                'api_requests':0,'jobs':self.jobs,'routes':dict(Counter(j['route'] for j in self.jobs)),
                'recovery':self.state['results'],'candidate_probes':probes,
                'search_queries':len(self.state['queries']),'search_ceiling':MAX_SEARCH,'unique_probes':len(probes),'probe_ceiling':MAX_PROBES,
                'search_diagnostics':[{'query':q['query'],'engines':[{k:v for k,v in l.items() if k in ('engine','status','returned','in_window')} for l in q['logs']]} for q in self.state['queries'].values()],
                'publication_authorized':False,'plan_unchanged':True,
                'limitations':['Purposive three-event source recovery pilot; not a whole-edition resource optimization.',
                'Known scope risks retained; no new semantic judgment or cancellation of old flags.',
                'Search and probe ceilings are experiment bounds, not daily quotas.',
                'Stopping at first available candidate body is a probe stop, not a sufficiency decision.',
                'Historical search window and current access can limit recovery; all candidate bodies require separate semantic review.',
                'No new AI, writer, background search, or production adoption.']}

class Tests(unittest.TestCase):
    def test_routes(self):
        data=[{'id':'E001','sources':[{'source_id':1,'level':'body'}],'claims':[{'claim_id':'C1'}]},
              {'id':'E002','sources':[{'source_id':2,'level':'headline'}],'claims':[{'claim_id':'C1'}]},
              {'id':'E003','sources':[{'source_id':3,'level':'body'}],'claims':[{'claim_id':'C1'}]}]
        def job(k,i,flag):return {'article_id':k,'role':'primary','tier':'category_only','newsworthiness':{'level':'moderate'},
            'identity_review_required':flag,'article_identity_review_required':False,'information_review_required':False,
            'source_ownership_review_ids':[],'source_ids':[i]}
        h={'sample':[{'event_key':d['id']} for d in data],'handoff':{'jobs':{d['id']:job(d['id'],i,i==3) for i,d in enumerate(data,1)}}}
        r={'pending_event_ids':['E002'],'reviews':[{'id':k,'claims':[{'claim_id':'C1','status':'supported_by_body'}],
            'feedback_candidates':[],'research_needs':[{'kind':'source_recovery_or_relevance'}]} for k in ('E001','E003')]}
        self.assertEqual([(x['id'],x['route']) for x in allocate(h,r,data)],[('E002','source_recovery'),('E003','existing_evidence_review'),('E001','no_new_research')])
    def test_no_probe_for_review_only(self):
        with tempfile.TemporaryDirectory() as t:
            p=Pilot([{'id':'E1','route':'existing_evidence_review'}],[],{'source_results':{}},'2026-12-11T18:00:00+00:00',Path(t)/'p.json')
            p.run(lambda *a:self.fail('Unexpected search'),lambda *a:self.fail('Unexpected extract'))
            self.assertEqual(p.report()['unique_probes'],0)
    def test_internal_recovery_and_resume(self):
        pool=[{'id':1,'title':'Harbor ferry strike new timetable','source':'BBC','url':'https://www.bbc.com/news/a','published_at':'2026-12-11T10:00:00+00:00','summary':''},
              {'id':2,'title':'Harbor ferry strike new timetable confirmed','source':'BBC','url':'https://www.bbc.com/news/b','published_at':'2026-12-11T10:00:00+00:00','summary':''}]
        h={'source_results':{'1':{'resolved_url':pool[0]['url']}}};jobs=[{'id':'E1','route':'source_recovery','source_ids':[1]}]
        with tempfile.TemporaryDirectory() as t:
            def make():return Pilot(jobs,pool,h,'2026-12-11T18:00:00+00:00',Path(t)/'p.json')
            p=make();p.run(lambda *a:self.fail('Unnecessary search'),lambda a:{'status':'article','text':'PRIVATE TEXT','resolved_url':a['url']})
            r=p.report();self.assertEqual(r['unique_probes'],1);self.assertFalse(r['recovery']['E1']['semantic_acceptance'])
            self.assertNotIn('PRIVATE TEXT',json.dumps(r))
            q=make();q.run(lambda *a:self.fail('Repeated search'),lambda *a:self.fail('Repeated extract'));self.assertTrue(q.report()['complete'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--report');p.add_argument('--validity-checkpoint');p.add_argument('--self-test',action='store_true')
    p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:
        base.CACHE=Path('.v57_7_2_input_cache');base.checkpoint('restore',a.validity_checkpoint)
        private=json.loads((base.CACHE/'source-private-validity-input.json').read_text());state=json.loads((base.CACHE/'validity.json').read_text())
        base.CACHE=CACHE
        jobs,pool,h,end=prepare(json.loads(Path(a.report).read_text()),private,state)
        g=Pilot(jobs,pool,h,end,CACHE/'source-private-allocation.json')
        try:g.run()
        finally:engine.atomic_json(REPORT,g.report())
