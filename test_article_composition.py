"""V57.4.2 diagnostic: article composition without deleting events or selecting publication."""
import argparse, hashlib, json, os, tempfile, unittest, math
from pathlib import Path
from itertools import combinations
from collections import Counter
from unittest.mock import patch
from urllib.error import HTTPError
import test_event_consolidation as base
engine=base.engine
VERSION='57.4.2'; STATE='source-private-composition.json'; REPORT=Path('article-composition-report.json')
BATCH=8; MAX_PAIRS=240; REQUEST_LIMIT=65
SAME={'same_event','same_event_update','same_event_correction'}
REL=SAME|{'supplement','related_separate','independent_analysis','different_event','uncertain'}
PROMPT='''你是 The Daily Brief 文章組合編輯。資料是待查證新聞候選，原始標題為事實依據，AI摘要及評級只供參考。逐對判斷。先區分獨立事件，再評估互補。same_event/same_event_update/same_event_correction 只限同一具體事件及其更新更正。supplement 表示兩件獨立事件，次要事件能提供主事件獨特、有用且連貫的資訊，且獨立報道的增量價值較低；必須指定 primary_id、supplement_id 及具體 focus（主軸）與 reason（補充價值），不可虛構因果或事實。若兩件都有獨立閱讀價值，related_separate；有原始來源支持的獨立分析，independent_analysis；僅同題材不構成互補。證據不足 uncertain。不得按分類、來源數量、摘要有無或固定數量判斷重要性。原評級可能受重複候選影響，不是硬性規則。不要以同一來源直接證明同一事件。不能因 B 較不重要就自動附加到 A。每個 pair_id 恰好一項。JSON {"decisions":[{"pair_id":"P0001","relationship":"same_event","primary_id":"","supplement_id":"","focus":"","reason":"具體理由"}]}。非 supplement 時 primary_id/supplement_id/focus 必須為空字串。'''
GROUP_PROMPT='''你是文章組合複核編輯。逐組評估 proposed article：主事件是否明確，每個補充事件是否真正增加閱讀價值、仍保留自身事實身份、整篇文章是否連貫，是否有不合理因果推論或更值得獨立報道的事件。只用原始來源標題，AI摘要與評級不是事實。不得按分類權重、固定配額或篇數目標決策。逐組返回可保留的 supplement_ids（可為空），不新增、不改主軸、不刪除事件；拒絕者會恢復獨立候選。focus 為忠於原始資料的主軸，不添加未確認細節。JSON {"reviews":[{"article_id":"A0001","keep_supplement_ids":[],"focus":"主軸","reason":"具體理由"}]}。'''

def load(path):
    raw=Path(path).read_bytes(); d=json.loads(raw)
    if d.get('version')!='57.4.1' or not d.get('complete'):raise ValueError('Completed V57.4.1 required')
    units=d['units']; by={u['unit_id']:u for u in units}
    if len(by)!=len(units) or set(by)!=set(d['assessments']):raise ValueError('Assessment coverage mismatch')
    for i,u in by.items():
        if not u['source_ids'] or set(u['source_ids'])!={s['id'] for s in u['original_sources']}:raise ValueError('Source coverage mismatch')
        if d['assessments'][i]['unit_id']!=i:raise ValueError('Assessment ID mismatch')
    return raw,d,by

