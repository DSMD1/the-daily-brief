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
PROMPT='''你是新聞脈絡編輯。原始來源標題及發布時間是候選證據，不是已核實事實。從完整目錄找出具體共同發展脈絡，優先 focus_ids，但容許其他有價值的故事。不可僅因同一人物、公司或題材就連結。先判斷具體行動是否相同：同一場聽證的新證詞是 same_event_update_candidate，不同媒體重述是 reporting_angle；另一次聽證、提交文件、官方回應是獨立事件，可用 investigates、responds_to 或 related_development。歷史資料可用 contextualizes；results_from 只在原文直接支持因果時使用。不確定具體關係才用 related_development，不必追求類型多樣。方向 from 對 to 回應/調查/補充/由其導致；更新由新至舊。不得猜測事件日期或將發布日期當事件日期。保留獨立事件身份，不改文章、評級或排名。每條 edge 的 source_id 必須屬於各自 unit。無需抄錄標題，Python 會附上原文。可返回空 stories。輸出 JSON: {"stories":[{"title":"具體脈絡名稱","reason":"共同發展脈絡","edges":[{"from":"unit ID","to":"unit ID","relationship":"related_development","from_source_id":1,"to_source_id":2,"reason":"具體關係及證據限制"}]}]}。'''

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
    """Normalize valid edges independently; never repair an invalid source ID by guessing."""
    if not isinstance(v,dict) or not isinstance(v.get('stories'),list):raise ValueError('Missing stories')
    by={u['unit_id']:{s['id']:s['title'] for s in u['sources']} for u in data['catalog']}
    out=[]; rejected=[]
    for si,story in enumerate(v['stories']):
        if not isinstance(story,dict) or not txt(story.get('title')) or not txt(story.get('reason')) or not isinstance(story.get('edges'),list) or not story['edges']:
            rejected.append({'story':si,'reason':'Invalid story'});continue
        edges=[];pairs=set();adj={}
        for ei,e in enumerate(story['edges']):
            try:
                if not isinstance(e,dict):raise ValueError('Invalid edge')
                a,b=e.get('from'),e.get('to')
                if not isinstance(a,str) or not isinstance(b,str) or a not in by or b not in by or a==b or e.get('relationship') not in REL or not txt(e.get('reason')):raise ValueError('Invalid relationship')
                pair=tuple(sorted((a,b)))
                if pair in pairs:raise ValueError('Duplicate edge in story')
                clean={k:e[k] for k in ('from','to','relationship','from_source_id','to_source_id','reason')}
                for k,i in [('from',a),('to',b)]:
                    sid=e[k+'_source_id'];q=e.get(k+'_quote')
                    if type(sid) is not int or sid not in by[i]:raise ValueError('Invalid source ownership')
                    if q is not None and (not txt(q) or q not in by[i][sid]):raise ValueError('Invalid legacy quote')
                    clean[k+'_quote']=q if q is not None else by[i][sid]
                pairs.add(pair);edges.append(clean);adj.setdefault(a,set()).add(b);adj.setdefault(b,set()).add(a)
            except (ValueError,TypeError,KeyError) as ex:rejected.append({'story':si,'edge':ei,'reason':str(ex)})
        # Invalid links may disconnect a story. Keep only connected components, not invented bridges.
        remaining=set(adj)
        while remaining:
            todo=[min(remaining)];seen=set()
            while todo:
                i=todo.pop()
                if i not in seen:seen.add(i);todo.extend(adj[i]-seen)
            remaining-=seen
            out.append({'title':story['title'],'reason':story['reason'],'edges':[e for e in edges if e['from'] in seen and e['to'] in seen]})
    if v['stories'] and not out:raise ValueError('All proposed stories rejected: '+json.dumps(rejected,ensure_ascii=False))
    result={'stories':out}
    if rejected:result['rejected']=rejected
    elif isinstance(v.get('rejected'),list):result['rejected']=v['rejected'] # normalized checkpoint
    return result

def time_records(by):
    return {i:{'publication_times':[{'source_id':s['id'],'published_at':s.get('date')} for s in u['original_sources']], 'event_at':None,'update_at':None,'discovered_at':None} for i,u in by.items()}

