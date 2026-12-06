"""V57.3 diagnostic only. Preserve every proposal; merge only mutually confirmed pairs."""
import argparse, hashlib, json, math, os, re, unittest
from collections import Counter
from itertools import combinations
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
import edit_news_v2 as engine

VERSION='57.3'
BATCH=12
TOP=5
MAX_PAIRS=420
STATE='source-private-consolidation.json'
REPORT=Path('event-consolidation-report.json')
MERGE={'same_event','same_event_update','same_event_correction'}
REL=MERGE|{'different_angle','related_event','different_event','uncertain'}
PROMPT='''你是新聞事件整合編輯。逐一評估每個 pair，依原始來源標題、發布時間及候選摘要判斷，不以AI改寫標題或共用來源ID當作充分證據。Same event = 同一具體主體、行動、對象、事件時間；同一事件的日期、數字、結果更新或官方更正仍可合併。不同地點/時期/行動的獨立事件不能因同一人、國家、領域或同篇綜合報道而合併。跨語言同樣按語意理解。不同角度有獨立價值時保留，相關背景不等於同一事件。如證據不足選 uncertain。若候選本身混合獨立事件，標記 mixed_a 或 mixed_b，不合併，留待重新拆分。只用提供的資料，不猜測。每個pair恰好一項，JSON {"relationships":[{"pair_id":"1:2","relationship":"same_event / same_event_update / same_event_correction / different_angle / related_event / different_event / uncertain","reason":"具體依據","mixed_a":false,"mixed_b":false}]}。'''

def sha(b): return hashlib.sha256(b).hexdigest()
def pair_id(a,b): return f'{min(a,b)}:{max(a,b)}'
def read_report(path):
    raw=Path(path).read_bytes(); d=json.loads(raw)
    if d.get('version')!='57.2' or not d.get('complete'): raise ValueError('Complete V57.2 report required')
    sources={r['id']:r for r in d['candidates']}
    props=[]
    for section,part in d['sections'].items():
        for p in part['proposals']:
            ids=p['source_ids']
            if not ids or any(i not in sources for i in ids): raise ValueError('Invalid source')
            props.append(dict(p,id=len(props)+1,section=section,original_sources=[{k:sources[i].get(k) for k in ('id','title','source','date')} for i in ids]))
    return raw,d,props

def terms(s):
    s=s.lower(); out=set(re.findall(r'[a-z0-9]+',s))
    for c in re.findall(r'[\u3400-\u9fff]+',s): out.update(c[i:i+2] for i in range(len(c)-1))
    return out

