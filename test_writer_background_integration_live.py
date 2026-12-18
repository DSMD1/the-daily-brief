"""V58.3.5i matched combined researcher pilot; no search or publication."""
import argparse,json,os,time,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
import edit_news_v2 as engine
import test_writer_ab_comparison as ab
import test_writer_background_integration as prep
import test_writer_context_coverage as coverage
import test_writer_multisource_reference as ref
VERSION='58.3.5i'
PIN='11269f1cf13bd9d9930dcfc59dd3a1c5b5d33ccaf9fdd216255b47d8f68363de'
MODEL=ab.MODEL
LIMIT=8
CACHE=Path('.v58_3_5i_cache')
ARMS=('A','A_context')
need=ref.need
def load(path):
    d=ref.load(path,PIN)
    need(d['version']==prep.VERSION and d['extension_prompt']==prep.EXTRA and d['proposed_max_requests']==LIMIT and d['live_execution_authorized'] is False and d['publication_authorized'] is False and d['writer_evidence_authorized'] is False,'Preparation identity')
    cases=d['cases']
    need([(c['event'],c['view'],len(c['task']['units'])) for c in cases]==[('T03','full',33),('T03','reduced',32),('T04','full',52),('T04','reduced',48)],'Case census')
    for c in cases:
        t=c['task'];need(t['event']==c['event'] and len(t['claims'])==6,'Task identity')
        for arm in ARMS:
            raw=prep.payload(t,arm=='A_context')
            need(ref.sha(raw)==c['payload_sha256'][arm] and len(raw)==c['payload_bytes'][arm],'Payload drift')
        need(prep.model_data(prep.payload(t,False))==prep.model_data(prep.payload(t,True)),'Material drift')
    return cases
def evaluate(response,t,arm):
    decoded=None;shape='unknown';base=None
    try:
        c=response['candidates'][0];need(c.get('finishReason')=='STOP','Incomplete response')
        decoded=json.loads(''.join(x.get('text','') for x in c['content']['parts'] if not x.get('thought')))
        v=decoded;shape='object' if isinstance(v,dict) else 'other'
        if isinstance(v,list) and len(v)==1 and isinstance(v[0],dict) and 'event' in v[0]:
            v=v[0];shape='singleton_object_list'
        # Diagnostic only: separately assess original contract even if the
        # extension is invalid. Never promote a partially accepted response.
        if isinstance(v,dict) and all(k in v for k in ('event','reader','claims')):
            try:base=ab.validate({k:v[k] for k in ('event','reader','claims')},t,'A')
            except (ValueError,KeyError,TypeError,IndexError,AttributeError):pass
        result=prep.evaluate_contract(v,t,arm=='A_context')
        potential=[]
        if arm=='A_context':
            potential=coverage.route(v['reader_questions'],t,False)
        return {'outcome':'accepted','original_root':shape,'decoded':decoded,'validated':v,'base_contract_accepted':base is not None,'routing':result,'question_routes_before_claim_hold':potential}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {'outcome':'invalid_response','original_root':shape,'decoded':decoded,'base_contract_accepted':base is not None,'error_type':type(e).__name__}
def execute(cases,request,save,attempts):
    need(len(cases)*2<=LIMIT,'Case ceiling')
    rows=[];stop='complete'
    # Counterbalance order across views: A first for T03 full and T04 reduced.
    for i,c in enumerate(cases):
        for arm in (ARMS if i in (0,3) else ARMS[::-1]):
            if len(rows)>=LIMIT or attempts()>=LIMIT:return rows,'request_ceiling'
            t=c['task'];raw=prep.payload(t,arm=='A_context')
            need(ref.sha(raw)==c['payload_sha256'][arm],'Payload drift')
            row={'event':c['event'],'view':c['view'],'arm':arm,'model':MODEL,'payload_sha256':ref.sha(raw),'payload_bytes':len(raw)}
            start=time.monotonic()
            try:
                r=request(MODEL,raw,c['event']+'_'+c['view']+'_'+arm);row['response']=r
                row['usage']={k:v for k,v in r.get('usageMetadata',{}).items() if k in ('promptTokenCount','candidatesTokenCount','totalTokenCount','thoughtsTokenCount','cachedContentTokenCount') and type(v) is int}
                row.update(evaluate(r,t,arm))
            except HTTPError as e:
                row.update(outcome='http',status=e.code)
                if e.code!=503:stop='http_'+str(e.code)
            except (URLError,TimeoutError):row['outcome']='transport_failure'
            except Exception as e:row.update(outcome='local_error',error_type=type(e).__name__);stop='local_error'
            finally:
                row['seconds']=round(time.monotonic()-start,2);rows.append(row);save(rows,stop)
            if stop!='complete':return rows,stop
    return rows,stop
def public_rows(rows):
    out=[]
    for r in rows:
        x={k:r[k] for k in ('event','view','arm','outcome','seconds','usage','original_root','status','base_contract_accepted') if k in r}
        if r['outcome']=='accepted':
            v=r['validated'];x.update(reader_count=len(v['reader']),claim_count=len(v['claims']),question_count=len(v.get('reader_questions',[])),candidate_question_count=sum(q['route']=='candidate_context_research' for q in r['question_routes_before_claim_hold']),held_question_count=sum(q['route']=='hold_context_pending_core' for q in r['routing']['routes']))
        out.append(x)
    return out
