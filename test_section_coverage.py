"""V57.2 isolated same-snapshot Section Editor experiment; no publishing."""
import argparse, hashlib, json, tempfile, unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine

VERSION='57.2'
BATCH_SIZE=80
STATE='source-private-section-coverage-v572.json'
REPORT=Path('section-coverage-report.json')
DIRECTIONS=dict(zip(engine.TAGS,[
 '娛樂、文化、體育、生活及網絡話題；不要把政治經濟當作唯一價值。',
 '企業、金融、政策、零售、消費及產業；區分市場噪音與重大變化。',
 '科技、AI、研究及產業；區分宣傳、宣布與實際成果。',
 '跨國及其他地區的重要事件。', '香港民生、政策、經濟、文化及社會。',
 '美國政治、經濟、文化及社會。', '中國政策、社會、文化及產業。',
 '東南亞各國政治、經濟、文化、社會；不要讓單一國家或大量重複報道淹沒其他事件。']))

def sha(data):return hashlib.sha256(data).hexdigest()

def candidates(raw):
    return [{'id':i,'tags':a.get('candidate_tags',[a['category']]),'title':a['title'],'source':a['source'],'date':a['published_at'],'summary':a.get('summary','')[:240]} for i,a in enumerate(raw['articles'],1)]

def batches(rows):
    return [(tag,group[n:n+BATCH_SIZE]) for tag in engine.TAGS for group in [[c for c in rows if tag in c['tags']]] for n in range(0,len(group),BATCH_SIZE)]

def prompt(tag):
    return f'''你是{tag}專題編輯。{DIRECTIONS[tag]}
目標：找出所有具有獨立新聞價值的事件，不設推薦或後備固定配額，不為數量而推薦。逐一考慮所有候選ID，不能只看前幾則或大媒體。這是分類內的一批，不是全站最終排名。考慮事件的新發展、影響、讀者相關性、文化價值及時效；不要因缺少摘要、只有單一來源、敏感議題或標題不吸睛而自動淘汰。缺少摘要不代表事件不重要，但不得猜測標題未支持的事實。
推薦 recommended：明確有獨立閱讀價值。後備 reserve：有具體潛在價值但現有資料不足以確定、值得總編輯再考慮。低價值、宣傳、無新發展的舊聞不必推薦。每個事件只合併真正同一事件的報道（包括跨語言），相關題材或同一人物的不同事件不得合併。保留歸因與不確定性。不要將數字換算或推論寫成已確認事實。
每個候選事件提供1至3個實際支持該事件的來源ID，繁中標題、簡短事件摘要、獨立的編輯理由（具體解釋為何值得知道，而不只是重述摘要）。reserve 必須交代尚未確定的因素。避免重複使用來源ID。輸出 JSON：{{"events":[{{"source_ids":[1],"title":"標題","event_summary":"事件摘要","editorial_reason":"新聞價值","tier":"recommended 或 reserve","uncertainty":"不確定因素，若無則空字串"}}]}}。'''

def validate(value,rows):
    if not isinstance(value,dict) or not isinstance(value.get('events'),list):raise ValueError('missing events')
    valid={c['id'] for c in rows}; used=set(); out=[]
    for e in value['events']:
        if not isinstance(e,dict):raise ValueError('bad event')
        ids=e.get('source_ids')
        if not isinstance(ids,list) or not 1<=len(ids)<=3 or any(type(i) is not int or i not in valid for i in ids) or len(set(ids))!=len(ids) or used.intersection(ids):raise ValueError('invalid or duplicate source IDs')
        if e.get('tier') not in ('recommended','reserve'):raise ValueError('bad tier')
        fields=('title','event_summary','editorial_reason','uncertainty')
        if any(not isinstance(e.get(k),str) for k in fields) or any(not e[k].strip() for k in fields[:3]) or (e['tier']=='reserve' and not e['uncertainty'].strip()):raise ValueError('missing reasoning')
        used.update(ids)
        out.append({'source_ids':ids,'tier':e['tier'],**{k:e[k].strip()[:500] for k in fields}})
    return {'events':out}

