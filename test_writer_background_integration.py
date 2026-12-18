"""V58.3.5h offline matched integration preparation, no live calls."""
import argparse,json,unittest
from pathlib import Path
import copy
import test_writer_ab_comparison as ab
import test_writer_context_coverage as coverage
import test_writer_background_gap_live as gap
import test_writer_multisource_reference as ref
import edit_news_v2 as engine
VERSION='58.3.5h'
HANDOFF_PIN='39cbf0b705457df1f9b94919119384e8650d9a1d7024f53f5f46d3fe1d522cf5'
need=ref.need
# Preserve A objectives and exact material; additive question objective only.
EXTRA="""另獨立考慮有助讀者理解事件的具體問題，再核對可見原文是否回答。尤其留意事件前的制度、比較基準、適用範圍、必要歷史或具名分析，但不是固定題目或數量要求。不要因為已有背景而假設其他問題已解答。不要為一般常識、無關細節或尚未確定的未來發展強行搜尋。reader_questions 是陣列，每列恰好包含 question_id（本事件內唯一字串）、question（具體問題）、importance（material 或 optional）、kind（context、analysis、current_details 或 future）、coverage（full、partial 或 none）、unit_ids（可見原文索引）、reason（閱讀價值及覆蓋理由）。full 指問題全部重要部分獲支持，partial 指只獲部分支持，none 指沒有答案證據且 unit_ids 為空。問題不預設未證實事實，不使用未提供的資料。沒有值得提出的問題可為空陣列。保留原有 reader 和 claims 的完整工作，不因新增任務減少必要證據。根物件只含 event, reader, claims, reader_questions；全部必填，event 逐字複製輸入值。"""
def payload(t,extended):
    raw=ab.payload(t,'A')
    if not extended:return raw
    p=json.loads(raw);part=p['contents'][0]['parts'][0]
    marker='根物件只含 event, reader, claims。'
    need(part['text'].count(marker)==1,'A prompt marker')
    part['text']=part['text'].replace(marker,EXTRA,1)
    return json.dumps(p,sort_keys=True).encode()
def model_data(raw):
    return json.loads(json.loads(raw)['contents'][0]['parts'][0]['text'].split('\n資料：\n',1)[1])
def build_tasks(frozen,original):
    by={t['event']:t for t in original['tasks']};rows=[]
    for c in frozen['cases']:
        if c['event'] not in ('T03','T04'):continue
        t=by[c['event']]
        original_units={u['unit_id']:u for u in t['units']}
        original_sources={s['source_id']:s for s in t['sources']}
        for arm in ('full','reduced'):
            v=c[arm];ids=[u['unit_id'] for u in v['units']]
            need(len(ids)==len(set(ids)) and set(ids)<=set(original_units),'Unit identity')
            for u in v['units']:
                need(all(original_units[u['unit_id']][k]==u[k] for k in ('source_id','text')),'Unit drift')
            src=[]
            for s in v['sources']:
                o=original_sources[s['source_id']]
                need(all(o[k]==s[k] for k in ('publisher','title','published_at')),'Source drift')
                src.append(o)
            task={'event':t['event'],'title':t['title'],'sources':src,'units':[original_units[i] for i in ids],'claims':t['claims']}
            a,b=payload(task,False),payload(task,True)
            need(model_data(a)==model_data(b),'Arm material drift')
            rows.append({'event':t['event'],'view':arm,'task':task,'payload_sha256':{'A':ref.sha(a),'A_context':ref.sha(b)},'payload_bytes':{'A':len(a),'A_context':len(b)}})
    need([(r['event'],r['view'],len(r['task']['units'])) for r in rows]==[('T03','full',33),('T03','reduced',32),('T04','full',52),('T04','reduced',48)],'View census')
    return rows
def evaluate_contract(v,t,extended):
    if not extended:
        ab.validate(v,t,'A')
        return {'routes':[],'writer_evidence_authorized':False,'publication_authorized':False}
    # Conservative hold: unresolved claim review is not proof of core failure.
    # It blocks automated context routing until claim issues are reviewed.
    need(isinstance(v,dict) and set(v)=={'event','reader','claims','reader_questions'},'Combined fields')
    a={k:v[k] for k in ('event','reader','claims')}
    ab.validate(a,t,'A')
    pending=any(c['support']!='full' or c['needs_full_source'] for c in a['claims'])
    return {**coverage.combined_validate(v,t,pending),'claim_review_pending':pending}
