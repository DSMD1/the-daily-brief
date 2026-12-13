"""V57.6.4 final scoped integration verification, not a fresh full edition run."""
import argparse,copy,json,os,tempfile,unittest
from collections import Counter,defaultdict
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_gap as gap
import test_editorial_integration as pilot
import test_event_consolidation as legacy
import event_relationship as relationship
from test_editorial_efficiency import canonical,sha,need,exact,chunks

VERSION='57.6.4'
CACHE=Path('.v57_6_4_integration_cache')
REPORT=Path('editorial-relationship-integration-report.json')
LIMIT=8

def prepare(r):
    need(sha(canonical(r))==gap.INTEGRATION_HASH and r['complete'] is True,'Unexpected frozen report')
    registry={s['id']:dict(s,candidate_tags=s['tags']) for s in r['baseline']['candidates']}
    units=r['units'];need(len(units)==102,'Unit census')
    owner={i:u['parent_event_id'] for u in units for i in u['clean_proposal_ids']}
    need(len(owner)==119,'Clean proposal census')
    by={}
    for u in units:
        i=u['parent_event_id']
        need(u['unit_id']==f'U{i:04d}' and i not in by,'Invalid frozen unit identity')
        need(pilot.anchors(registry,u['source_ids'])==u['original_sources'],'Frozen source mismatch')
        by[i]={'id':i,'origin_proposal_id':i,'source_ids':u['source_ids'],'original_sources':u['original_sources'],
               'title':u['original_sources'][0]['title'],'event_summary':'','section':u['sections'][0],'tier':u['prior_tier'],
               'kind':'uncertain' if u['identity_review_required'] else u['kind'],'local_priority':u['local_scout_priority']}
    scope=defaultdict(lambda:{'historical_proposal_pairs':[],'original_attachments':[]})
    internal=0
    for k,v in r['identity_decisions'].items():
        a,b=pilot.pair_sort(k);x,y=owner[a],owner[b]
        if x==y:internal+=1;continue
        scope[legacy.pair_id(x,y)]['historical_proposal_pairs'].append({'pair_id':k,'relationship':v['relationship']})
    event_owner={k:int(e['lead_unit_id'][1:]) for k,e in r['event_key_map'].items()}
    for a in r['final_composition']['articles']:
        for s in a['supplements']:
            k=legacy.pair_id(event_owner[a['primary']],event_owner[s['key']])
            scope[k]['original_attachments'].append({'primary':a['primary'],'supplement':s['key']})
    need(internal==18 and len(scope)==9 and sum(len(v['historical_proposal_pairs']) for v in scope.values())==14 and sum(len(v['original_attachments']) for v in scope.values())==4,'Shadow census changed')
    data=[{'pair_id':k,'a':by[pilot.pair_sort(k)[0]],'b':by[pilot.pair_sort(k)[1]]} for k in sorted(scope,key=pilot.pair_sort)]
    return registry,by,data,dict(scope)

def replay_original(r,registry):
    units=r['units'];events,lookup,_=pilot.make_events(units,r['assessments'])
    need(events==r['event_key_map'],'Frozen event replay mismatch')
    selected,ledger,conflicts=pilot.materialize(events,lookup,units,r['final_composition'],r['ranking'],r['worth'],r['independent_audit'],r['group_resolutions'],r['orphan_resolutions'],r['complementarity_reviews'],registry)
    need(selected==r['selected_articles'] and ledger==r['publication_ledger'] and conflicts==r['source_conflicts'],'Frozen article replay mismatch')
    return {'exact_match':True,'articles':len(selected),'planned_events':sum(v['status']=='planned' for v in ledger),'held_events':sum(v['status']=='held' for v in ledger),'supplements':sum(len(a['supplements']) for a in selected),'source_conflicts':len(conflicts)}

def shadow(r,registry,by,scope,rows):
    resolved=pilot.relationship_decisions(rows,by)
    decisions={k:v['legacy'] for k,v in resolved.items()}
    groups,blocked=legacy.consolidate(list(by.values()),pilot.effective_relationships(list(by.values()),decisions))
    units=pilot.make_units(list(by.values()),groups,registry)
    pilot.apply_relationship_flags(units,resolved)
    own={i:u['unit_id'] for u in units for i in u['clean_proposal_ids']}
    need(sorted(own)==sorted(by),'Frozen units lost')
    need({i for u in units for i in u['source_ids']}=={i for p in by.values() for i in p['source_ids']},'Frozen sources lost')
    old_event={k:int(e['lead_unit_id'][1:]) for k,e in r['event_key_map'].items()}
    unit_key={u['unit_id']:u['unit_id'] for u in units}
    context=pilot.identity_context(list(by.values()),units,decisions,unit_key)
    changed=[g['proposal_ids'] for g in groups if len(g['proposal_ids'])>1]
    touched={i for g in changed for i in g}
    attachments=[]
    for k,v in scope.items():
        for a in v['original_attachments']:
            x,y=old_event[a['primary']],old_event[a['supplement']]
            attachments.append(dict(a,pair_id=k,identity=resolved[k]['identity'],information=resolved[k]['information'],
                status='reassessment_required' if x in touched or y in touched else 'preserved_for_separate_complementarity_review'))
    return {'original_units':len(by),'shadow_units':len(units),'source_count':len({i for u in units for i in u['source_ids']}),
            'all_frozen_units_and_sources_preserved':True,'provisional_merge_groups':changed,'blocked_merge_pairs':blocked,
            'identity_counts':dict(Counter(v['identity'] for v in resolved.values())),
            'information_counts':dict(Counter(v['information'] for v in resolved.values())),
            'identity_context':context,'units':units,'resolved':resolved,'original_attachment_status':attachments,
            'articles_requiring_reassessment':[a['article_id'] for a in r['selected_articles'] if any(old_event[k] in touched for k in [a['primary_key']]+[s['event_key'] for s in a['supplements']])],
            'new_edition_generated':False}

