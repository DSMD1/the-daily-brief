"""V57.4.2.1: targeted, source-preserving group review; no publication or ranking."""
import argparse, hashlib, json, tempfile, os, unittest
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
import test_article_composition as old
base=old.base; engine=old.engine
VERSION='57.4.2.1'; STATE='source-private-composition-refinement.json'
REPORT=Path('composition-refinement-report.json'); REQUEST_LIMIT=24
SAME=old.SAME; IDENTITY=SAME|{'distinct','uncertain'}
PROMPT='''你是 The Daily Brief 的文章組合複核編輯。資料為待核實候選，原始標題/日期是依據，先前AI判斷不是事實。分兩層獨立判斷：
1. 每一組內所有 pair 重新判斷事件身份：same_event、same_event_update、same_event_correction 僅限同一具體行動/事件的資訊更新或更正。另一次聽證、企業提交監管文件、官方回應等獨立行動即使相關或由A引發，也不因此是 same_event_update。若不明確則 uncertain。distinct 代表不同事件，不代表不能互補。逐對提供兩側原始 source ID 與具體理由。對改變先前判斷說明原因。相同來源不是充分證據。將所有 unit 分成 event_groups，每個 group 以其中一個 unit ID 作 event_id。只有組內全部配對明確屬同一事件才可合併。
2. 在固定的 event_groups 上安排 articles，每個事件恰好一次，選獨立文章或 primary + supplements。每個補充事件需提供具體新增資訊以及比獨立報道更合適的理由。原 related_separate 是舊的編輯角度，不是身份衝突；仍可審查互補，但不得虛構因果/時效。若無足夠資訊支持，分開。主要事件須為文章最合適主軸，不是機械採最高評級。所有重要事件可保持獨立；沒有減少文章數量目標，不設分類權重或配額。不得把事件刪除、吸收至身份不同的事件群、或加入不存在的來源。focus 忠於 primary，補充事實另行歸屬。舊評級可能受重複影響。
只返回 JSON：{"component_id":"G001","pair_reviews":[{"pair_id":"R001","identity":"distinct","a_source_id":1,"b_source_id":2,"reason":"具體依據"}],"event_groups":[{"event_id":"unit_id","unit_ids":["unit_id"],"reason":"理由"}],"articles":[{"primary_id":"event_id","supplements":[{"event_id":"event_id","reason":"增量價值及為何不獨立"}],"focus":"主軸","reason":"主軸選擇與文章整體理由"}]}。pair_reviews 必須包含提供的每個 pair_id 恰好一次，event_groups 及 articles 必須完整覆蓋。'''

def load(path):
    raw=Path(path).read_bytes(); d=json.loads(raw)
    if d.get('version')!='57.4.2' or not d.get('complete'): raise ValueError('Complete V57.4.2 report required')
    by={u['unit_id']:u for u in d['units']}
    if len(by)!=len(d['units']) or set(by)!=set(d['assessments']): raise ValueError('Unit coverage mismatch')
    for i,u in by.items():
        if not u['source_ids'] or set(u['source_ids'])!={s['id'] for s in u['original_sources']}: raise ValueError('Source coverage mismatch')
    check_coverage(d['article_blueprints'],by)
    if set(d['decisions'])!={p['pair_id'] for p in d['pair_plan']}: raise ValueError('Pair coverage mismatch')
    return raw,d,by

def check_coverage(articles,by):
    ids=[]; article_ids=[]
    for a in articles:
        article_ids.append(a['article_id'])
        for e in [a['primary']]+a['supplements']:
            ids+=e['unit_ids']
            if not e['unit_ids'] or e['lead_unit_id'] not in e['unit_ids'] or set(e['source_ids'])!={s for i in e['unit_ids'] for s in by[i]['source_ids']}: raise ValueError('Invalid event ownership')
    if sorted(ids)!=sorted(by) or len(article_ids)!=len(set(article_ids)): raise ValueError('Lost or duplicate units/articles')

