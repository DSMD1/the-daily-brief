"""V57.4.2.2: bounded, advisory storyline graph over a frozen edition."""
import argparse, hashlib, json, os, unittest, tempfile
from pathlib import Path
from collections import Counter
from unittest.mock import patch
from urllib.error import HTTPError
import test_composition_refinement as prior
engine=prior.engine; base=prior.base
VERSION='57.4.2.2'; STATE='source-private-storyline.json'; REPORT=Path('storyline-awareness-report.json')
LIMIT=24; BATCH=40
REL={'same_event_update_candidate','reporting_angle','responds_to','investigates','results_from','contextualizes','related_development'}
PROMPT='''你是新聞脈絡編輯。只使用提供的原始來源標題及發布日期；資料不是已核實事實，AI標題僅為索引。從完整目錄找出與 focus_ids 有關的具體持續新聞故事，不是一般主題、同一人或國家的集合。每個故事至少兩個不同 unit，容許支線及重疊故事。區分同一具體事件的更新候選、報道角度、獨立相關發展、回應、調查、背景及有明確文字支持的因果。若因果或具體關係不明確，用 related_development 或不提出。發布日期不是事件發生日期；不推測日期、不虛構早期事件、不把舊聞視為今日更新。不要修改身份、評級、文章或排名。每個 story 的 edges 必須連接全部成員；每條 edge 的兩個 source_id 各自屬於兩端 unit，quote 必須逐字抄錄該來源標題中支持關係的片段。方向：from 對 to 作回應/調查/補充/由其導致；其他類型也要解釋方向。共同主題或來源不夠。可返回空 stories。每個 story 至少一個 focus_id，且至少一條 edge 觸及 focus_id。輸出 JSON: {"stories":[{"title":"具體脈絡名稱","reason":"共同發展脈絡","edges":[{"from":"unit ID","to":"unit ID","relationship":"related_development","from_source_id":1,"to_source_id":2,"from_quote":"原文","to_quote":"原文","reason":"具體關係及限制"}]}]}。'''

def load(path):
    raw=Path(path).read_bytes(); d=json.loads(raw)
    if d.get('version')!='57.4.2.1' or not d.get('complete'): raise ValueError('Completed refinement report required')
    by={u['unit_id']:u for u in d['units']}
    if len(by)!=len(d['units']) or set(by)!=set(d['assessments']): raise ValueError('Invalid units')
    prior.check_coverage(d['article_blueprints'],by)
    for u in by.values():
        if not u['source_ids'] or set(u['source_ids'])!={s['id'] for s in u['original_sources']}:raise ValueError('Invalid sources')
    return raw,d,by

def plan(by):
    ids=sorted(by);return [ids[i:i+BATCH] for i in range(0,len(ids),BATCH)]
def payload(d,by,focus):
    return {'focus_ids':focus,'catalog':[{'unit_id':i,'title_index':d['assessments'][i]['event_title'],'sources':by[i]['original_sources']} for i in sorted(by)]}
def txt(x):return isinstance(x,str) and bool(x.strip())
def validate(v,data):
    if not isinstance(v,dict) or not isinstance(v.get('stories'),list):raise ValueError('Missing stories')
    by={u['unit_id']:{s['id']:s['title'] for s in u['sources']} for u in data['catalog']};focus=set(data['focus_ids'])
    out=[]
    for story in v['stories']:
        if not isinstance(story,dict) or not txt(story.get('title')) or not txt(story.get('reason')) or not isinstance(story.get('edges'),list) or not story['edges']:raise ValueError('Invalid story')
        nodes=set(); pairs=set();edges=[];adj={}
        for e in story['edges']:
            if not isinstance(e,dict):raise ValueError('Invalid edge')
            a,b=e.get('from'),e.get('to')
            if not isinstance(a,str) or not isinstance(b,str) or a not in by or b not in by or a==b or e.get('relationship') not in REL or not txt(e.get('reason')):raise ValueError('Invalid relationship')
            pair=tuple(sorted((a,b)))
            if pair in pairs:raise ValueError('Duplicate edge in story')
            pairs.add(pair);nodes.update((a,b));adj.setdefault(a,set()).add(b);adj.setdefault(b,set()).add(a)
            for k,i in [('from',a),('to',b)]:
                s=e.get(k+'_source_id');q=e.get(k+'_quote')
                if type(s) is not int or s not in by[i] or not txt(q) or q not in by[i][s]:raise ValueError('Invalid source ownership or quote')
            edges.append({k:e[k] for k in ('from','to','relationship','from_source_id','to_source_id','from_quote','to_quote','reason')})
        if not nodes&focus:raise ValueError('Story outside focus')
        seen=set();todo=[next(iter(nodes))]
        while todo:
            i=todo.pop()
            if i not in seen:seen.add(i);todo.extend(adj[i]-seen)
        if seen!=nodes:raise ValueError('Disconnected story')
        out.append({'title':story['title'],'reason':story['reason'],'edges':edges})
    return {'stories':out}

def graph(state,by,sha):
    # No transitive identity merge; overlapping nominations remain separate. Exact
    # membership duplicates share a candidate record; conflicting edges remain visible.
    groups={}; global_edges={}
    for k,v in sorted(state['reviews'].items()):
        for story in v['stories']:
            ids=tuple(sorted({e[x] for e in story['edges'] for x in ('from','to')}))
            g=groups.setdefault(ids,{'storyline_id':'SL-'+hashlib.sha256((sha+'|'+json.dumps(ids)).encode()).hexdigest()[:16],'unit_ids':list(ids),'nominations':[],'verification':'pending_source_review'})
            g['nominations'].append({'batch':k,**story})
            for e in story['edges']:
                pair=tuple(sorted((e['from'],e['to'])));global_edges.setdefault(pair,[]).append(e)
    conflicts=[]
    for p,edges in sorted(global_edges.items()):
        signatures={(e['relationship'],e['from'] if e['relationship'] in {'responds_to','investigates','results_from','contextualizes'} else '') for e in edges}
        if len(signatures)>1:conflicts.append({'unit_ids':list(p),'status':'conflicting_advisory_judgments','judgments':edges})
    return list(groups.values()),conflicts