class Integration(base.Audit):
    def __init__(self,path):
        self.r=json.loads(Path(path).read_text());self.registry,self.by,self.data,self.scope=prepare(self.r)
        self.digest=sha(canonical([VERSION,gap.INTEGRATION_HASH,relationship.PROMPT,self.data]))
        self.path=CACHE/'integration.json';self.fake=None;self.stop='interrupted';self.out={}
        need(self.path.exists() or not any(CACHE.glob('*.json')),'Wrong checkpoint')
        self.s=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':self.digest,'tasks':{},'diagnostics':[]}
        need(self.s['version']==VERSION and self.s['input_sha256']==self.digest,'Checkpoint mismatch')
        self.save()
    def write(self):
        engine.atomic_json(REPORT,{'version':VERSION,'complete':self.stop=='complete','stop_reason':self.stop,'input_sha256':self.digest,'integration_sha256':gap.INTEGRATION_HASH,'api_attempts':dict(engine.ATTEMPTS),'request_ceiling':LIMIT,'diagnostics':self.s['diagnostics'],'scope':self.scope,'results':self.out,'limitations':['Nine distinct existing cross-unit pairs, including all four existing supplement pairs; 18 original internal pair judgments cannot be reconstructed from the frozen unit-level report.','Original article plan replay checks compatibility only, not editorial quality. Shadow units are already consolidated; this experiment cannot detect false merges inside them or test discovery recall.','Actual pilot opt-in wiring tested with deterministic fake AI end-to-end; shadow live calls use same identity rubric and validator but frozen unit input rather than original clean proposal payloads.','No revised article plan, no factual verification, no production adoption or publishing. Changed units require fresh downstream assessment.']})
    def split_review(self,name,data):
        try:return self.call(name,relationship.PROMPT,data,relationship.validate)['relationships']
        except engine.ResponseFormatError:
            if len(data)<=1:raise
            m=len(data)//2;return self.split_review(name+':L',data[:m])+self.split_review(name+':R',data[m:])
    def run(self):
        engine.load_budget();engine.BLOCKED.add('gemini-3.8-flash');orig=engine.request_model
        try:
            self.out['original_replay']=replay_original(self.r,self.registry);self.write()
            with patch.object(engine,'request_model',lambda m,p,k,s:self.log(orig,m,p,k,s)):
                self.out['reviews']=[]
                for n,b in enumerate(chunks(self.data,5)):
                    self.out['reviews']+=self.split_review('shadow_'+str(n),b);self.write()
                exact(self.out['reviews'],'pair_id',self.scope)
                self.out['shadow']=shadow(self.r,self.registry,self.by,self.scope,self.out['reviews'])
            self.stop='complete'
        except Exception as e:self.stop=type(e).__name__;raise
        finally:self.write()

