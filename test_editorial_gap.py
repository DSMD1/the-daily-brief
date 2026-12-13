"""V57.6 gap discovery experiment. Frozen title evidence only; never publishes."""
import argparse, json, unittest, tempfile, os
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
from test_editorial_efficiency import need, canonical, sha, rows, exact, txt, chunks

VERSION='57.6'
CACHE=Path('.v57_6_gap_cache')
REPORT=Path('editorial-gap-report.json')
LIMIT=36
INTEGRATION_HASH='beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d'
AUDIT_HASH='d925471dae6124a878ee995b7bf2e3885d5c54164c29f6910106732b9d5a05ab'
RULE=base.RULE
LEVELS={'exceptional','high','moderate','limited','minimal'}
DIMS={'impact','significance','relevance','novelty','knowledge','public_interest','practical'}
GROUP=RULE+'''獨立整理全部提供的來源標題，只有明確指向同一具體事件才合組。不同發展、相同主題或不同時間不等於相同事件。每個 source ID 必須恰好出現一次；混合多個事件或身份不清的標題先單獨保留並標 mixed_or_uncertain，不可強行合併。沒有重要性篩選。JSON {"groups":[{"source_ids":[1,2],"kind":"single_event","reason":"具體身份依據"}]}。'''
BLIND=RULE+'''獨立評估每個候選，只看原始來源標題。新聞價值採七維度 impact,significance,relevance,novelty,knowledge,public_interest,practical，五級 exceptional/high/moderate/limited/minimal。另獨立評估成文價值 standalone/supplement/hold/uncertain，不由前一評級推導。不因正文未取或首頁名額淘汰。不要推測缺失事實。每個 id 恰好一次。JSON {"reviews":[{"id":"G001","level":"moderate","dimensions":["knowledge"],"reason":"新聞價值理由","decision":"standalone","value_reason":"獨立成文理由","confidence":"medium","uncertainty":"","evidence_source_ids":[1]}]}。'''
MATCH=RULE+'''將每個 focus 候選與完整 catalog 的原始來源標題比較。same_event/partial_coverage/related_only/no_match/uncertain。同主題不是同事件，共同來源亦不證明同事件。每列獨立判斷，列具體來源配對；同一事件可有多組不同證據。再獨立判斷原標題是否含相對於已匹配事件的具體新增資訊 new_information/no_new_information/uncertain/not_applicable，不能從標題推斷正文；沒有匹配時用 not_applicable 或 uncertain。每個 focus id 恰好一次。JSON {"reviews":[{"id":"G001","status":"same_event","matches":[{"key":"E001","a_source":1,"b_source":2}],"reason":"身份依據","novelty":"new_information","novelty_reason":"具體新資訊或不確定性"}]}。'''

def stable(items,label):
    return sorted(items,key=lambda x:(sha(canonical([INTEGRATION_HASH,label,x])),str(x)))