def components(d,by):
    adj=defaultdict(set); reasons=defaultdict(set)
    def link(a,b,reason):
        if a==b:return
        adj[a].add(b);adj[b].add(a);reasons[tuple(sorted((a,b)))].add(reason)
    for p in d['pair_plan']:
        if d['decisions'][p['pair_id']]['relationship'] in SAME|{'supplement'}:link(p['a'],p['b'],'prior_positive')
    sources=defaultdict(list)
    for i,u in by.items():
        for s in u['source_ids']:sources[s].append(i)
    for ids in sources.values():
        for a,b in combinations(sorted(set(ids)),2):link(a,b,'shared_source')
    for a in d['article_blueprints']:
        ids=[i for e in [a['primary']]+a['supplements'] for i in e['unit_ids']]
        for x,y in combinations(sorted(ids),2):link(x,y,'prior_blueprint')
    seen=set();out=[]
    for i in sorted(adj):
        if i in seen:continue
        todo=[i];members=set()
        while todo:
            j=todo.pop()
            if j in members:continue
            members.add(j);todo.extend(adj[j]-members)
        seen|=members
        out.append({'component_id':f'G{len(out)+1:03d}','unit_ids':sorted(members),'trigger_edges':[{'a':x,'b':y,'reasons':sorted(v)} for (x,y),v in sorted(reasons.items()) if x in members and y in members]})
    return out

def payload(c,d,by):
    ids=c['unit_ids'];prev={tuple(sorted((p['a'],p['b']))):d['decisions'][p['pair_id']] for p in d['pair_plan']}
    return {'component_id':c['component_id'],'units':[old.view(by[i],d['assessments'][i]) for i in ids], 'pairs':[{'pair_id':f'R{n:03d}','a':a,'b':b,'prior':prev.get((a,b))} for n,(a,b) in enumerate(combinations(ids,2),1)]}

def text(v):return isinstance(v,str) and bool(v.strip())
def validate(v,data):
    if not isinstance(v,dict) or v.get('component_id')!=data['component_id']:raise ValueError('Invalid component')
    units={u['unit_id']:u for u in data['units']};pairs={p['pair_id']:p for p in data['pairs']}
    rows=v.get('pair_reviews'); groups=v.get('event_groups'); articles=v.get('articles')
    if not all(isinstance(x,list) for x in (rows,groups,articles)):raise ValueError('Missing lists')
    seen=set(); rel={}
    for r in rows:
        if not isinstance(r,dict) or r.get('pair_id') not in pairs or r['pair_id'] in seen or r.get('identity') not in IDENTITY or not text(r.get('reason')):raise ValueError('Invalid identity judgment')
        p=pairs[r['pair_id']];a,b=p['a'],p['b']
        if r.get('a_source_id') not in {s['id'] for s in units[a]['original_sources']} or r.get('b_source_id') not in {s['id'] for s in units[b]['original_sources']}:raise ValueError('Invalid source ownership')
        seen.add(r['pair_id']);rel[frozenset((a,b))]=r['identity']
    if seen!=set(pairs):raise ValueError('Incomplete pair review')
    owned=[];gmap={}
    for g in groups:
        if not isinstance(g,dict) or not isinstance(g.get('unit_ids'),list) or not g['unit_ids'] or not text(g.get('event_id')) or g['event_id'] not in g['unit_ids'] or g['event_id'] in gmap or not text(g.get('reason')):raise ValueError('Invalid event group')
        ids=g['unit_ids']
        if any(not isinstance(i,str) or i not in units for i in ids) or len(set(ids))!=len(ids):raise ValueError('Invalid unit IDs')
        if any(rel[frozenset((a,b))] not in SAME for a,b in combinations(ids,2)):raise ValueError('Unsafe identity merge')
        owned+=ids;gmap[g['event_id']]=ids
    if sorted(owned)!=sorted(units):raise ValueError('Lost or duplicated units')
    owned=[]
    for a in articles:
        if not isinstance(a,dict) or a.get('primary_id') not in gmap or not isinstance(a.get('supplements'),list) or not text(a.get('focus')) or not text(a.get('reason')):raise ValueError('Invalid article')
        p=a['primary_id'];owned.append(p)
        for s in a['supplements']:
            if not isinstance(s,dict) or s.get('event_id') not in gmap or s['event_id']==p or not text(s.get('reason')):raise ValueError('Invalid supplementary event')
            q=s['event_id'];owned.append(q)
            if any(rel[frozenset((x,y))]!='distinct' for x in gmap[p] for y in gmap[q]):raise ValueError('Supplement identity not confirmed distinct')
    if sorted(owned)!=sorted(gmap):raise ValueError('Lost, duplicate or chained event assignment')
    return v