class Tests(unittest.TestCase):
    def row(self,p,identity='related_event',info='complementary',perspective='independent_development'):
        return {'pair_id':p['pair_id'],'identity':identity,'perspective':perspective,'information':info,
                'mixed_a':False,'mixed_b':False,'reason':'fixture','information_reason':'fixture',
                **{'evidence_'+s:{'source_id':p[s]['original_sources'][0]['id'],'quote':p[s]['original_sources'][0]['title']} for s in ('a','b')}}
    def test_flag_projection(self):
        by={i:{'id':i,'kind':'event','original_sources':[{'id':i,'title':str(i)}]} for i in (1,2,3)}
        p={'pair_id':'1:2','a':by[1],'b':by[2]}
        q={'pair_id':'2:3','a':by[2],'b':by[3]}
        rows=[self.row(p,'same_event','possible_conflict','different_angle'),self.row(q,'uncertain','uncertain','uncertain')]
        rr=pilot.relationship_decisions(relationship.validate({'relationships':rows},[p,q])['relationships'],by)
        units=[{'clean_proposal_ids':[1,2],'identity_review_required':False},{'clean_proposal_ids':[3],'identity_review_required':False}]
        pilot.apply_relationship_flags(units,rr)
        self.assertTrue(units[0]['information_review_required']);self.assertFalse(units[1]['information_review_required'])
        self.assertTrue(all(x['identity_review_required'] for x in units))
    def test_conflict_independent(self):
        by={i:{'id':i,'kind':'event','original_sources':[{'id':i,'title':str(i)}]} for i in (1,2)}
        p={'pair_id':'1:2','a':by[1],'b':by[2]}
        rr=pilot.relationship_decisions([self.row(p,'same_event','possible_conflict','different_angle')],by)
        u=[{'clean_proposal_ids':[1,2],'identity_review_required':False}]
        pilot.apply_relationship_flags(u,rr);self.assertFalse(u[0]['identity_review_required']);self.assertTrue(u[0]['information_review_required'])
    def test_shadow_run_finalizes_cached_reviews(self):
        raw=pilot.Tests().fixture();reg=pilot.source_registry(raw)
        by={i:{'id':i,'origin_proposal_id':i,'source_ids':[i],
                'original_sources':pilot.anchors(reg,[i]),'title':reg[i]['title'],
                'event_summary':'','section':'香港','tier':'recommended',
                'kind':'event','local_priority':False} for i in (1,2)}
        p={'pair_id':'1:2','a':by[1],'b':by[2]}
        scope={'1:2':{'historical_proposal_pairs':[],'original_attachments':[]}}
        g=Integration.__new__(Integration)
        g.r={'event_key_map':{},'selected_articles':[]}
        g.registry=reg;g.by=by;g.scope=scope;g.data=[p]
        g.out={};g.stop='interrupted';g.write=lambda:None
        g.split_review=lambda name,data:[self.row(item,'same_event','possible_conflict','different_angle') for item in data]
        # Exercise the real run tail and shadow consolidation, not only the coverage helper.
        with patch.object(engine,'load_budget'),patch.object(engine,'BLOCKED',set()),patch(__name__+'.replay_original',return_value={'exact_match':True}):
            g.run()
        self.assertEqual(g.stop,'complete')
        self.assertEqual(g.out['shadow']['shadow_units'],1)
        self.assertEqual(g.out['shadow']['source_count'],2)
        self.assertTrue(g.out['shadow']['units'][0]['information_review_required'])
        g.split_review=lambda name,data:[]
        with patch.object(engine,'load_budget'),patch.object(engine,'BLOCKED',set()),patch(__name__+'.replay_original',return_value={'exact_match':True}):
            self.assertRaises(ValueError,g.run)
        self.assertNotEqual(g.stop,'complete')
    def test_opt_in_pipeline(self):
        original=pilot.Tests();raw=original.fixture()
        def run(mode):
            with tempfile.TemporaryDirectory() as t,chdir(t),patch.object(engine,'CACHE',Path('.cache')),patch.object(engine,'load_budget'),patch.object(engine,'ATTEMPTS',dict.fromkeys(engine.MODELS,0)):
                Path('raw_news.json').write_text(json.dumps(raw))
                seen=[]
                def fake(stage,data):
                    if stage.startswith('identity_discovery'):return {'pairs':[{'a':1,'b':2}]}
                    if mode and stage.startswith('identity_pairs'):return {'relationships':[self.row(p) for p in data]}
                    if stage=='compose':
                        if mode:
                            rr=data['context']['relationship_metadata'];self.assertTrue(any({v['from'],v['to']}=={'E001','E002'} for v in rr));self.assertTrue(all(v['information']=='not_comparable' for v in rr))
                        seen.append(stage)
                    return original.fake(stage,data)
                p=pilot.Pilot(ask_override=fake,baseline_override=original.baseline,relationship_mode=mode);p.run()
                r=json.loads(pilot.REPORT.read_text());h=json.loads(pilot.HANDOFF.read_text());self.assertTrue(r['complete']);self.assertFalse(h['publication_authorized']);self.assertEqual(seen,['compose'])
                self.assertEqual(len(r['selected_articles']),3)
                if mode:
                    self.assertEqual(r['relationship_reviews']['1:2']['identity'],'related_event')
                    self.assertIn('relationship_reviews',h)
                else:self.assertNotIn('relationship_reviews',h)
                self.assertRaises(ValueError,pilot.Pilot,relationship_mode=not mode)
                return p.override_calls,[(a['primary_key'],a['source_ids'],a['tier']) for a in r['selected_articles']]
        self.assertEqual(run(False),run(True))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--self-test',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE;base.LIMIT=LIMIT
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    elif a.prepare_only:
        r=json.loads(Path(a.input).read_text());reg,by,data,scope=prepare(r);print(json.dumps({'units':len(by),'pairs':len(data),'original_replay':replay_original(r,reg)},ensure_ascii=False))
    else:Integration(a.input).run()
