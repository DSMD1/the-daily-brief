"""V57.3.1 diagnostic: reuse prior decisions; review mixed proposals and missing links."""
import argparse,json,os,unittest,tempfile
from pathlib import Path
from itertools import combinations
from collections import Counter
from unittest.mock import patch
from urllib.error import HTTPError
import test_event_consolidation as base
engine=base.engine
VERSION='57.3.1'; STATE='source-private-adaptive-consolidation.json'
REPORT=Path('adaptive-consolidation-report.json'); LIMIT=120; REQUEST_LIMIT=30
MIXED_PROMPT='''你是新聞編輯。審查每個 proposal 內的原始來源標題及事件摘要，判斷來源是否支持同一具體事件，而非只因人物、地區或題材相同。single_event 包括同一事件更新及不同角度；multi_event 是混合兩個以上獨立事件；meaningful_analysis 是有明確獨立分析焦點且來源標題支持的跨事件分析；redundant_overview 是只重述獨立事件的綜合；uncertain 是證據不足。不要將推測當事實；沒有原文時保守。每個 proposal_id 恰好一次。JSON {"reviews":[{"proposal_id":1,"kind":"single_event / multi_event / meaningful_analysis / redundant_overview / uncertain","reason":"具體理由","source_groups":[[1],[2]]}]}。source_groups 必須完整且不重複地覆蓋該 proposal 的 source_ids；只在能識別不同事件時分組，不確定則單組。'''
KINDS={'single_event','multi_event','meaningful_analysis','redundant_overview','uncertain'}