def prepare(r,a):
    need(sha(canonical(r))==INTEGRATION_HASH,'Unexpected frozen integration')
    need(sha(canonical(a))==AUDIT_HASH and a['complete'] is True and a['input_sha256']==INTEGRATION_HASH and a['raw_sha256']==r['raw_sha256'],'Unexpected completed audit')
    old,cat,joint,missed,led=base.prepare(r)
    oldmap={x['id']:x for x in old}
    no_match=[x['id'] for x in a['results']['event_matches'] if x['status']=='no_match']
    old_ids={i for k in no_match for i in oldmap[k]['source_ids']}
    scout_ids={x['source_id'] for x in a['results']['scout_nominations']}
    candidates=old_ids|scout_ids
    need((len(no_match),len(old_ids),len(scout_ids),len(old_ids&scout_ids),len(candidates))==(9,12,81,3,90),'Candidate census mismatch')
    pool={x['id']:x for x in r['baseline']['candidates']}
    provenance={i:{'old_ids':[k for k in no_match if i in oldmap[k]['source_ids']], 'scout':i in scout_ids,'controls':[]} for i in sorted(candidates)}
    selected=set(candidates); control_events={}
    by_key={x['key']:x for x in cat}
    # Prespecified deterministic samples, not selected by desired news value.
    for status in ('planned','held'):
        keys=[]
        for k in stable([k for k,l in led.items() if l['status']==status],status):
            ids=set(by_key[k]['source_ids'])
            if ids&selected:continue
            keys.append(k);selected|=ids
            for i in ids:provenance[i]={'old_ids':[],'scout':False,'controls':[{'type':status,'key':k}]}
            if len(keys)==6:break
        need(len(keys)==6,'Insufficient disjoint controls')
        control_events[status]=keys
    negative=stable([x['id'] for x in missed if x['id'] not in selected],'un-nominated-control')[:6]
    need(len(negative)==6,'Insufficient un-nominated controls')
    for i in negative:provenance[i]={'old_ids':[],'scout':False,'controls':[{'type':'un_nominated','key':None}]}
    selected.update(negative)
    def anchor(i):
        s=pool[i];return {'id':i,'title':s['title'],'publisher':s['publisher'],'date':s['published_at']}
    # No category, old article title, nomination reason, placement or provenance in model inputs.
    sources=[anchor(i) for i in stable(selected,'blind-source-order')]
    catalog=[{'key':x['key'],'source_ids':x['source_ids'],'sources':x['sources']} for x in cat]
    need(len(catalog)==102,'Full catalog required')
    return sources,catalog,provenance,control_events,negative,{k:l['status'] for k,l in led.items()}

def validate_group(v,d):
    rr=rows(v,'groups');expected={x['id'] for x in d['sources']};seen=set()
    for g in rr:
        ids=g.get('source_ids')
        need(isinstance(ids,list) and bool(ids) and all(type(i) is int and i in expected for i in ids),'Invalid group source IDs')
        need(len(set(ids))==len(ids) and not seen.intersection(ids),'Duplicate group membership')
        need(g.get('kind') in ('single_event','mixed_or_uncertain') and txt(g.get('reason')),'Invalid group')
        need(g['kind']!='mixed_or_uncertain' or len(ids)==1,'Ambiguous source must remain separate')
        seen.update(ids)
    need(seen==expected,'Missing source group membership')
    return {'groups':rr}

def validate_blind_row(r,u,d):
    need(r.get('level') in LEVELS and r.get('decision') in ('standalone','supplement','hold','uncertain') and r.get('confidence') in ('high','medium','low'),'Invalid blind judgment')
    dims=r.get('dimensions')
    need(isinstance(dims,list) and all(isinstance(x,str) and x in DIMS for x in dims) and len(set(dims))==len(dims),'Invalid dimensions')
    need(r['level'] not in ('exceptional','high','moderate') or bool(dims),'Missing value dimensions')
    need(txt(r.get('reason')) and txt(r.get('value_reason')) and isinstance(r.get('uncertainty'),str),'Missing independent reasons')
    ids=r.get('evidence_source_ids')
    allowed={x['id'] for x in u['sources']}
    need(isinstance(ids,list) and bool(ids) and all(type(i) is int and i in allowed for i in ids) and len(set(ids))==len(ids),'Wrong blind evidence ownership')
    return r

def validate_match_row(r,u,d):
    need(r.get('status') in ('same_event','partial_coverage','related_only','no_match','uncertain') and txt(r.get('reason')),'Invalid match')
    need(r.get('novelty') in ('new_information','no_new_information','uncertain','not_applicable') and txt(r.get('novelty_reason')),'Invalid novelty')
    mm=rows(r,'matches');cat={x['key']:x for x in d['catalog']};allowed={x['id'] for x in u['sources']}
    need(r['status'] not in ('same_event','partial_coverage','related_only') or bool(mm),'Missing match evidence')
    need(r['status']!='no_match' or not mm,'Unexpected match')
    need(bool(mm) or r['novelty'] in ('uncertain','not_applicable'),'Novelty requires match')
    seen=set();unique=[]
    for m in mm:
        need(set(m)=={'key','a_source','b_source'} and isinstance(m['key'],str) and type(m['a_source']) is int and type(m['b_source']) is int,'Invalid evidence fields')
        need(m['key'] in cat and m['a_source'] in allowed and m['b_source'] in cat[m['key']]['source_ids'],'Wrong match ownership')
        k=canonical(m)
        if k not in seen:seen.add(k);unique.append(m)
    return dict(r,matches=unique)