def verify(raw_bytes,audit):
    if audit.get('version')!='57.1' or not audit.get('complete') or audit.get('raw_sha256')!=sha(raw_bytes):raise RuntimeError('Baseline audit/snapshot mismatch or incomplete audit')
    rows=candidates(json.loads(raw_bytes)); ids={r['id'] for r in rows}
    if len(rows)!=audit['raw_source_count'] or {r['id'] for r in audit['candidates']}!=ids:raise RuntimeError('Baseline candidate mismatch')
    for tag in engine.TAGS:
        if set(audit['sections'][tag]['candidate_ids'])!={r['id'] for r in rows if tag in r['tags']}:raise RuntimeError('Baseline section mismatch')
    return rows

def report(audit,rows,state,plan):
    baseline={i for s in audit['sections'].values() for p in s['proposals'] for i in p['source_ids']}
    selected={i for p in audit['selected_events'] for i in p['source_ids']}
    sections={}; all_new=set()
    for tag in engine.TAGS:
        parts=[p for p in state['completed'].values() if p['section']==tag]
        proposals=[e for p in parts for e in p['events']]; reviewed={i for p in parts for i in p['candidate_ids']}
        new={i for e in proposals for i in e['source_ids']}; all_new.update(new)
        old={i for p in audit['sections'][tag]['proposals'] for i in p['source_ids']}
        sections[tag]={'candidate_count':len(audit['sections'][tag]['candidate_ids']),'reviewed_count':len(reviewed),'baseline_proposals':audit['sections'][tag]['proposals'],'proposals':proposals,'recommended_count':sum(e['tier']=='recommended' for e in proposals),'reserve_count':sum(e['tier']=='reserve' for e in proposals),'new_source_ids':sorted(new-old),'baseline_source_ids_not_nominated_in_reviewed_batches':sorted((old&reviewed)-new),'pending_ids':sorted(set(audit['sections'][tag]['candidate_ids'])-reviewed)}
    # Never equate source overlap with event equivalence. Cross-batch consolidation belongs to V57.3.
    result={'version':VERSION,'complete':len(state['completed'])==len(plan),'raw_sha256':audit['raw_sha256'],'baseline_run_id':state['baseline_run_id'],'raw_source_count':len(rows),'baseline_proposed_source_count':len(baseline),'new_proposed_source_count':len(all_new),'new_source_ids':sorted(all_new-baseline),'baseline_selected_source_ids_not_nominated':sorted(selected-all_new) if len(state['completed'])==len(plan) else None,'sections':sections,'baseline_selected_events':audit['selected_events'],'candidates':[{k:v for k,v in c.items() if k!='summary'}|{'has_summary':bool(c['summary'].strip())} for c in rows],'completed_batches':len(state['completed']),'total_batches':len(plan),'api_requests_experiment':{m:engine.ATTEMPTS[m]-state['start_attempts'][m] for m in engine.MODELS},'limits':['Source IDs and proposals are not unique events; no event recall or precision inferred.','Batches may propose duplicate events; consolidation is deferred to V57.3.','Same snapshot and summary truncation; multiple prompt/batching changes tested together.','No extraction, publication or production changes. Raw summaries not exported.']}
    engine.atomic_json(REPORT,result);return result