def discover(props):
    sets={p['id']:terms(p['title']+' '+ ' '.join(s['title'] for s in p['original_sources'])) for p in props}
    freq=Counter(t for ts in sets.values() for t in ts); n=len(props)
    weights={t:math.log(1+n/f) for t,f in freq.items()}
    scores=[]; neighbors={p['id']:[] for p in props}
    for a,b in combinations(props,2):
        x,y=sets[a['id']],sets[b['id']]; inter=x&y
        score=sum(weights[t] for t in inter)/max(1,sum(weights[t] for t in x|y))
        shared=bool(set(a['source_ids'])&set(b['source_ids']))
        if shared or (len(inter)>=2 and score>=.07):
            edge=(round(score,6),a['id'],b['id'],shared); scores.append(edge)
            neighbors[a['id']].append(edge);neighbors[b['id']].append(edge)
    chosen={pair_id(a,b) for _,a,b,s in scores if s}
    for edges in neighbors.values():
        chosen.update(pair_id(a,b) for _,a,b,_ in sorted(edges,reverse=True)[:TOP])
    ranked=sorted((e for e in scores if pair_id(e[1],e[2]) in chosen),key=lambda e:(e[3],e[0],-e[1],-e[2]),reverse=True)
    plan=[pair_id(a,b) for _,a,b,_ in ranked[:MAX_PAIRS]]
    return plan,{'all_possible_pairs':n*(n-1)//2,'lexical_candidates':len(scores),'shortlisted_pairs':len(ranked),'planned_pairs':len(plan),'unplanned_shortlist':max(0,len(ranked)-len(plan)),'shared_source_pairs':sum(e[3] for e in scores)}

def validate(value,data):
    expected={p['pair_id'] for p in data}; rows=value.get('relationships') if isinstance(value,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(expected): raise ValueError('missing pair decisions')
    result={}
    for r in rows:
        if not isinstance(r,dict) or r.get('pair_id') not in expected or r['pair_id'] in result or r.get('relationship') not in REL or not isinstance(r.get('reason'),str) or not r['reason'].strip() or any(type(r.get(k)) is not bool for k in ('mixed_a','mixed_b')): raise ValueError('invalid pair decision')
        result[r['pair_id']]={k:r[k] for k in ('pair_id','relationship','mixed_a','mixed_b')}|{'reason':r['reason'][:500]}
    return {'relationships':[result[k] for k in sorted(result)]}

def consolidate(props,decisions):
    groups={p['id']:{p['id']} for p in props}; owner={i:i for i in groups}; mixed=set(); blocked=[]
    for key,r in decisions.items():
        a,b=map(int,key.split(':'))
        if r['mixed_a']:mixed.add(a)
        if r['mixed_b']:mixed.add(b)
    for key,r in sorted(decisions.items(),key=lambda kv:tuple(map(int,kv[0].split(':')))):
        if r['relationship'] not in MERGE:continue
        a,b=map(int,key.split(':')); ga,gb=owner[a],owner[b]
        if ga==gb:continue
        x,y=groups[ga],groups[gb]
        # No transitive-only merging: every cross pair must be explicitly affirmed.
        if (x|y)&mixed or not all(decisions.get(pair_id(i,j),{}).get('relationship') in MERGE for i in x for j in y):
            blocked.append(key);continue
        groups[ga]=x|y;del groups[gb]
        for i in y:owner[i]=ga
    by={p['id']:p for p in props};out=[]
    for members in sorted(groups.values(),key=min):
        items=[by[i] for i in sorted(members)]
        lead=next((p for p in items if p['tier']=='recommended'),items[0])
        out.append({'event_id':min(members),'proposal_ids':sorted(members),'representative_title':lead['title'],'source_ids':sorted({i for p in items for i in p['source_ids']}),'sections':sorted({p['section'] for p in items}),'tier':'recommended' if any(p['tier']=='recommended' for p in items) else 'reserve','mixed_proposal_review_required':bool(members&mixed)})
    assert sorted(i for g in out for i in g['proposal_ids'])==sorted(by)
    return out,blocked

def run(path):
    raw,d,props=read_report(path); plan,stats=discover(props); by={p['id']:p for p in props}
    engine.load_budget(); statepath=engine.CACHE/STATE
    identity={'version':VERSION,'report_sha256':sha(raw),'plan':plan}
    state=json.loads(statepath.read_text()) if statepath.exists() else {**identity,'decisions':{},'diagnostics':[]}
    if any(state.get(k)!=v for k,v in identity.items()):raise RuntimeError('Resume report or plan mismatch')
    engine.atomic_json(statepath,state)
    original=engine.request_model
    def logged(model,payload,key,stage):
        before=engine.ATTEMPTS[model]; record={'model':model,'stage':stage}
        try:
            result=original(model,payload,key,stage);record['outcome']='response';record['finish_reason']=result.get('candidates',[{}])[0].get('finishReason') if result.get('candidates') else None;return result
        except HTTPError as e:record['outcome']='http';record['status']=e.code;raise
        except Exception as e:record['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(record);engine.atomic_json(statepath,state)
    def write():
        groups,blocked=consolidate(props,state['decisions']); counts=Counter(r['relationship'] for r in state['decisions'].values())
        engine.atomic_json(REPORT,{'version':VERSION,'complete':len(state['decisions'])==len(plan),'raw_sha256':d['raw_sha256'],'input_report_sha256':sha(raw),'proposal_count':len(props),'discovery':stats,'reviewed_pairs':len(state['decisions']),'relationship_counts':dict(counts),'decisions':state['decisions'],'consolidated_events':groups,'blocked_merge_pairs':blocked,'proposals':props,'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Only shortlisted pairs reviewed; no global deduplication guarantee.','Mixed proposals flagged, not automatically split.','No final editorial selection or publishing.','Source headlines and proposal summaries only.']})
    def ask(keys):
        keys=[k for k in keys if k not in state['decisions']]
        if not keys:return
        data=[{'pair_id':k,'a':by[int(k.split(':')[0])],'b':by[int(k.split(':')[1])]} for k in keys]
        try: value=validate(engine.ask_once(PROMPT,data,5000,validator=validate,task_stage='event_consolidation'),data)
        except engine.ResponseFormatError:
            state['diagnostics'].append({'outcome':'format_validation_failed','pairs':keys});engine.atomic_json(statepath,state)
            if len(keys)==1:raise
            mid=len(keys)//2;ask(keys[:mid]);ask(keys[mid:]);return
        state['decisions'].update({r['pair_id']:r for r in value['relationships']});engine.atomic_json(statepath,state);write()
    try:
        with patch.object(engine,'request_model',logged):
            pending=[k for k in plan if k not in state['decisions']]
            for i in range(0,len(pending),BATCH):ask(pending[i:i+BATCH]);print('Reviewed',len(state['decisions']),'/',len(plan),flush=True)
    finally:write()

def checkpoint(mode,path):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    secret=os.environ['GEMINI_API_KEY']; cipher=AESGCM(hashlib.sha256(b'daily-brief/v57.3\0'+secret.encode()).digest());aad=b'event-consolidation-v57.3';p=Path(path)
    if mode=='seal':
        files={f.name:json.loads(f.read_text()) for f in engine.CACHE.glob('*.json')};nonce=os.urandom(12);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(nonce+cipher.encrypt(nonce,json.dumps(files).encode(),aad))
    else:
        b=p.read_bytes();files=json.loads(cipher.decrypt(b[:12],b[12:],aad))
        if any(engine.CACHE.glob('*.json')):raise RuntimeError('Nonempty checkpoint workspace')
        if any(Path(k).name!=k or not k.endswith('.json') for k in files):raise ValueError('Bad filename')
        for k,v in files.items():engine.atomic_json(engine.CACHE/k,v)

class Tests(unittest.TestCase):
    def test_complete_link(self):
        props=[{'id':i,'title':str(i),'source_ids':[i],'section':'x','tier':'recommended'} for i in range(1,4)]
        def r(k,rel='same_event',mixed=False):return {'pair_id':k,'relationship':rel,'reason':'fixture','mixed_a':mixed,'mixed_b':False}
        decisions={'1:2':r('1:2'),'2:3':r('2:3')}
        g,b=consolidate(props,decisions);self.assertEqual(len(g),2);self.assertTrue(b)
        decisions['1:3']=r('1:3');self.assertEqual(len(consolidate(props,decisions)[0]),1)
        decisions['1:3']=r('1:3','different_event');self.assertEqual(len(consolidate(props,decisions)[0]),2)
        decisions['1:2']=r('1:2',mixed=True);self.assertTrue(any(x['mixed_proposal_review_required'] for x in consolidate(props,decisions)[0]))
    def test_validation(self):
        data=[{'pair_id':'1:2'}];r={'pair_id':'1:2','relationship':'same_event_update','reason':'fixture','mixed_a':False,'mixed_b':False}
        self.assertEqual(validate({'relationships':[r]},data)['relationships'],[r])
        for v in [[],[dict(r,pair_id='2:3')],[dict(r,mixed_a='false')]]:
            with self.assertRaises(ValueError):validate({'relationships':v},data)
    def test_discovery(self):
        p=[{'id':1,'title':'ferry update','source_ids':[1],'original_sources':[{'title':'ferry timetable'}]},{'id':2,'title':'渡輪','source_ids':[1],'original_sources':[{'title':'渡輪'}]},{'id':3,'title':'unrelated','source_ids':[3],'original_sources':[{'title':'unrelated'}]}]
        self.assertIn('1:2',discover(p)[0]);self.assertEqual(discover(p)[0],discover(p)[0])
    def test_checkpoint(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'secret':'fixture'});p=Path(t)/'checkpoint.bin';checkpoint('seal',p);self.assertNotIn(b'fixture',p.read_bytes());(engine.CACHE/STATE).unlink();checkpoint('restore',p);self.assertEqual(json.loads((engine.CACHE/STATE).read_text()),{'secret':'fixture'})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.coverage-input/section-coverage-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:checkpoint('seal',a.seal)
    elif a.restore:checkpoint('restore',a.restore)
    else:run(a.input)