def partial(v,d,validator):
    rr=rows(v,'reviews');by={u['id']:u for u in d['focus']};groups={i:[] for i in by};issues=[];good=[]
    for r in rr:
        i=r.get('id')
        if not isinstance(i,str) or i not in by:issues.append({'id':None,'reason':'Unknown ID'});continue
        groups[i].append(r)
    for i,u in by.items():
        try:
            need(len(groups[i])==1,'Missing or duplicate ID')
            good.append(validator(groups[i][0],u,d))
        except (ValueError,TypeError,KeyError,AttributeError) as e:
            issues.append({'id':i,'reason':str(e)[:180]})
    return {'reviews':good},issues

def flags(group,review,ledger):
    f=[]
    if group['kind']!='single_event':f.append('mixed_or_uncertain_identity')
    status=review['status']; keys=sorted({m['key'] for m in review['matches']})
    if status=='no_match':f.append('candidate_unmatched')
    elif status=='uncertain':f.append('uncertain_match')
    elif status=='partial_coverage':f.append('possible_partial_or_identity_gap')
    elif status=='related_only':f.append('related_not_same_event')
    else:
        if any(ledger[k]=='held' for k in keys):f.append('possible_held_event')
        if any(ledger[k]=='planned' for k in keys):f.append('planned_event_match')
    if review['novelty']=='new_information':f.append('possible_information_gap')
    if review['novelty']=='uncertain':f.append('uncertain_novelty')
    return f