def run(audit_path,baseline_run_id):
    raw_bytes=Path('raw_news.json').read_bytes(); audit=json.loads(Path(audit_path).read_text()); rows=verify(raw_bytes,audit); plan=batches(rows)
    engine.load_budget(); path=engine.CACHE/STATE
    identity={'raw_sha256':sha(raw_bytes),'audit_sha256':sha(Path(audit_path).read_bytes()),'baseline_run_id':str(baseline_run_id),'version':VERSION,'batch_size':BATCH_SIZE}
    state=json.loads(path.read_text()) if path.exists() else {**identity,'completed':{},'start_attempts':dict(engine.ATTEMPTS)}
    if any(state.get(k)!=v for k,v in identity.items()):raise RuntimeError('Resume identity mismatch')
    engine.atomic_json(path,state)
    def ask(tag,group):
        try:return validate(engine.ask_once(prompt(tag),group,10000,validator=validate,task_stage='section_coverage'),group)['events']
        except engine.ResponseFormatError:
            if len(group)<=1:raise
            mid=len(group)//2
            return ask(tag,group[:mid])+ask(tag,group[mid:])
    try:
        for n,(tag,group) in enumerate(plan):
            key=str(n)
            if key in state['completed']:continue
            events=ask(tag,group)
            state['completed'][key]={'section':tag,'candidate_ids':[r['id'] for r in group],'events':events}
            engine.atomic_json(path,state);report(audit,rows,state,plan)
            print('Completed batch',n+1,'/',len(plan),tag,len(events),'proposals',flush=True)
    finally:report(audit,rows,state,plan)

class Tests(unittest.TestCase):
    def test_validation(self):
        rows=[{'id':1},{'id':2}]; e={'source_ids':[1],'title':'T','event_summary':'S','editorial_reason':'R','tier':'reserve','uncertainty':'U'}
        self.assertEqual(validate({'events':[e]},rows)['events'][0],e)
        for bad in [{**e,'source_ids':[3]},{**e,'uncertainty':''},{**e,'editorial_reason':''}]:
            with self.assertRaises(ValueError):validate({'events':[bad]},rows)
        with self.assertRaises(ValueError):validate({'events':[e,e]},rows)
    def test_batches(self):
        rows=[{'id':i,'tags':['東南亞']} for i in range(263)]
        self.assertEqual([len(x) for _,x in batches(rows)],[80,80,80,23])
        self.assertEqual([x['id'] for _,g in batches(rows) for x in g],list(range(263)))
    def test_resume_and_snapshot(self):
        from contextlib import chdir
        raw={'articles':[{'title':f'T{i}','source':'P','category':'香港','published_at':'2026-12-05','summary':'PRIVATE EXCERPT'} for i in range(3)]}
        b=json.dumps(raw).encode(); rows=candidates(raw)
        audit={'version':'57.1','complete':True,'raw_sha256':sha(b),'raw_source_count':3,'candidates':rows,'sections':{t:{'candidate_ids':[r['id'] for r in rows if t in r['tags']],'proposals':[]} for t in engine.TAGS},'selected_events':[]}
        with tempfile.TemporaryDirectory() as d,chdir(d),patch.object(engine,'CACHE',Path('.cache')),patch.object(engine,'load_budget'),patch.object(engine,'ATTEMPTS',dict.fromkeys(engine.MODELS,0)),patch(__name__+'.BATCH_SIZE',2):
            Path('raw_news.json').write_bytes(b);Path('audit.json').write_text(json.dumps(audit))
            with patch.object(engine,'ask_once',side_effect=[{'events':[]},engine.ModelsUnavailable('fixture')]):
                with self.assertRaises(engine.ModelsUnavailable):run('audit.json','123')
            self.assertFalse(json.loads(REPORT.read_text())['complete'])
            with patch.object(engine,'ask_once',return_value={'events':[]}) as call:run('audit.json','123');self.assertEqual(call.call_count,1)
            self.assertTrue(json.loads(REPORT.read_text())['complete']);self.assertNotIn('PRIVATE EXCERPT',REPORT.read_text())
            Path('raw_news.json').write_bytes(b+b' ')
            with self.assertRaises(RuntimeError):run('audit.json','123')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--audit',default='.baseline-audit/editorial-audit-report.json');p.add_argument('--baseline-run-id');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif not a.baseline_run_id or not a.baseline_run_id.isdecimal():p.error('numeric baseline run ID required')
    else:run(a.audit,a.baseline_run_id)