def discover(by,assess):
    # Category labels and prior tiers are deliberately excluded.
    ts={i:base.terms(' '.join([assess[i]['event_title']]+[s['title'] for s in u['original_sources']])) for i,u in by.items()}
    freq=Counter(t for s in ts.values() for t in s); w={t:math.log(1+len(by)/f) for t,f in freq.items()}
    edges=[]; neighbors={i:[] for i in by}
    for a,b in combinations(sorted(by),2):
        x,y=ts[a],ts[b]; shared=bool(set(by[a]['source_ids'])&set(by[b]['source_ids'])); parent=by[a]['parent_event_id']==by[b]['parent_event_id']
        score=sum(w[t] for t in x&y)/max(1,sum(w[t] for t in x|y))
        if shared or parent or (len(x&y)>=2 and score>=.045):
            e=(shared,parent,round(score,6),a,b);edges.append(e);neighbors[a].append(e);neighbors[b].append(e)
    chosen={e for e in edges if e[0] or e[1]}
    for es in neighbors.values():chosen.update(sorted(es,reverse=True)[:5])
    ranked=sorted(chosen,reverse=True); plan=[{'pair_id':f'P{k:04d}','a':e[3],'b':e[4],'shared_source':e[0],'shared_parent':e[1],'similarity':e[2]} for k,e in enumerate(ranked[:MAX_PAIRS],1)]
    return plan,{'possible_pairs':len(by)*(len(by)-1)//2,'shortlist':len(ranked),'planned':len(plan),'unplanned':max(0,len(ranked)-len(plan))}

def view(u,a):
    return {'unit_id':u['unit_id'],'kind':u['kind'],'original_sources':u['original_sources'],'assessment':{k:a[k] for k in ('event_title','level','reason','uncertainty','dimensions')}}

def validate(v,data):
    expected={p['pair_id']:{p['a']['unit_id'],p['b']['unit_id']} for p in data}; rows=v.get('decisions') if isinstance(v,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(expected):raise ValueError('Pair count')
    seen=set();out=[]
    for r in rows:
        if not isinstance(r,dict) or r.get('pair_id') not in expected or r['pair_id'] in seen or r.get('relationship') not in REL:raise ValueError('Invalid pair')
        for k in ('primary_id','supplement_id','focus','reason'):
            if not isinstance(r.get(k),str):raise ValueError('Invalid text')
        if not r['reason'].strip():raise ValueError('Missing reason')
        if r['relationship']=='supplement':
            if {r['primary_id'],r['supplement_id']}!=expected[r['pair_id']] or not r['focus'].strip():raise ValueError('Invalid supplement direction')
        elif any(r[k] for k in ('primary_id','supplement_id','focus')):raise ValueError('Unexpected direction')
        seen.add(r['pair_id']);out.append({k:r[k] for k in ('pair_id','relationship','primary_id','supplement_id','focus','reason')})
    return {'decisions':out}

def compose(by,assess,plan,decisions):
    # Same-event grouping requires every cross-pair to be confirmed; no transitive merge.
    rel={frozenset((p['a'],p['b'])):decisions[p['pair_id']] for p in plan if p['pair_id'] in decisions}
    groups={i:{i} for i in by};owner={i:i for i in by}; blocked=[]
    for p in plan:
        r=decisions.get(p['pair_id'],{});a,b=owner[p['a']],owner[p['b']]
        if a==b or r.get('relationship') not in SAME:continue
        if not all(rel.get(frozenset((x,y)),{}).get('relationship') in SAME for x in groups[a] for y in groups[b]):blocked.append(p['pair_id']);continue
        groups[a]|=groups.pop(b)
        for i in groups[a]:owner[i]=a
    # Directional supplement candidates; no chains, cycles or competing owners.
    # Conflicting cross-group verdicts veto the attachment.
    edges={}; conflicts=[]
    for p in plan:
        r=decisions.get(p['pair_id'],{})
        if r.get('relationship')!='supplement':continue
        a,b=owner[r['primary_id']],owner[r['supplement_id']]
        if a==b:continue
        edges.setdefault((a,b),[]).append(r)
    incoming=Counter(b for a,b in edges); outgoing={a for a,b in edges}
    attachments={a:[] for a in groups}
    for (a,b),rs in sorted(edges.items()):
        cross=[rel.get(frozenset((x,y)),{}) for x in groups[a] for y in groups[b]]
        veto=any(r.get('relationship') in {'different_event','related_separate','independent_analysis','uncertain'} or (r.get('relationship')=='supplement' and owner[r['primary_id']]!=a) for r in cross)
        if veto or incoming[b]!=1 or b in outgoing or incoming[a]:conflicts.append({'primary_group':a,'supplement_group':b,'reason':'conflict, competing parent or chain'});continue
        attachments[a].append((b,rs))
    attached={b for rows in attachments.values() for b,_ in rows}
    def event(g):
        ids=sorted(groups[g]); levels=['exceptional','high','moderate','limited','minimal'];lead=min(ids,key=lambda i:(levels.index(assess[i]['level']),i))
        return {'event_id':g,'lead_unit_id':lead,'unit_ids':ids,'source_ids':sorted({s for i in ids for s in by[i]['source_ids']}),'event_title':assess[lead]['event_title']}
    blue=[]
    for g in sorted(groups):
        if g in attached:continue
        blue.append({'article_id':'A'+g,'primary':event(g),'supplements':[dict(event(b),relationship_reasons=[r['reason'] for r in rs]) for b,rs in attachments[g]],'focus':event(g)['event_title']})
    return blue,blocked,conflicts

def validate_group(v,data):
    expected={a['article_id']:{s['event_id'] for s in a['supplements']} for a in data}; rows=v.get('reviews') if isinstance(v,dict) else None
    if not isinstance(rows,list) or len(rows)!=len(expected):raise ValueError('Group count')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or r.get('article_id') not in expected or r['article_id'] in seen:raise ValueError('Invalid article')
        ids=r.get('keep_supplement_ids')
        if not isinstance(ids,list) or any(not isinstance(i,str) for i in ids) or len(ids)!=len(set(ids)) or not set(ids)<=expected[r['article_id']]:raise ValueError('Invalid group selection')
        if any(not isinstance(r.get(k),str) or not r[k].strip() for k in ('focus','reason')):raise ValueError('Missing group reason')
        seen.add(r['article_id'])
    return {'reviews':[{k:r[k] for k in ('article_id','keep_supplement_ids','focus','reason')} for r in rows]}

def final_blueprints(blue,reviews,by):
    out=[]
    for a in blue:
        r=reviews.get(a['article_id']);keep=set(r['keep_supplement_ids']) if r else set()
        out.append(dict(a,supplements=[s for s in a['supplements'] if s['event_id'] in keep],focus=r['focus'] if r else a['focus'],composition_review=r))
        for s in a['supplements']:
            if s['event_id'] not in keep:
                e={k:v for k,v in s.items() if k!='relationship_reasons'};out.append({'article_id':'A'+e['event_id'],'primary':e,'supplements':[],'focus':e['event_title'],'composition_review':None})
    ids=[i for a in out for e in [a['primary']]+a['supplements'] for i in e['unit_ids']]
    if sorted(ids)!=sorted(by):raise ValueError('Lost or duplicate assessment unit')
    return sorted(out,key=lambda a:a['article_id'])

DISCOVERY_PROMPT='''你是新聞編輯，從全部 catalog 中找出與 focus_ids 各事件可能互補或重複的候選事件。比較跨語言及不同用字。只要有具體事件關聯或可能有實質互補價值即可提名，不作合併決定。不要按類別、重要性或固定配額選擇。不要僅因同一國家、企業或題材提名。每個配對至少一端屬 focus_ids，不自我配對。JSON {"pairs":[{"a":"unit_id","b":"unit_id"}]}。可空列表。'''

def validate_discovery(v,data):
    rows=v.get('pairs') if isinstance(v,dict) else None
    if not isinstance(rows,list):raise ValueError('Invalid discovery')
    ids={r['unit_id'] for r in data['catalog']};focus=set(data['focus_ids']);out=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('a'),str) or not isinstance(r.get('b'),str):raise ValueError('Invalid pair')
        a,b=r['a'],r['b']
        if a==b or not {a,b}<=ids or not {a,b}&focus:raise ValueError('Invalid discovery IDs')
        out.add(tuple(sorted((a,b))))
    return {'pairs':[{'a':a,'b':b} for a,b in sorted(out)]}

def extend_plan(plan, discoveries, stats):
    keys={(p['a'],p['b']):p for p in plan};semantic={tuple(sorted((r['a'],r['b']))) for rows in discoveries.values() for r in rows}
    # Shared source/parent first, then semantic nominations, then lexical-only.
    allkeys=set(keys)|semantic
    ranked=sorted(allkeys,key=lambda k:(not (keys.get(k,{}).get('shared_source') or keys.get(k,{}).get('shared_parent')),k not in semantic,-keys.get(k,{}).get('similarity',0),k))
    out=[]
    for n,k in enumerate(ranked[:MAX_PAIRS],1):
        p=dict(keys.get(k,{'a':k[0],'b':k[1],'shared_source':False,'shared_parent':False,'similarity':0}));p.update(pair_id=f'P{n:04d}',semantic_nomination=k in semantic);out.append(p)
    return out,dict(stats,semantic_pairs=len(semantic),semantic_only=len(semantic-set(keys)),planned=len(out),unplanned=max(0,len(ranked)-len(out)))

def run(path):
    raw,d,by=load(path);assess=d['assessments'];plan,stats=discover(by,assess);engine.load_budget();sp=engine.CACHE/STATE
    identity={'version':VERSION,'input_sha256':hashlib.sha256(raw).hexdigest(),}
    state=json.loads(sp.read_text()) if sp.exists() else {**identity,'decisions':{},'reviews':{},'diagnostics':[],'discoveries':{}}
    if any(state.get(k)!=v for k,v in identity.items()):raise ValueError('Checkpoint mismatch')
    engine.atomic_json(sp,state);original=engine.request_model;stop='interrupted';discovery_complete=False
    def logged(model,payload,key,stage):
        if sum(engine.ATTEMPTS.values())>=REQUEST_LIMIT:raise engine.CycleTimeLimit('Diagnostic request limit')
        before=engine.ATTEMPTS[model];r={'model':model,'stage':stage}
        try:
            v=original(model,payload,key,stage);r.update(outcome='response',finish_reason=(v.get('candidates') or [{}])[0].get('finishReason'));return v
        except HTTPError as e:r.update(outcome='http',status=e.code);raise
        except Exception as e:r['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(r);engine.atomic_json(sp,state)
    def write():
        blue,blocked,conflicts=compose(by,assess,plan,state['decisions'] if discovery_complete else {});pending=[a['article_id'] for a in blue if a['supplements'] and a['article_id'] not in state['reviews']];final=final_blueprints(blue,state['reviews'],by)
        engine.atomic_json(REPORT,{'version':VERSION,'complete':discovery_complete and len(state['decisions'])==len(plan) and not pending,'stop_reason':stop,'input_report_sha256':identity['input_sha256'],'raw_sha256':d['raw_sha256'],'discovery':stats,'semantic_discoveries':state['discoveries'],'discovery_complete':discovery_complete,'unit_count':len(by),'units':d['units'],'assessments':assess,'pair_plan':plan,'decisions':state['decisions'],'relationship_counts':dict(Counter(r['relationship'] for r in state['decisions'].values())),'blocked_same_event_pairs':blocked,'attachment_conflicts':conflicts,'group_reviews':state['reviews'],'pending_group_reviews':pending,'article_blueprints':final,'article_count':len(final),'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Shortlisted pairs only; residual duplicates possible.','Headline-based provisional editorial plans, not verified facts.','Unreviewed supplements remain independent.','No publication decision or ranking.']})
    def ask(data,prompt,validator,field,key,stage):
        try:v=validator(engine.ask_once(prompt,data,5000,validator=validator,task_stage=stage),data)
        except engine.ResponseFormatError:
            state['diagnostics'].append({'outcome':'format_validation_failed','stage':stage,'ids':[x[key] for x in data]});engine.atomic_json(sp,state)
            if len(data)==1:raise
            m=len(data)//2;ask(data[:m],prompt,validator,field,key,stage);ask(data[m:],prompt,validator,field,key,stage);return
        state[field].update({r[key]:r for r in v[field]});engine.atomic_json(sp,state);write()
    def ev(e):return {'event_id':e['event_id'],'units':[view(by[i],assess[i]) for i in e['unit_ids']]}
    try:
        with patch.object(engine,'request_model',logged):
            catalog=[{'unit_id':i,'title':assess[i]['event_title'],'source_titles':[s['title'] for s in by[i]['original_sources']]} for i in sorted(by)]
            ids=sorted(by)
            for offset in range(0,len(ids),40):
                key=str(offset)
                if key in state['discoveries']:continue
                data={'catalog':catalog,'focus_ids':ids[offset:offset+40]}
                def discover_focus(focus):
                    payload={'catalog':catalog,'focus_ids':focus}
                    try:return validate_discovery(engine.ask_once(DISCOVERY_PROMPT,payload,5000,validator=validate_discovery,task_stage='composition_discovery'),payload)['pairs']
                    except engine.ResponseFormatError:
                        state['diagnostics'].append({'outcome':'format_validation_failed','stage':'composition_discovery','ids':focus});engine.atomic_json(sp,state)
                        if len(focus)==1:raise
                        m=len(focus)//2;return discover_focus(focus[:m])+discover_focus(focus[m:])
                state['discoveries'][key]=discover_focus(data['focus_ids']);engine.atomic_json(sp,state)
            plan,stats=extend_plan(plan,state['discoveries'],stats);discovery_complete=True
            if 'final_plan' in state and state['final_plan']!=plan:raise ValueError('Resume plan mismatch')
            state['final_plan']=plan;engine.atomic_json(sp,state)
            todo=[{'pair_id':p['pair_id'],'a':view(by[p['a']],assess[p['a']]),'b':view(by[p['b']],assess[p['b']])} for p in plan if p['pair_id'] not in state['decisions']]
            for i in range(0,len(todo),BATCH):
                ask(todo[i:i+BATCH],PROMPT,validate,'decisions','pair_id','article_composition');print('Pairs',len(state['decisions']),'/',len(plan),flush=True)
            blue,_,_=compose(by,assess,plan,state['decisions'])
            todo=[{'article_id':a['article_id'],'primary':ev(a['primary']),'supplements':[dict(ev(s),relationship_reasons=s['relationship_reasons']) for s in a['supplements']]} for a in blue if a['supplements'] and a['article_id'] not in state['reviews']]
            for i in range(0,len(todo),4):ask(todo[i:i+4],GROUP_PROMPT,validate_group,'reviews','article_id','composition_group_review')
        stop='complete'
    except engine.CycleTimeLimit:stop='resource_budget';raise
    finally:write()

class Tests(unittest.TestCase):
    def fixture(self):
        by={i:{'unit_id':i,'source_ids':[n],'parent_event_id':n,'kind':'event','original_sources':[{'id':n,'title':'fixture '+i}]} for n,i in enumerate('ABC',1)}
        a={i:{'level':'high','event_title':i} for i in by};p=[{'pair_id':str(n),'a':x,'b':y} for n,(x,y) in enumerate(combinations(by,2),1)];return by,a,p
    def decision(self,k,rel='same_event',a='',b=''):
        return {'pair_id':k,'relationship':rel,'primary_id':a,'supplement_id':b,'focus':'A' if a else '', 'reason':'fixture'}
    def test_no_transitive_merge(self):
        b,a,p=self.fixture();d={'1':self.decision('1'),'3':self.decision('3')};self.assertEqual(len(compose(b,a,p,d)[0]),2);d['2']=self.decision('2');self.assertEqual(len(compose(b,a,p,d)[0]),1)
    def test_supplement_review(self):
        b,a,p=self.fixture();d={'1':self.decision('1','supplement','A','B')};blue,_,_=compose(b,a,p,d);self.assertEqual(len(blue),2);self.assertEqual(len(final_blueprints(blue,{},b)),3);r={'AA':{'keep_supplement_ids':['B'],'focus':'A','reason':'fixture'}};self.assertEqual(len(final_blueprints(blue,r,b)),2)
    def test_chain_and_competing_parents(self):
        b,a,p=self.fixture();d={'1':self.decision('1','supplement','A','B'),'3':self.decision('3','supplement','B','C')};self.assertEqual(len(compose(b,a,p,d)[0]),3);d['3']=self.decision('3','supplement','C','B');self.assertEqual(len(compose(b,a,p,d)[0]),3)
    def test_invalid_direction(self):
        b,a,p=self.fixture();data=[{'pair_id':'1','a':b['A'],'b':b['B']}];r=self.decision('1','supplement','A','C')
        with self.assertRaises(ValueError):validate({'decisions':[r]},data)
        r['supplement_id']='B';self.assertEqual(validate({'decisions':[r]},data)['decisions'],[r])
    def test_group_validation(self):
        data=[{'article_id':'AA','supplements':[{'event_id':'B'}]}];r={'article_id':'AA','keep_supplement_ids':['C'],'focus':'A','reason':'fixture'}
        with self.assertRaises(ValueError):validate_group({'reviews':[r]},data)
        r['keep_supplement_ids']=['B'];self.assertEqual(validate_group({'reviews':[r]},data)['reviews'],[r])
    def test_semantic_discovery(self):
        data={'catalog':[{'unit_id':i} for i in 'ABC'],'focus_ids':['A']}
        v=validate_discovery({'pairs':[{'a':'B','b':'A'}]},data);self.assertEqual(v['pairs'],[{'a':'A','b':'B'}])
        with self.assertRaises(ValueError):validate_discovery({'pairs':[{'a':'B','b':'C'}]},data)
        plan,stats=extend_plan([],{'0':v['pairs']},{});self.assertEqual(stats['semantic_only'],1);self.assertEqual(plan[0]['a'],'A')
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'decisions':{'1':{}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('1',json.loads((engine.CACHE/STATE).read_text())['decisions'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.newsworthiness-input/newsworthiness-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