class Gap(base.Audit):
    def __init__(self,input_path,audit_path,fake=None):
        self.r=json.loads(Path(input_path).read_text());self.audit=json.loads(Path(audit_path).read_text())
        self.sources,self.cat,self.provenance,self.control_events,self.negative,self.led=prepare(self.r,self.audit)
        self.digest=sha(canonical([INTEGRATION_HASH,AUDIT_HASH,VERSION,self.sources,self.provenance]))
        self.path=CACHE/'gap.json';self.fake=fake;self.stop='interrupted'
        need(self.path.exists() or not any(CACHE.glob('*.json')),'Wrong or incomplete gap checkpoint')
        self.s=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':self.digest,'tasks':{},'diagnostics':[]}
        need(self.s['version']==VERSION and self.s['input_sha256']==self.digest,'Gap checkpoint input mismatch')
        self.save()
        self.out={}
    def write(self):
        engine.atomic_json(REPORT,{'version':VERSION,'complete':self.stop=='complete','stop_reason':self.stop,'integration_sha256':INTEGRATION_HASH,'audit_sha256':AUDIT_HASH,'input_sha256':self.digest,'raw_sha256':self.r['raw_sha256'],'api_attempts':dict(engine.ATTEMPTS),'request_ceiling':LIMIT,'tasks_saved':len(self.s['tasks']),'diagnostics':self.s['diagnostics'],'candidate_source_count':90,'total_sampled_sources':len(self.sources),'provenance':self.provenance,'control_events':self.control_events,'un_nominated_controls':self.negative,'results':self.out,'limitations':['Selected historical gaps and small deterministic controls; not representative recall estimate.','Conservative title-level grouping, ambiguous mixed sources not split; identity remains provisional.','Blind to historical decisions and sample provenance, not independent human ground truth.','Full event catalog only revealed after blind judgments; novelty is relative to title evidence, not complete articles.','No fact verification, policy change, ranking change or publication.']})
    def batch(self,name,prompt,focus,validator,catalog=None):
        pending=list(focus);stage=0;result=[]
        while pending:
            d={'focus':pending}
            if catalog is not None:d['catalog']=catalog
            task=name+'_'+str(stage)
            cache_key=task+':'+sha(canonical([prompt,d]))
            cached=cache_key in self.s['tasks'];reported=False
            def checked(v,data):
                nonlocal reported
                good,issues=partial(v,data,validator)
                if not cached and not reported:
                    log={'task':task,'outcome':'partial_validation','accepted_ids':[r['id'] for r in good['reviews']],'issues':issues}
                    if log not in self.s['diagnostics']:self.s['diagnostics'].append(log);self.save()
                need(bool(good['reviews']),'No valid rows')
                reported=True
                return good
            good=self.call(task,prompt,d,checked)['reviews'];done={x['id'] for x in good}
            need(bool(done) and done<={x['id'] for x in pending},'Invalid partial progress')
            result+=good
            self.out['partial_batch']={'task':name,'reviews':list(result)};self.write()
            pending=[x for x in pending if x['id'] not in done];stage+=1
        exact(result,'id',[x['id'] for x in focus])
        self.out.pop('partial_batch',None)
        return result
    def run(self):
        engine.load_budget();orig=engine.request_model
        try:
            with patch.object(engine,'request_model',lambda m,p,k,s:self.log(orig,m,p,k,s)):
                g=self.call('group',GROUP,{'sources':self.sources},validate_group)['groups']
                # Stable opaque IDs; no provenance or earlier editorial decisions sent.
                g=sorted(g,key=lambda x:tuple(sorted(x['source_ids'])))
                groups=[dict(x,id='G'+str(n+1).zfill(3)) for n,x in enumerate(g)]
                self.out['groups']=groups;self.write()
                pool={x['id']:x for x in self.sources}
                focus=[{'id':x['id'],'sources':[pool[i] for i in sorted(x['source_ids'])]} for x in groups]
                focus=sorted(focus,key=lambda x:sha(canonical([self.digest,x['id']])))
                self.out['blind_reviews']=[]
                for n,b in enumerate(chunks(focus,12)):
                    self.out['blind_reviews']+=self.batch('blind_'+str(n),BLIND,b,validate_blind_row);self.write()
                exact(self.out['blind_reviews'],'id',[x['id'] for x in focus])
                # Do not pass blind decisions or original plan status to matching model.
                self.out['match_reviews']=[]
                for n,b in enumerate(chunks(focus,12)):
                    self.out['match_reviews']+=self.batch('match_'+str(n),MATCH,b,validate_match_row,self.cat);self.write()
                exact(self.out['match_reviews'],'id',[x['id'] for x in focus])
                bv={x['id']:x for x in self.out['blind_reviews']};mv={x['id']:x for x in self.out['match_reviews']}
                self.out['triage']=[{'id':g['id'],'source_ids':g['source_ids'],'candidate_source_ids':[i for i in g['source_ids'] if self.provenance[i]['old_ids'] or self.provenance[i]['scout']],'control_source_ids':[i for i in g['source_ids'] if self.provenance[i]['controls']],'level':bv[g['id']]['level'],'decision':bv[g['id']]['decision'],'match_status':mv[g['id']]['status'],'matched_keys':sorted({m['key'] for m in mv[g['id']]['matches']}),'flags':flags(g,mv[g['id']],self.led)} for g in groups]
            self.stop='complete'
        except Exception as e:self.stop=type(e).__name__;raise
        finally:self.write()