def validate_mixed(value,data):
    expected={p['id']:set(p['source_ids']) for p in data}; rows=value.get('reviews') if isinstance(value,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(expected):raise ValueError('missing proposal reviews')
    seen=set();out=[]
    for r in rows:
        if not isinstance(r,dict):raise ValueError('bad review')
        i=r.get('proposal_id');g=r.get('source_groups');reason=r.get('reason')
        if type(i) is not int or i not in expected or i in seen or r.get('kind') not in KINDS or not isinstance(reason,str) or not reason.strip() or not isinstance(g,list) or not g or any(not isinstance(x,list) or not x or any(type(y) is not int for y in x) for x in g):raise ValueError('invalid proposal review')
        flat=[y for x in g for y in x]
        if set(flat)!=expected[i] or len(flat)!=len(set(flat)):raise ValueError('source partition mismatch')
        if r['kind'] in {'multi_event','redundant_overview'} and len(g)<2:raise ValueError('mixed requires separate groups')
        if r['kind']=='single_event' and len(g)!=1:raise ValueError('single event requires one group')
        seen.add(i);out.append({'proposal_id':i,'kind':r['kind'],'reason':reason[:500],'source_groups':g})
    return {'reviews':out}

def groups_for(props,decisions,reviews):
    # Preserve original decisions unmodified; quarantine independently flagged proposals.
    mixed={int(i) for i,r in reviews.items() if r['kind']!='single_event'}
    copy={k:dict(r) for k,r in decisions.items()}
    for k,r in copy.items():
        a,b=map(int,k.split(':'));r['mixed_a']|=a in mixed;r['mixed_b']|=b in mixed
    groups,blocked=base.consolidate(props,copy)
    for g in groups:
        if mixed.intersection(g['proposal_ids']):g['mixed_proposal_review_required']=True
        g['proposal_reviews']=[reviews[str(i)] for i in g['proposal_ids'] if str(i) in reviews]
    return groups,blocked

def missing_links(groups,decisions,blocked):
    owners={i:g for g in groups for i in g['proposal_ids']}; candidates={}
    for key in blocked:
        a,b=map(int,key.split(':'));x,y=owners[a],owners[b]
        if x is y or x['mixed_proposal_review_required'] or y['mixed_proposal_review_required']:continue
        cross=[base.pair_id(i,j) for i in x['proposal_ids'] for j in y['proposal_ids']]
        if any(k in decisions and decisions[k]['relationship'] not in base.MERGE for k in cross):continue
        missing=[k for k in cross if k not in decisions]
        if missing:
            for k in missing:candidates[k]=max(candidates.get(k,0),len(cross)-len(missing))
    # Shared sources are signals to review, never proof of identity.
    for x,y in combinations(groups,2):
        if x['mixed_proposal_review_required'] or y['mixed_proposal_review_required'] or not set(x['source_ids'])&set(y['source_ids']):continue
        cross=[base.pair_id(i,j) for i in x['proposal_ids'] for j in y['proposal_ids']]
        if any(k in decisions and decisions[k]['relationship'] not in base.MERGE for k in cross):continue
        for k in cross:
            if k not in decisions:candidates.setdefault(k,0)
    return sorted(candidates,key=lambda k:(-candidates[k],tuple(map(int,k.split(':')))))

def run(path):
    raw=Path(path).read_bytes();d=json.loads(raw)
    if d.get('version')!='57.3' or not d.get('complete'):raise ValueError('Completed V57.3 report required')
    props=d['proposals']; by={p['id']:p for p in props}; old=d['decisions']; engine.load_budget()
    statepath=engine.CACHE/STATE; identity={'version':VERSION,'input_sha256':base.sha(raw)}
    state=json.loads(statepath.read_text()) if statepath.exists() else {**identity,'new_decisions':{},'reviews':{},'diagnostics':[]}
    if any(state.get(k)!=v for k,v in identity.items()):raise ValueError('Checkpoint input mismatch')
    engine.atomic_json(statepath,state)
    target=[p for p in props if len(p['source_ids'])>1 or any((r['mixed_a'] and int(k.split(':')[0])==p['id']) or (r['mixed_b'] and int(k.split(':')[1])==p['id']) for k,r in old.items())]
    original=engine.request_model; reason='interrupted'
    def logged(model,payload,key,stage):
        if sum(engine.ATTEMPTS.values())>=REQUEST_LIMIT:raise engine.CycleTimeLimit('Diagnostic series request limit')
        before=engine.ATTEMPTS[model];record={'model':model,'stage':stage}
        try:
            v=original(model,payload,key,stage);record.update(outcome='response',finish_reason=(v.get('candidates') or [{}])[0].get('finishReason'));return v
        except HTTPError as e:record.update(outcome='http',status=e.code);raise
        except Exception as e:record['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(record);engine.atomic_json(statepath,state)
    def write():
        decisions=old|state['new_decisions'];groups,blocked=groups_for(props,decisions,state['reviews']);pending=missing_links(groups,decisions,blocked)
        overlap=[{'event_ids':[a['event_id'],b['event_id']],'shared_source_ids':sorted(set(a['source_ids'])&set(b['source_ids']))} for a,b in combinations(groups,2) if set(a['source_ids'])&set(b['source_ids'])]
        engine.atomic_json(REPORT,{'version':VERSION,'complete':reason=='complete','stop_reason':reason,'input_report_sha256':identity['input_sha256'],'raw_sha256':d['raw_sha256'],'proposal_count':len(props),'reused_decisions':len(old),'new_decision_count':len(state['new_decisions']),'decisions':decisions,'mixed_review_target':len(target),'mixed_reviews':state['reviews'],'mixed_counts':dict(Counter(r['kind'] for r in state['reviews'].values())),'consolidated_events':groups,'blocked_merge_pairs':blocked,'pending_relationships':pending,'source_overlaps':overlap,'proposals':props,'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Headlines and proposal summaries only.','Mixed proposals retained for later editorial disposition; no automatic splitting or publishing.','Unreviewed links are never merged.','No global deduplication guarantee.']})
    def ask(data,prompt,validator,stage):
        try:v=validator(engine.ask_once(prompt,data,5000,validator=validator,task_stage=stage),data)
        except engine.ResponseFormatError:
            state['diagnostics'].append({'outcome':'format_validation_failed','stage':stage,'items':len(data)});engine.atomic_json(statepath,state)
            if len(data)==1:raise
            m=len(data)//2;ask(data[:m],prompt,validator,stage);ask(data[m:],prompt,validator,stage);return
        if stage=='mixed_proposal':state['reviews'].update({str(r['proposal_id']):r for r in v['reviews']})
        else:state['new_decisions'].update({r['pair_id']:r for r in v['relationships']})
        engine.atomic_json(statepath,state);write()
    try:
        with patch.object(engine,'request_model',logged):
            todo=[p for p in target if str(p['id']) not in state['reviews']]
            for i in range(0,len(todo),8):ask(todo[i:i+8],MIXED_PROMPT,validate_mixed,'mixed_proposal')
            while True:
                decisions=old|state['new_decisions'];groups,blocked=groups_for(props,decisions,state['reviews']);pending=missing_links(groups,decisions,blocked)
                if not pending:reason='complete';break
                remaining=LIMIT-len(state['new_decisions'])
                if remaining<=0:reason='pair_budget';break
                keys=pending[:min(12,remaining)];data=[{'pair_id':k,'a':by[int(k.split(':')[0])],'b':by[int(k.split(':')[1])]} for k in keys]
                ask(data,base.PROMPT,base.validate,'adaptive_relationship')
    except engine.CycleTimeLimit:reason='resource_budget';raise
    finally:write()

class Tests(unittest.TestCase):
    def test_missing(self):
        p=[{'id':i,'title':str(i),'source_ids':[i],'section':'x','tier':'recommended'} for i in range(1,4)]
        def r(k,rel='same_event'):return {'pair_id':k,'relationship':rel,'mixed_a':False,'mixed_b':False,'reason':'fixture'}
        d={'1:2':r('1:2'),'2:3':r('2:3')};g,b=groups_for(p,d,{})
        self.assertEqual(missing_links(g,d,b),['1:3']);d['1:3']=r('1:3');self.assertEqual(len(groups_for(p,d,{})[0]),1)
        d['1:3']=r('1:3','different_event');g,b=groups_for(p,d,{});self.assertEqual(len(g),2);self.assertFalse(missing_links(g,d,b))
    def test_mixed(self):
        p=[{'id':i,'title':str(i),'source_ids':[1,2] if i==1 else [1],'section':'x','tier':'recommended'} for i in (1,2)]
        r={'proposal_id':1,'kind':'multi_event','reason':'two events','source_groups':[[1],[2]]};self.assertEqual(validate_mixed({'reviews':[r]},p[:1])['reviews'],[r]);d={'1:2':{'relationship':'same_event','mixed_a':False,'mixed_b':False}}
        g,b=groups_for(p,d,{'1':r});self.assertEqual(len(g),2);self.assertTrue(g[0]['mixed_proposal_review_required']);self.assertFalse(d['1:2']['mixed_a'])
        with self.assertRaises(ValueError):validate_mixed({'reviews':[dict(r,source_groups=[[1],[1]])]},p[:1])
    def test_overlap(self):
        p=[{'id':i,'title':str(i),'source_ids':[1],'section':'x','tier':'recommended'} for i in (1,2)];g,b=groups_for(p,{},{});self.assertEqual(missing_links(g,{},b),['1:2'])
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'reviews':{'1':{'kind':'single_event'}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('1',json.loads((engine.CACHE/STATE).read_text())['reviews'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.consolidation-input/event-consolidation-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
