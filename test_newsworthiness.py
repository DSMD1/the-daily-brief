"""V57.4.1 isolated qualitative assessment; no publishing or article composition."""
import argparse, hashlib, json, os, unittest, tempfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from urllib.error import HTTPError
import test_event_consolidation as base
engine=base.engine
VERSION='57.4.1'; STATE='source-private-newsworthiness.json'; REPORT=Path('newsworthiness-report.json')
BATCH=8; REQUEST_LIMIT=50
LEVELS={'exceptional','high','moderate','limited','minimal'}
DIMENSIONS={'impact','significance','relevance','novelty','knowledge','public_interest','practical'}
PROMPT='''你是 The Daily Brief 新聞價值評估編輯。逐一獨立評估候選事件，不決定發布、合併或排名。讀者希望了解世界，關注香港、國際、美國、中國、東南亞、商業、科技AI、文化體育及生活；不要因地區或主題設配額。七個價值維度 impact 實際影響、significance 重要轉折、relevance 讀者相關、novelty 新資訊、knowledge 知識價值、public_interest 公共關注、practical 實用價值。只選真正有理由的維度，不設權重，不必滿足全部。exceptional 極突出、high 明確值得關注、moderate 有合理獨立閱讀價值、limited 獨立價值有限但可能有補充價值、minimal 暫無充分價值。不要以負面程度、媒體數量、摘要缺失、原推薦等級或可取得正文程度代替新聞價值。資料不足與價值低不同；標記不確定性，不猜測。以 original_sources 為事實依據，編輯摘要不等於證據。若是拆分事件，只看該組來源，不沿用整個混合摘要。分析候選需要原始來源支持獨立分析焦點。每個 unit_id 恰好一次。JSON {"assessments":[{"unit_id":"1","event_title":"忠於來源的簡短標題","level":"exceptional/high/moderate/limited/minimal","dimensions":["impact"],"reason":"具體價值理由","uncertainty":"未確認事項，無則空字串","confidence":"high/medium/low","supplementary_potential":"可能補充的資訊價值，無則空字串"}]}。不要輸出其他欄位。'''

def units_for(d):
    if d.get('version')!='57.3.1' or not d.get('complete'):raise ValueError('Completed V57.3.1 required')
    by={p['id']:p for p in d['proposals']}; reviews=d['mixed_reviews']; units=[]
    seen=[]
    for g in d['consolidated_events']:
        members=[by[i] for i in g['proposal_ids']]; seen+=g['proposal_ids']
        ordinary=[]
        for p in members:
            r=reviews.get(str(p['id']),{}); kind=r.get('kind','unreviewed')
            if kind in {'multi_event','redundant_overview'}:
                groups=r['source_groups']; flat=[i for group in groups for i in group]
                if sorted(flat)!=sorted(p['source_ids']) or len(flat)!=len(set(flat)):raise ValueError('Invalid source partition')
                for j,group in enumerate(groups,1):
                    sources=[s for s in p['original_sources'] if s['id'] in group]
                    if {s['id'] for s in sources}!=set(group):raise ValueError('Missing source metadata')
                    units.append({'unit_id':f"{g['event_id']}:p{p['id']}:{j}",'parent_event_id':g['event_id'],'proposal_ids':[p['id']],'source_ids':sorted(group),'original_sources':sources,'sections':[p['section']],'kind':'split_event','prior_tier':p['tier']})
            else:ordinary.append(p)
        if ordinary:
            sources={s['id']:s for p in ordinary for s in p['original_sources']}; ids=sorted({i for p in ordinary for i in p['source_ids']})
            if set(ids)!=set(sources):raise ValueError('Missing source metadata')
            kinds={reviews.get(str(p['id']),{}).get('kind') for p in ordinary}
            units.append({'unit_id':str(g['event_id']),'parent_event_id':g['event_id'],'proposal_ids':[p['id'] for p in ordinary],'source_ids':ids,'original_sources':[sources[i] for i in ids],'sections':sorted({p['section'] for p in ordinary}),'kind':'analysis_candidate' if 'meaningful_analysis' in kinds else 'event','prior_tier':g['tier'],'proposal_context':[{'title':p['title'],'summary':p['event_summary']} for p in ordinary]})
    if sorted(seen)!=sorted(by) or len({u['unit_id'] for u in units})!=len(units):raise ValueError('Proposal coverage or ID failure')
    if {i for u in units for i in u['source_ids']}!={i for p in by.values() for i in p['source_ids']}:raise ValueError('Source coverage failure')
    return units