class Tests(unittest.TestCase):
    def test_group_exact_coverage(self):
        d={'sources':[{'id':1},{'id':2}]}
        good={'groups':[{'source_ids':[1,2],'kind':'single_event','reason':'x'}]}
        self.assertEqual(validate_group(good,d),good)
        for ids in ([1],[1,1,2],[1,2,3],[True,2]):
            self.assertRaises(ValueError,validate_group,{'groups':[dict(good['groups'][0],source_ids=ids)]},d)
        self.assertRaises(ValueError,validate_group,{'groups':[dict(good['groups'][0],kind='mixed_or_uncertain')]},d)
    def test_blind_independent(self):
        u={'id':'G1','sources':[{'id':1}]}
        r={'id':'G1','level':'high','dimensions':['impact'],'reason':'x','decision':'supplement','value_reason':'y','confidence':'medium','uncertainty':'','evidence_source_ids':[1]}
        self.assertEqual(validate_blind_row(r,u,{}),r)
        for bad in (dict(r,evidence_source_ids=[2]),dict(r,dimensions=[]),dict(r,value_reason='')):
            self.assertRaises(ValueError,validate_blind_row,bad,u,{})
    def test_multi_evidence_and_ownership(self):
        u={'id':'G1','sources':[{'id':1}]};d={'catalog':[{'key':'E1','source_ids':[2,3]}]}
        m={'key':'E1','a_source':1,'b_source':2};r={'id':'G1','status':'same_event','matches':[m,dict(m,b_source=3),dict(m)],'reason':'x','novelty':'new_information','novelty_reason':'y'}
        self.assertEqual(len(validate_match_row(r,u,d)['matches']),2)
        for bad in (dict(r,matches=[dict(m,a_source=2)]),dict(r,matches=[]),dict(r,status='no_match')):
            self.assertRaises(ValueError,validate_match_row,bad,u,d)
    def test_partial_reject_duplicate_and_missing(self):
        d={'focus':[{'id':'G1'},{'id':'G2'},{'id':'G3'}]}
        v={'reviews':[{'id':'G1'},{'id':'G2'},{'id':'G2'},{'id':'G4'}]}
        good,issues=partial(v,d,lambda r,u,d:r)
        self.assertEqual(good,{'reviews':[{'id':'G1'}]});self.assertEqual(len(issues),3)
    def test_recovery_only_unresolved(self):
        g=Gap.__new__(Gap);g.s={'tasks':{},'diagnostics':[]};g.out={};g.save=lambda:None;g.write=lambda:None
        focus=[{'id':'G1'},{'id':'G2'}];calls=[]
        def first(name,d):
            calls.append([u['id'] for u in d['focus']])
            return {'reviews':[{'id':'G1'}]} if len(d['focus'])==2 else {'reviews':[]}
        g.fake=first
        self.assertRaises(ValueError,g.batch,'fixture','prompt',focus,lambda r,u,d:r)
        self.assertEqual(calls,[['G1','G2'],['G2']]);self.assertEqual(len(g.s['tasks']),1)
        def resume(name,d):
            self.assertEqual([u['id'] for u in d['focus']],['G2']);return {'reviews':[{'id':'G2'}]}
        g.fake=resume
        self.assertEqual(g.batch('fixture','prompt',focus,lambda r,u,d:r),[{'id':'G1'},{'id':'G2'}])
    def test_flags_not_final_verdict(self):
        g={'kind':'mixed_or_uncertain'}
        r={'status':'no_match','matches':[],'novelty':'not_applicable'}
        self.assertEqual(flags(g,r,{}),['mixed_or_uncertain_identity','candidate_unmatched'])
    def test_stable_sample(self):
        self.assertEqual(stable([1,2,3],'x'),stable([3,2,1],'x'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--audit');p.add_argument('--self-test',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE;base.LIMIT=LIMIT
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    elif a.prepare_only:
        r=json.loads(Path(a.input).read_text());audit=json.loads(Path(a.audit).read_text())
        sources,catalog,provenance,controls,negative,ledger=prepare(r,audit)
        print(json.dumps({'candidate_sources':90,'sampled_sources':len(sources),'catalog_events':len(catalog),'controls':controls,'un_nominated_controls':negative},ensure_ascii=False))
    else:Gap(a.input,a.audit).run()