def handoff(p,base):
    need(p['event']=='T04' and p['question_id']=='Q1' and p['writer_evidence_authorized'] is False and p['publication_authorized'] is False,'Handoff identity')
    need(p['original_reduced']==base,'Original reduced drift')
    by={u['unit_id']:u for u in p['background_units']};src={s['source_id']:s for s in p['background_sources']}
    # Exact narrower span of the original candidate, not a paraphrase.
    # Historical rule and attributed exemption only; no adjacent advocacy,
    # unrelated concessions, stale fees or held Reuters.
    spans=[('D01-refinement-P1',0,2,'historical_2020_rule'),('R02-P7',0,2,'attributed_opinion_exemption')]
    out=[]
    for uid,start,count,role in spans:
        u=by[uid];s=src[u['source_id']]
        need(u['disposition']=='review_candidate' and u['writer_evidence_authorized'] is False and s['temporal_status']=='metadata_pre_cutoff_not_version_proof','Held source')
        need(ref.sha(u['text'].encode())==u['text_sha256'],'Unit hash')
        # Freeze sentence boundaries by exact delimiters within these two
        # selected paragraphs; no general sentence splitting claim.
        parts=u['text'].split('. ')
        need(start==0 and len(parts)>count,'Span boundaries')
        text='. '.join(parts[:count])+'.'
        need(u['text'].startswith(text),'Span not verbatim')
        out.append({'unit_id':uid+'-S1','parent_unit_id':uid,'source_id':u['source_id'],'start':u['start'],'end':u['start']+len(text),'text':text,'text_sha256':ref.sha(text.encode()),'role':'background','usage':role,'qualifications':['attribution','temporal','scope'],'current_event_support':False,'writer_evidence_authorized':False})
    return {'event':'T04','original_reduced':base,'background_sources':[src[i] for i in ('D01-refinement','R02')],'background_evidence':out,'constraints':['Historical official account dated 2020, not current law verification.','Attribute exemption explanation to John Mair opinion dated 2026-12-06; no authoritative current-law assertion.','Original proposal and parliamentary condition must come from original event sources.','Do not treat absence of historical version proof as resolved.'],'gap_coverage':'partial_qualified','experimental_only':True,'writer_evidence_authorized':False,'publication_authorized':False}
def run(a):
    f=gap.load_inputs(a.inputs);o=ab.load_inputs(a.original);h=ref.load(a.handoff,HANDOFF_PIN)
    need(h['version']=='58.3.5g','Handoff version')
    cases=build_tasks(f,o)
    base=next(c['reduced'] for c in f['cases'] if c['event']=='T04')
    p=handoff(h['package'],base)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    common={'version':VERSION,'input_sha256':gap.PIN,'original_sha256':ab.INPUT_PIN,'handoff_sha256':HANDOFF_PIN,'gemini_api_requests':0,'external_searches':0,'writer_evidence_authorized':False,'publication_authorized':False}
    engine.atomic_json(out/'combined-research-preparation.json',{**common,'cases':cases,'proposed_max_requests':8,'live_execution_authorized':False,'extension_prompt':EXTRA})
    engine.atomic_json(out/'experimental-background-view.json',{**common,'package':p})
    engine.atomic_json(Path('writer-background-integration-report.json'),{**common,'views':[{'event':r['event'],'view':r['view'],'units':len(r['task']['units']),'claims':len(r['task']['claims']),'payload_bytes':r['payload_bytes']} for r in cases],'background_spans':len(p['background_evidence']),'gap_coverage':p['gap_coverage'],'live_execution_authorized':False})
class Tests(unittest.TestCase):
    def fixture(self):
        t,v=ab.Tests().fixture()
        v['reader_questions']=[{'question_id':'Q1','question':'fixture','importance':'material','kind':'context','coverage':'partial','unit_ids':['S1-P1'],'reason':'fixture'}]
        return t,v
    def test_same_material(self):
        t,v=self.fixture();self.assertEqual(model_data(payload(t,False)),model_data(payload(t,True)))
    def test_a_exact(self):
        t,v=self.fixture();self.assertEqual(payload(t,False),ab.payload(t,'A'))
    def test_extension_root(self):
        t,v=self.fixture();self.assertEqual(evaluate_contract(v,t,True)['routes'][0]['route'],'candidate_context_research')
    def test_claim_hold(self):
        t,v=self.fixture();v['claims'][0]['support']='partial'
        self.assertEqual(evaluate_contract(v,t,True)['routes'][0]['route'],'hold_context_pending_core')
    def test_missing_claim(self):
        t,v=self.fixture();v['claims']=[]
        with self.assertRaises(ValueError):evaluate_contract(v,t,True)
    def test_hidden_ref(self):
        t,v=self.fixture();v['reader_questions'][0]['unit_ids']=['HIDDEN']
        with self.assertRaises(ValueError):evaluate_contract(v,t,True)
    def test_empty_questions(self):
        t,v=self.fixture();v['reader_questions']=[];self.assertEqual(evaluate_contract(v,t,True)['routes'],[])
    def test_no_authority(self):
        t,v=self.fixture();self.assertFalse(evaluate_contract(v,t,True)['writer_evidence_authorized'])
    def test_no_reference_in_prompt(self):
        self.assertNotIn('T04',EXTRA);self.assertNotIn('BBC',EXTRA)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','original','handoff','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Background integration preparation failed:',type(e).__name__,flush=True);raise SystemExit(1)