def singleton(i,d,by):
    return {'article_id':'A'+i,'primary':{'event_id':i,'lead_unit_id':i,'unit_ids':[i],'source_ids':sorted(by[i]['source_ids']),'event_title':d['assessments'][i]['event_title']},'supplements':[],'focus':d['assessments'][i]['event_title'],'composition_review':None}

def rebuild(d,by,plan,reviews):
    touched={i for c in plan for i in c['unit_ids']}
    out=[a for a in d['article_blueprints'] if not any(i in touched for e in [a['primary']]+a['supplements'] for i in e['unit_ids'])]
    for c in plan:
        r=reviews.get(c['component_id'])
        if not r:
            # Unreviewed affected units remain independent; no unsafe inherited merges.
            out.extend(singleton(i,d,by) for i in c['unit_ids']);continue
        groups={g['event_id']:g for g in r['event_groups']}
        def ev(i):
            g=groups[i];ids=sorted(g['unit_ids'])
            return {'event_id':i,'lead_unit_id':i,'unit_ids':ids,'source_ids':sorted({s for u in ids for s in by[u]['source_ids']}),'event_title':d['assessments'][i]['event_title'],'identity_review_reason':g['reason']}
        for a in r['articles']:
            i=a['primary_id'];out.append({'article_id':'A'+i,'primary':ev(i),'supplements':[dict(ev(s['event_id']),relationship_reasons=[s['reason']]) for s in a['supplements']],'focus':a['focus'],'composition_review':{'reason':a['reason'],'component_id':c['component_id']}})
    check_coverage(out,by);return sorted(out,key=lambda a:a['article_id'])

def run(path):
    raw,d,by=load(path);plan=components(d,by);engine.load_budget();sp=engine.CACHE/STATE
    ident={'version':VERSION,'input_sha256':hashlib.sha256(raw).hexdigest(),'plan':plan}
    state=json.loads(sp.read_text()) if sp.exists() else {**ident,'reviews':{},'diagnostics':[]}
    if any(state.get(k)!=v for k,v in ident.items()):raise ValueError('Checkpoint mismatch')
    for c in plan:
        if c['component_id'] in state['reviews']:validate(state['reviews'][c['component_id']],payload(c,d,by))
    engine.atomic_json(sp,state);original=engine.request_model;stop='interrupted'
    failed_groups=[]
    def logged(model,payload,key,stage):
        if sum(engine.ATTEMPTS.values())>=REQUEST_LIMIT:raise engine.CycleTimeLimit('Refinement request limit')
        before=engine.ATTEMPTS[model];r={'model':model,'stage':stage}
        try:
            v=original(model,payload,key,stage);r.update(outcome='response',finish_reason=(v.get('candidates') or [{}])[0].get('finishReason'));return v
        except HTTPError as e:r.update(outcome='http',status=e.code);raise
        except Exception as e:r['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(r);engine.atomic_json(sp,state)
    def write():
        articles=rebuild(d,by,plan,state['reviews']);complete=len(state['reviews'])==len(plan)
        engine.atomic_json(REPORT,{'version':VERSION,'complete':complete,'stop_reason':stop,'input_report_sha256':ident['input_sha256'],'raw_sha256':d['raw_sha256'],'unit_count':len(by),'units':d['units'],'assessments':d['assessments'],'pair_plan':d['pair_plan'],'decisions':d['decisions'],'prior_article_blueprints':d['article_blueprints'],'refinement_plan':plan,'refinement_reviews':state['reviews'],'article_blueprints':articles,'article_count':len(articles),'prior_article_count':len(d['article_blueprints']),'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Targeted connected components only; no global duplicate guarantee.','Original headlines only, source ID validation is not fact verification.','Pending groups are independent provisional candidates.','No final selection or ranking.']})
    try:
        with patch.object(engine,'request_model',logged):
            for c in plan:
                k=c['component_id']
                if k in state['reviews']:continue
                data=payload(c,d,by)
                failures=[]
                def checked(value, supplied):
                    try:return validate(value,supplied)
                    except (ValueError,KeyError,IndexError,TypeError) as exc:
                        # Validator errors contain only structural diagnostics, not source text.
                        detail=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
                        failures.append(detail)
                        state['diagnostics'].append({'outcome':'validator_rejected','component_id':k,'reason':detail})
                        engine.atomic_json(sp,state)
                        raise
                try:
                    try:r=checked(engine.ask_once(PROMPT,data,12000,validator=checked,task_stage='composition_refinement'),data)
                    except engine.ResponseFormatError:
                        state['diagnostics'].append({'outcome':'format_validation_failed','component_id':k});engine.atomic_json(sp,state)
                        # Different prompt bypasses the invalid response attempt; retain the same strict validator.
                        repair=PROMPT+'\n修正模式：先核對所有 pair_id、每側 source ID、event_groups 及 articles 的完整分配。不可合併 uncertain/distinct；不確定時保留獨立文章。前次驗證問題：'+('; '.join(sorted(set(failures))) or 'JSON/輸出格式不符')
                        r=checked(engine.ask_once(repair,data,12000,validator=checked,task_stage='composition_refinement_repair'),data)
                except engine.ResponseFormatError:
                    failed_groups.append(k)
                    state['diagnostics'].append({'outcome':'group_deferred_after_format_failure','component_id':k});engine.atomic_json(sp,state)
                    write();continue
                state['reviews'][k]=r;engine.atomic_json(sp,state);write();print('Reviewed',k,len(state['reviews']),'/',len(plan),flush=True)
        stop='complete' if len(state['reviews'])==len(plan) else 'format_groups_deferred'
        if failed_groups:raise engine.ResponseFormatError('Deferred groups: '+','.join(failed_groups))
    except engine.CycleTimeLimit:stop='resource_budget';raise
    except engine.ModelsUnavailable:stop='models_unavailable';raise
    except RuntimeError as exc:
        if stop=='interrupted':stop='model_or_runtime_error'
        raise
    finally:write()