def overlap_records(stories):
    out=[]
    for i,a in enumerate(stories):
        for b in stories[i+1:]:
            shared=sorted(set(a['unit_ids'])&set(b['unit_ids']))
            if shared:out.append({'storyline_ids':[a['storyline_id'],b['storyline_id']],'shared_unit_ids':shared,'status':'overlap_not_identity'})
    return out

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
        engine.atomic_json(REPORT,{'version':VERSION,'complete':len(state['reviews'])==len(batches),'stop_reason':stop,'input_report_sha256':sha,'raw_sha256':d['raw_sha256'],'unit_count':len(by),'units':d['units'],'assessments':d['assessments'],'article_blueprints':d['article_blueprints'],'prior_article_blueprints':d['prior_article_blueprints'],'storylines':stories,'storyline_overlaps':overlap_records(stories),'event_times':time_records(by),'fix_revision':1,'partial_validation_batches':[k for k,v in state['reviews'].items() if v.get('rejected')],'relationship_conflicts':conflicts,'batch_plan':batches,'batch_reviews':state['reviews'],'api_attempts':dict(engine.ATTEMPTS),'request_diagnostics':state['diagnostics'],'limits':['Edition-local candidate IDs only; no cross-day matching.','All links provisional; exact headline quotes do not verify causal claims or event dates.','No identity merges, article changes, ranking or publication.','Overlapping storylines not automatically merged.','Missing links do not imply unrelated events.']})
    try:
        with patch.object(engine,'request_model',logged):
            for n,focus in enumerate(batches):
                k=str(n)
                if k in state['reviews']:continue
                data=payload(d,by,focus)
                def checked(v,p):
                    try:
                        result=validate(v,p)
                        if result.get('rejected'):
                            state['diagnostics'].append({'batch':k,'outcome':'partial_validation','rejected':result['rejected']});engine.atomic_json(sp,state)
                        return result
                    except (ValueError,TypeError,KeyError) as e:
                        state['diagnostics'].append({'batch':k,'outcome':'validator_rejected','reason':str(e)});engine.atomic_json(sp,state);raise
                try:
                    v=checked(engine.ask_once(PROMPT,data,10000,validator=checked,task_stage='storyline_awareness'),data)
                except engine.ResponseFormatError:
                    try:v=checked(engine.ask_once(PROMPT+'\n修正：逐一核對兩端 unit ID 及各自 source ID，不需抄錄標題；不確定可省略。',data,10000,validator=checked,task_stage='storyline_repair'),data)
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
    def test_partial(self):
        p,v=self.fixture();bad=dict(v['stories'][0]['edges'][0],to_source_id=3);v['stories'][0]['edges'].append(bad)
        r=validate(v,p);self.assertEqual(len(r['stories'][0]['edges']),1);self.assertEqual(len(r['rejected']),1)
    def test_outside_focus(self):
        p,v=self.fixture();p['focus_ids']=['C'];self.assertEqual(validate(v,p),v)
    def test_python_title(self):
        p,v=self.fixture();e=v['stories'][0]['edges'][0];del e['from_quote'];del e['to_quote'];r=validate(v,p);self.assertEqual(r['stories'][0]['edges'][0]['from_quote'],'A exact title')
    def test_unknown_times(self):
        r=time_records({'A':{'original_sources':[{'id':1,'date':'2026-12-05'}]}});self.assertIsNone(r['A']['event_at']);self.assertEqual(r['A']['publication_times'][0]['published_at'],'2026-12-05')
    def test_overlap(self):
        self.assertEqual(overlap_records([{'storyline_id':'1','unit_ids':['A','B']},{'storyline_id':'2','unit_ids':['B','C']}])[0]['shared_unit_ids'],['B'])
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as t,patch.object(engine,'CACHE',Path(t)/'cache'),patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}):
            engine.atomic_json(engine.CACHE/STATE,{'reviews':{'0':{}}});p=Path(t)/'checkpoint.bin';base.checkpoint('seal',p);(engine.CACHE/STATE).unlink();base.checkpoint('restore',p);self.assertIn('0',json.loads((engine.CACHE/STATE).read_text())['reviews'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.storyline-input/composition-refinement-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