def validate(v,data):
    ids={u['unit_id'] for u in data}; rows=v.get('assessments') if isinstance(v,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(ids):raise ValueError('Assessment count mismatch')
    seen=set(); out=[]
    for r in rows:
        if not isinstance(r,dict):raise ValueError('Invalid row')
        i=r.get('unit_id'); dims=r.get('dimensions')
        if not isinstance(i,str) or i not in ids or i in seen or r.get('level') not in LEVELS or r.get('confidence') not in {'high','medium','low'} or not isinstance(dims,list) or any(not isinstance(x,str) or x not in DIMENSIONS for x in dims) or len(set(dims))!=len(dims):raise ValueError('Invalid assessment')
        for k in ('event_title','reason','uncertainty','supplementary_potential'):
            if not isinstance(r.get(k),str) or (k in {'event_title','reason'} and not r[k].strip()):raise ValueError('Invalid text')
        if r['level'] in {'exceptional','high','moderate'} and not dims:raise ValueError('Missing value dimensions')
        seen.add(i);out.append({k:r[k] for k in ('unit_id','event_title','level','dimensions','reason','uncertainty','confidence','supplementary_potential')})
    return {'assessments':out}

def run(path):
    raw=Path(path).read_bytes();d=json.loads(raw);units=units_for(d);engine.load_budget();statepath=engine.CACHE/STATE
    identity={'version':VERSION,'input_sha256':hashlib.sha256(raw).hexdigest()};state=json.loads(statepath.read_text()) if statepath.exists() else {**identity,'assessments':{},'diagnostics':[]}
    if any(state.get(k)!=v for k,v in identity.items()):raise ValueError('Checkpoint input mismatch')
    engine.atomic_json(statepath,state);original=engine.request_model;stop='interrupted'
    def logged(model,payload,key,stage):
        if sum(engine.ATTEMPTS.values())>=REQUEST_LIMIT:raise engine.CycleTimeLimit('Diagnostic request limit')
        before=engine.ATTEMPTS[model];record={'model':model,'stage':stage}
        try:
            v=original(model,payload,key,stage);record.update(outcome='response',finish_reason=(v.get('candidates') or [{}])[0].get('finishReason'));return v
        except HTTPError as e:record.update(outcome='http',status=e.code);raise
        except Exception as e:record['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(record);engine.atomic_json(statepath,state)
    def write():
        a=state['assessments'];engine.atomic_json(REPORT,{'version':VERSION,'complete':len(a)==len(units),'stop_reason':stop,'input_report_sha256':identity['input_sha256'],'raw_sha256':d['raw_sha256'],'original_event_count':len(d['consolidated_events']),'unit_count':len(units),'units':units,'assessments':a,'level_counts':dict(Counter(r['level'] for r in a.values())),'pending_unit_ids':[u['unit_id'] for u in units if u['unit_id'] not in a],'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Headline-based provisional assessments; no independent fact checking.','Split units may duplicate existing events; no automatic merge.','No final selection, composition or ranking.']})
    def ask(data):
        # Hide prior recommendation tier to reduce anchoring.
        payload=[{k:v for k,v in u.items() if k!='prior_tier'} for u in data]
        try:v=validate(engine.ask_once(PROMPT,payload,5000,validator=validate,task_stage='newsworthiness'),payload)
        except engine.ResponseFormatError:
            state['diagnostics'].append({'outcome':'format_validation_failed','unit_ids':[u['unit_id'] for u in data]});engine.atomic_json(statepath,state)
            if len(data)==1:raise
            m=len(data)//2;ask(data[:m]);ask(data[m:]);return
        state['assessments'].update({r['unit_id']:r for r in v['assessments']});engine.atomic_json(statepath,state);write()
    try:
        with patch.object(engine,'request_model',logged):
            todo=[u for u in units if u['unit_id'] not in state['assessments']]
            for i in range(0,len(todo),BATCH):ask(todo[i:i+BATCH]);print('Assessed',len(state['assessments']),'/',len(units),flush=True)
        stop='complete'
    except engine.CycleTimeLimit:stop='resource_budget';raise
    finally:write()

class Tests(unittest.TestCase):
    def test_split(self):
        p={'id':1,'source_ids':[1,2],'original_sources':[{'id':1,'title':'A'},{'id':2,'title':'B'}],'section':'x','tier':'reserve','title':'A+B','event_summary':'mixed'}
        d={'version':'57.3.1','complete':True,'proposals':[p],'mixed_reviews':{'1':{'kind':'multi_event','source_groups':[[1],[2]]}},'consolidated_events':[{'event_id':1,'proposal_ids':[1],'tier':'reserve'}]}
        u=units_for(d);self.assertEqual(len(u),2);self.assertEqual([x['source_ids'] for x in u],[[1],[2]]);self.assertNotIn('proposal_context',u[0]);d['mixed_reviews']['1']['source_groups']=[[1],[1]]
        with self.assertRaises(ValueError):units_for(d)
    def test_validate(self):
        r={'unit_id':'1','event_title':'A','level':'high','dimensions':['impact'],'reason':'public impact','uncertainty':'','confidence':'medium','supplementary_potential':''};data=[{'unit_id':'1'}]
        self.assertEqual(validate({'assessments':[r]},data)['assessments'],[r])
        for bad in [dict(r,unit_id='2'),dict(r,dimensions=[]),dict(r,level='publish'),dict(r,reason='')]:
            with self.assertRaises(ValueError):validate({'assessments':[bad]},data)
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'assessments':{'1':{'level':'high'}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('1',json.loads((engine.CACHE/STATE).read_text())['assessments'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.adaptive-input/adaptive-consolidation-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