class Tests(unittest.TestCase):
    def fixture(self):
        by={i:{'unit_id':i,'kind':'event','source_ids':[n],'original_sources':[{'id':n,'title':'fixture '+i}]} for n,i in enumerate('ABC',1)}
        d={'assessments':{i:{'event_title':i,'level':'high','reason':'fixture','uncertainty':'','dimensions':[]} for i in by},'pair_plan':[{'pair_id':'P1','a':'A','b':'B'},{'pair_id':'P2','a':'B','b':'C'}],'decisions':{'P1':{'relationship':'same_event_update'},'P2':{'relationship':'supplement'}},'article_blueprints':[]}
        d['article_blueprints']=[singleton(i,d,by) for i in by];c=components(d,by)[0];data=payload(c,d,by)
        r={'component_id':c['component_id'],'pair_reviews':[{'pair_id':p['pair_id'],'identity':'distinct','a_source_id':by[p['a']]['source_ids'][0],'b_source_id':by[p['b']]['source_ids'][0],'reason':'separate actions'} for p in data['pairs']], 'event_groups':[{'event_id':i,'unit_ids':[i],'reason':'separate'} for i in by],'articles':[{'primary_id':'A','supplements':[{'event_id':'B','reason':'adds useful context'}],'focus':'A','reason':'A leads'},{'primary_id':'C','supplements':[],'focus':'C','reason':'separate'}]}
        return d,by,c,data,r
    def test_valid_complement(self):
        d,b,c,p,r=self.fixture();validate(r,p);out=rebuild(d,b,[c],{c['component_id']:r});self.assertEqual(len(out),2);self.assertEqual(out[0]['supplements'][0]['source_ids'],[2])
    def test_unsafe_merge(self):
        d,b,c,p,r=self.fixture();r['event_groups']=[{'event_id':'A','unit_ids':['A','B'],'reason':'fixture'},{'event_id':'C','unit_ids':['C'],'reason':'fixture'}]
        with self.assertRaises(ValueError):validate(r,p)
    def test_uncertain_attachment(self):
        d,b,c,p,r=self.fixture();r['pair_reviews'][0]['identity']='uncertain'
        with self.assertRaises(ValueError):validate(r,p)
    def test_wrong_source(self):
        d,b,c,p,r=self.fixture();r['pair_reviews'][0]['a_source_id']=999
        with self.assertRaises(ValueError):validate(r,p)
    def test_duplicate_assignment(self):
        d,b,c,p,r=self.fixture();r['articles'].append({'primary_id':'B','supplements':[],'focus':'B','reason':'fixture'})
        with self.assertRaises(ValueError):validate(r,p)
    def test_pending_preserves(self):
        d,b,c,p,r=self.fixture();self.assertEqual(len(rebuild(d,b,[c],{})),3)
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'reviews':{'G001':{}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('G001',json.loads((engine.CACHE/STATE).read_text())['reviews'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.composition-input/article-composition-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