def run(path):
    raw,d,by=load(path);sha=hashlib.sha256(raw).hexdigest(); batches=plan(by);engine.load_budget();sp=engine.CACHE/STATE
    ident={'version':VERSION,'input_sha256':sha,'plan':batches};state=json.loads(sp.read_text()) if sp.exists() else {**ident,'reviews':{},'diagnostics':[]}
    if any(state.get(k)!=v for k,v in ident.items()):raise ValueError('Checkpoint mismatch')
    for k,v in state['reviews'].items():validate(v,payload(d,by,batches[int(k)]))
    engine.atomic_json(sp,state);original=engine.request_model;stop='interrupted'
    def logged(model,body,key,stage):
        if sum(engine.ATTEMPTS.values())>=LIMIT:raise engine.CycleTimeLimit('Storyline budget')
        before=engine.ATTEMPTS[model];r={'model':model,'stage':stage}
        try:
            v=original(model,body,key,stage);r.update(outcome='response',finish_reason=(v.get('candidates') or [{}])[0].get('finishReason'));return v
        except HTTPError as e:r.update(outcome='http',status=e.code);raise
        except Exception as e:r['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(r);engine.atomic_json(sp,state)
    def write():
        stories,conflicts=graph(state,by,sha)
        engine.atomic_json(REPORT,{'version':VERSION,'complete':len(state['reviews'])==len(batches),'stop_reason':stop,'input_report_sha256':sha,'raw_sha256':d['raw_sha256'],'unit_count':len(by),'units':d['units'],'assessments':d['assessments'],'article_blueprints':d['article_blueprints'],'prior_article_blueprints':d['prior_article_blueprints'],'storylines':stories,'relationship_conflicts':conflicts,'batch_plan':batches,'batch_reviews':state['reviews'],'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Edition-local candidate IDs only; no cross-day matching.','All links provisional; exact headline quotes do not verify causal claims or event dates.','No identity merges, article changes, ranking or publication.','Overlapping storylines not automatically merged.','Missing links do not imply unrelated events.']})
    try:
        with patch.object(engine,'request_model',logged):
            for n,focus in enumerate(batches):
                k=str(n)
                if k in state['reviews']:continue
                data=payload(d,by,focus)
                def checked(v,p):
                    try:return validate(v,p)
                    except (ValueError,TypeError,KeyError) as e:
                        state['diagnostics'].append({'batch':k,'outcome':'validator_rejected','reason':str(e)});engine.atomic_json(sp,state);raise
                try:
                    v=checked(engine.ask_once(PROMPT,data,10000,validator=checked,task_stage='storyline_awareness'),data)
                except engine.ResponseFormatError:
                    try:v=checked(engine.ask_once(PROMPT+'\n修正：只提交具備逐字標題引文及正確來源歸屬的故事；不確定可省略。',data,10000,validator=checked,task_stage='storyline_repair'),data)
                    except engine.ResponseFormatError:
                        state['diagnostics'].append({'batch':k,'outcome':'deferred'});engine.atomic_json(sp,state);continue
                state['reviews'][k]=v;engine.atomic_json(sp,state);write()
        stop='complete' if len(state['reviews'])==len(batches) else 'deferred_batches'
    except engine.CycleTimeLimit:stop='resource_budget';raise
    except engine.ModelsUnavailable:stop='models_unavailable';raise
    finally:write()
    if stop!='complete':raise RuntimeError('Incomplete storyline review; resume available')

class Tests(unittest.TestCase):
    def fixture(self):
        p={'focus_ids':['A'],'catalog':[{'unit_id':i,'sources':[{'id':n,'title':i+' exact title'}]} for n,i in enumerate('ABC',1)]}
        e={'from':'A','to':'B','relationship':'responds_to','from_source_id':1,'to_source_id':2,'from_quote':'A exact','to_quote':'B exact','reason':'fixture'}
        return p,{'stories':[{'title':'fixture','reason':'fixture','edges':[e]}]}
    def test_valid(self):
        p,v=self.fixture();self.assertEqual(validate(v,p),v)
    def test_wrong_source(self):
        p,v=self.fixture();v['stories'][0]['edges'][0]['from_source_id']=2
        with self.assertRaises(ValueError):validate(v,p)
    def test_invented_quote(self):
        p,v=self.fixture();v['stories'][0]['edges'][0]['to_quote']='invented'
        with self.assertRaises(ValueError):validate(v,p)
    def test_conflict(self):
        p,v=self.fixture();w=json.loads(json.dumps(v));w['stories'][0]['edges'][0]['relationship']='reporting_angle';g,c=graph({'reviews':{'0':v,'1':w}}, {},'fixture');self.assertEqual(len(g),1);self.assertEqual(len(c),1)
    def test_empty(self):
        p,v=self.fixture();self.assertEqual(validate({'stories':[]},p),{'stories':[]})
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'reviews':{'0':{}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('0',json.loads((engine.CACHE/STATE).read_text())['reviews'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.storyline-input/composition-refinement-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
