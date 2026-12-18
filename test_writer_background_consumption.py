"""V58.3.6 two-request experimental writing comparison, never publication."""
import argparse,json,os,unittest
from pathlib import Path
import edit_news_v2 as engine
import test_writer_actual_writing as w
import test_writer_multisource_reference as ref
VERSION='58.3.6'
PIN='cbdbef79f93147765e0b2cac7ed91be72a25e36c5d341d566086d52d63ae49e6'
LIMIT=2
CACHE=Path('.v58_3_6_cache')
need=ref.need
COMMON='\n故事 id 必須逐字複製輸入 id（不是序號）。背景材料如有提供，只在有閱讀價值時使用；歷史官方說明不是現行法律核實，評論須具名歸因，不可擴大適用範圍。保留事件來源的提案、條件及時間。不要強行補充背景。'
def prepare(p):
    need(p['event']=='T04' and p['experimental_only'] is True and p['writer_evidence_authorized'] is False and p['publication_authorized'] is False,'Experimental identity')
    b=p['original_reduced'];need(b['event']=='T04' and len(b['units'])==48,'Core census')
    a={'id':'T04','original_event':b['title'],'sources':b['sources'],'evidence':b['units']}
    spans=p['background_evidence'];sources=p['background_sources']
    need([u['unit_id'] for u in spans]==['D01-refinement-P1-S1','R02-P7-S1'],'Span identity')
    need([s['source_id'] for s in sources]==['D01-refinement','R02'],'Source identity')
    need(sum(len(u['text']) for u in spans)==552,'Span census')
    need(all(ref.sha(u['text'].encode())==u['text_sha256'] and u['current_event_support'] is False and u['writer_evidence_authorized'] is False for u in spans),'Span integrity')
    need(all(s['historical_version_verified'] is False and s['temporal_status']=='metadata_pre_cutoff_not_version_proof' for s in sources),'Temporal integrity')
    extra=[{k:u[k] for k in ('unit_id','source_id','text','role','usage','qualifications')} for u in spans]
    src=[{'source_id':s['source_id'],'publisher':s['publisher'],'author':s['author'],'title':s['title'],'source_type':s['source_type'],'published_at':s['metadata']['document_dates'][0]['datePublished'] if s['source_id']=='D01-refinement' else s['metadata']['article_dates'][0]['datePublished'],'temporal_status':s['temporal_status']} for s in sources]
    c={**a,'background_sources':src,'background_evidence':extra,'editorial_cautions':p['constraints']}
    return {'baseline_prompt':engine.writer_prompt(True,'56.5.3')+COMMON,'cases':[{'event':'T04','baseline':a,'structured':c}]}
def load(path):
    d=ref.load(path,PIN);need(d['version']=='58.3.5h' and d['publication_authorized'] is False,'Input identity')
    return prepare(d['package'])
def run(a):
    need(a.free_tier_confirmed,'Free tier confirmation required')
    d=load(a.inputs);need(not CACHE.exists(),'Existing cache')
    key=os.environ['GEMINI_API_KEY'];need(bool(key),'Missing key')
    engine.CACHE=CACHE;engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,'Existing attempts');engine.BUDGET[w.MODEL]=LIMIT
    w.LIMIT=LIMIT
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    engine.atomic_json(out/'writing-inputs.json',d)
    def save(rows,stop):
        common={'version':VERSION,'input_sha256':PIN,'model':w.MODEL,'attempts':dict(engine.ATTEMPTS),'request_ceiling':LIMIT,'stop':stop,'publication_authorized':False,'writer_evidence_authorized':False,'semantic_review_complete':False,'external_searches':0}
        engine.atomic_json(out/'background-consumption-review.json',{**common,'rows':rows})
        engine.atomic_json(Path('writer-background-consumption-report.json'),{**common,'rows':[{k:r[k] for k in ('event','arm','outcome','seconds','usage','original_root','status') if k in r} for r in rows]})
    save([],'started')
    rows,stop=w.execute(d,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop)
    if stop!='complete' or len(rows)!=LIMIT:raise SystemExit(1)
class Tests(unittest.TestCase):
    def test_identity_instruction(self):self.assertIn('id',COMMON)
    def test_ceiling(self):
        old=w.LIMIT
        try:
            w.LIMIT=LIMIT
            self.assertEqual(w.execute({'cases':[{'event':'T04'}]},lambda *a:self.fail('request'),lambda *a:None,lambda:2),([],'request_ceiling'))
        finally:w.LIMIT=old
    def test_no_authority(self):
        with self.assertRaises(ValueError):prepare({'event':'T04','experimental_only':True,'writer_evidence_authorized':True,'publication_authorized':False})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--preflight',action='store_true');p.add_argument('--free-tier-confirmed',action='store_true');p.add_argument('--inputs');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.preflight:load(a.inputs);print('Pinned experimental inputs checked')
    else:run(a)