def run(a):
    need(a.free_tier_confirmed,'Free tier confirmation required')
    cases=load(a.inputs);need(not CACHE.exists(),'Existing cache')
    key=os.environ['GEMINI_API_KEY'];need(bool(key),'Missing key')
    engine.CACHE=CACHE;engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,'Existing attempts')
    engine.BUDGET[MODEL]=LIMIT
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(rows,stop):
        accepted=sum(r['outcome']=='accepted' for r in rows)
        common={'version':VERSION,'input_sha256':PIN,'model':MODEL,'attempts':dict(engine.ATTEMPTS),'request_ceiling':LIMIT,'stop':stop,'observed':len(rows),'accepted':accepted,'execution_complete':stop=='complete' and len(rows)==LIMIT,'contract_status':'all_accepted' if accepted==LIMIT else 'partial_or_failed','semantic_review_complete':False,'external_searches':0,'background_search_authorized':False,'writer_evidence_authorized':False,'publication_authorized':False}
        engine.atomic_json(out/'combined-research-live-review.json',{**common,'rows':rows})
        engine.atomic_json(Path('writer-combined-research-live-report.json'),{**common,'rows':public_rows(rows)})
    save([],'started')
    rows,stop=execute(cases,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop)
    print('Combined research pilot:',len(rows),'observations;',sum(r['outcome']=='accepted' for r in rows),'contract accepted; stop:',stop,flush=True)
    if stop!='complete' or len(rows)!=LIMIT:raise SystemExit(1)
class Tests(unittest.TestCase):
    def fixture(self):
        t,v=ab.Tests().fixture()
        v['reader_questions']=[{'question_id':'Q1','question':'fixture','importance':'material','kind':'context','coverage':'partial','unit_ids':['S1-P1'],'reason':'fixture'}]
        return t,v
    def response(self,v,finish='STOP'):return {'candidates':[{'finishReason':finish,'content':{'parts':[{'text':json.dumps(v)}]}}]}
    def test_a(self):
        t,v=self.fixture();v.pop('reader_questions');self.assertEqual(evaluate(self.response(v),t,'A')['outcome'],'accepted')
    def test_extension(self):
        t,v=self.fixture();r=evaluate(self.response(v),t,'A_context');self.assertEqual(r['outcome'],'accepted');self.assertFalse(r['routing']['publication_authorized'])
    def test_hold_separate(self):
        t,v=self.fixture();v['claims'][0]['support']='partial';r=evaluate(self.response(v),t,'A_context')
        self.assertEqual(r['question_routes_before_claim_hold'][0]['route'],'candidate_context_research');self.assertEqual(r['routing']['routes'][0]['route'],'hold_context_pending_core')
    def test_base_diagnostic(self):
        t,v=self.fixture();v.pop('reader_questions');r=evaluate(self.response(v),t,'A_context');self.assertEqual(r['outcome'],'invalid_response');self.assertTrue(r['base_contract_accepted'])
    def test_hidden(self):
        t,v=self.fixture();v['reader_questions'][0]['unit_ids']=['HIDDEN'];self.assertEqual(evaluate(self.response(v),t,'A_context')['outcome'],'invalid_response')
    def test_wrapper(self):
        t,v=self.fixture();self.assertEqual(evaluate(self.response([v]),t,'A_context')['original_root'],'singleton_object_list')
    def test_truncated(self):
        t,v=self.fixture();self.assertEqual(evaluate(self.response(v,'MAX_TOKENS'),t,'A_context')['outcome'],'invalid_response')
    def cases(self):
        t,v=self.fixture()
        return [{'event':e,'view':w,'task':{**t,'event':e},'payload_sha256':{a:ref.sha(prep.payload({**t,'event':e},a=='A_context')) for a in ARMS}} for e in ('T03','T04') for w in ('full','reduced')]
    def test_order(self):
        calls=[]
        def req(m,p,n):
            calls.append(n);t,v=self.fixture();v['event']=n.split('_')[0]
            if not n.endswith('A_context'):v.pop('reader_questions')
            return self.response(v)
        rows,stop=execute(self.cases(),req,lambda *a:None,lambda:len(calls))
        self.assertEqual(stop,'complete');self.assertEqual(len(rows),8);self.assertTrue(all(r['outcome']=='accepted' for r in rows))
        self.assertEqual(calls,['T03_full_A','T03_full_A_context','T03_reduced_A_context','T03_reduced_A','T04_full_A_context','T04_full_A','T04_reduced_A','T04_reduced_A_context'])
    def test_ceiling(self):
        self.assertEqual(execute(self.cases(),lambda *a:self.fail('request'),lambda *a:None,lambda:8),([],'request_ceiling'))
    def test_429(self):
        def req(*a):raise HTTPError('https://example.invalid',429,'fixture',{},None)
        rows,stop=execute(self.cases(),req,lambda *a:None,lambda:0);self.assertEqual((len(rows),stop),(1,'http_429'))
    def test_503(self):
        def req(*a):raise HTTPError('https://example.invalid',503,'fixture',{},None)
        rows,stop=execute(self.cases(),req,lambda *a:None,lambda:0);self.assertEqual((len(rows),stop),(8,'complete'))
    def test_public(self):
        t,v=self.fixture();r=evaluate(self.response(v),t,'A_context');p=public_rows([r])[0];self.assertNotIn('decoded',p);self.assertNotIn('validated',p);self.assertEqual(p['question_count'],1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--preflight',action='store_true');p.add_argument('--free-tier-confirmed',action='store_true');p.add_argument('--inputs');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            if a.preflight:load(a.inputs);print('Pinned matched payloads checked')
            else:run(a)
        except SystemExit:raise
        except Exception as e:print('Combined research live failed:',type(e).__name__,flush=True);raise SystemExit(1)
