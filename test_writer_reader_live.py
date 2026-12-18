"""V58.2.25 frozen reader-only pilot; separate offline comparison."""
import argparse,json,os,time,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_writer_reader_isolation as iso
import test_writer_fresh_semantic as prior
import test_writer_fresh_reference as ref
import edit_news_v2 as engine
import test_writer_paired as paired

VERSION='58.2.25'
INPUT_PIN='d908875307ca47a1900adfc47decdef72fd6a758a7b56a76e3fa8dd183c3df72'
PLAN_PIN='70ec15748471630fa3cf1994c3c063100ce48e4cf0678115fbae6572bb2d94aa'
MODEL=prior.MODEL
LIMIT=5
CACHE=Path('.v58_2_25_cache')
need=iso.need
sha=iso.sha
canonical=iso.canonical
payload=iso.payload
def load(a):
    d=ref.load(a.inputs,INPUT_PIN);p=ref.load(a.plan,PLAN_PIN)
    need(d['version']==p['version']=='58.2.24' and d['publication_authorized'] is False and p['future_live_authorized'] is False,'Preparation identity mismatch')
    need(p['future_model']==MODEL and p['future_request_ceiling']==LIMIT and p['future_retry_or_fallback'] is False,'Plan configuration mismatch')
    need(tuple(t['event'] for t in d['tasks'])==prior.CASES and len(d['held'])==11 and sum(len(t['units']) for t in d['tasks'])==101,'Task census mismatch')
    need(len(p['plan'])==5,'Plan census mismatch')
    for t,x in zip(d['tasks'],p['plan']):
        raw=payload(t)
        need(t['event']==x['event'] and sha(raw)==x['reader_only_payload_sha256'] and len(raw)==x['reader_only_payload_bytes'],'Frozen payload mismatch')
        need(json.loads(raw)['generationConfig']==p['future_generation_config'],'Generation config mismatch')
    return d,p
def evaluate(response,t):
    phase='envelope';decoded=None
    try:
        c=response['candidates'][0];need(c.get('finishReason')=='STOP','Incomplete response')
        phase='decode';decoded=json.loads(''.join(x.get('text','') for x in c['content']['parts'] if not x.get('thought')))
        phase='validation';return {'outcome':'accepted','decoded':decoded,'validated':iso.validate(decoded,t)}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {'outcome':'invalid_response','phase':phase,'reason':str(e) if type(e) is ValueError and str(e) in prior.SAFE|{'Invalid reader root'} else type(e).__name__,'decoded':decoded}
def execute(tasks,request,save,attempts):
    rows=[];stop='complete'
    for t in tasks:
        if attempts()>=LIMIT:stop='request_ceiling';break
        raw=payload(t);row={'event':t['event'],'model':MODEL,'payload_sha256':sha(raw),'payload_bytes':len(raw)}
        start=time.monotonic()
        try:
            response=request(MODEL,raw,t['event']+'_reader');row['response']=response
            row.update(paired.response_meta(response))
            row['usage']={k:v for k,v in response.get('usageMetadata',{}).items() if k in ('promptTokenCount','candidatesTokenCount','totalTokenCount','thoughtsTokenCount','cachedContentTokenCount') and type(v) is int}
            row.update(evaluate(response,t))
        except HTTPError as e:
            row.update(outcome='http',status=e.code)
            if e.code!=503:stop='http_'+str(e.code)
        except (URLError,TimeoutError):row['outcome']='transport_failure'
        except Exception as e:row.update(outcome='local_error',error_type=type(e).__name__);stop='local_error'
        finally:
            row['seconds']=round(time.monotonic()-start,2);rows.append(row);save(rows,stop)
        if stop!='complete':break
    return rows,stop
def run(a):
    need(a.free_tier_confirmed,'Owner confirmation required')
    d,p=load(a);tasks=d['tasks']
    need(not CACHE.exists(),'Existing experiment cache')
    engine.CACHE=CACHE;engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,'Nonempty budget')
    key=os.environ['GEMINI_API_KEY'];need(bool(key),'Missing key')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    identity=sha(canonical([VERSION,MODEL,INPUT_PIN,PLAN_PIN,p['plan']]))
    def save(rows,stop):
        common={'version':VERSION,'identity':identity,'input_sha256':INPUT_PIN,'plan_sha256':PLAN_PIN,'attempts':dict(engine.ATTEMPTS),'stop':stop,'request_ceiling':LIMIT,'publication_authorized':False}
        engine.atomic_json(out/'reader-live-review.json',{**common,'tasks':tasks,'held':d['held'],'rows':rows,'writer_evidence_authorized':False})
        engine.atomic_json(Path('writer-reader-live-report.json'),{**common,'rows':[prior.public_row(x) for x in rows]})
    save([],'started')
    rows,stop=execute(tasks,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop);print('Reader-only pilot:',len(rows),'observations; stop:',stop,flush=True)
    if stop!='complete':raise SystemExit(1)
def compare(a,b):
    old=set(a['selected_ids']);new=set(b['selected_ids'])
    return {'added_ids':[x for x in b['selected_ids'] if x not in old],
            'omitted_ids':[x for x in a['selected_ids'] if x not in new],
            'group_hit_delta':b['group_hits']-a['group_hits'],
            'selected_character_delta':b['selected_characters']-a['selected_characters'],
            'semantic_review_required':True}
def audit(a):
    d,p=load(a);reference=ref.load(a.reference,prior.REF_PIN)
    original=prior.load_inputs(a.original);baseline=ref.load(a.baseline,iso.BASELINE_PIN)
    tasks,base,plan=iso.prepare(original,baseline,reference)
    need(canonical(tasks)==canonical(d['tasks']) and canonical(base)==canonical(p['rows']) and canonical(plan)==canonical(p['plan']),'Baseline replay mismatch')
    out=Path(a.output);live=json.loads((out/'reader-live-review.json').read_text())
    need(live['version']==VERSION and live['identity']==sha(canonical([VERSION,MODEL,INPUT_PIN,PLAN_PIN,p['plan']])) and live['publication_authorized'] is False and live['writer_evidence_authorized'] is False and canonical(live['tasks'])==canonical(tasks),'Live identity mismatch')
    need(sum(live['attempts'].values())<=LIMIT,'Request ceiling exceeded')
    by={x['event']:x for x in live['rows']};need(len(by)==len(live['rows']) and set(by)<=set(prior.CASES),'Observation census mismatch')
    refs={x['candidate_id']:x['reference'] for x in reference['rows']}
    rows=[]
    for t,b in zip(tasks,base):
        e=t['event'];x=by.get(e)
        row={'event':e,'baseline_outcome':b['original_outcome'],'baseline':b['reader_measurement'],'outcome':x['outcome'] if x else 'unobserved','reader_only':None,'difference':None,'baseline_usage':b['baseline_usage'],'baseline_seconds':b['baseline_seconds']}
        if x:
            need(x['model']==MODEL and x['payload_sha256']==sha(payload(t)) and x['payload_bytes']==len(payload(t)),'Live payload mismatch')
            row.update(reader_usage=x.get('usage'),reader_seconds=x['seconds'])
            if 'response' in x:
                result=evaluate(x['response'],t);need(all(canonical(x.get(k))==canonical(v) for k,v in result.items()),'Response replay mismatch')
                if result['outcome']=='accepted':
                    row['reader_only']=iso.measure(result['validated']['reader'],t,refs[e])
                    row['difference']=compare(b['reader_measurement'],row['reader_only'])
        rows.append(row)
    engine.atomic_json(out/'reader-comparison.json',{'version':VERSION,'rows':rows,'semantic_review_required':True,'publication_authorized':False})
    print('Reader comparison:',len(rows),'case records; no editorial approval',flush=True)
class Tests(unittest.TestCase):
    def fixture(self):
        t,v,r=iso.Tests().fixture();return iso.isolate(t),v,r
    def test_valid(self):
        t,v,_=self.fixture();self.assertEqual(evaluate({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]},t)['outcome'],'accepted')
    def test_invalid_retained(self):
        t,v,_=self.fixture();v['reader']*=2
        x=evaluate({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]},t);self.assertEqual(x['decoded'],v);self.assertEqual(x['outcome'],'invalid_response')
    def test_incomplete(self):
        t,_,_=self.fixture();self.assertEqual(evaluate({'candidates':[{'finishReason':'MAX_TOKENS'}]},t)['outcome'],'invalid_response')
    def test_no_retry(self):
        t,_,_=self.fixture();calls=[]
        def req(m,p,n):calls.append(n);raise HTTPError('https://example.invalid',503,'fixture',{},None)
        rows,stop=execute([{**t,'event':e} for e in prior.CASES],req,lambda r,s:None,lambda:len(calls));self.assertEqual(len(calls),5);self.assertEqual(stop,'complete')
    def test_quota(self):
        t,_,_=self.fixture();calls=[]
        def req(m,p,n):calls.append(n);raise HTTPError('https://example.invalid',429,'fixture',{},None)
        rows,stop=execute([t,t],req,lambda r,s:None,lambda:len(calls));self.assertEqual(len(calls),1);self.assertEqual(stop,'http_429')
    def test_ceiling(self):
        t,_,_=self.fixture();rows,stop=execute([t],lambda *a:self.fail('request'),lambda r,s:None,lambda:5);self.assertEqual(rows,[]);self.assertEqual(stop,'request_ceiling')
    def test_difference(self):
        t,v,r=self.fixture();old=iso.measure([],t,r);new=iso.measure(v['reader'],t,r);x=compare(old,new);self.assertEqual(x['added_ids'],['U2']);self.assertEqual(x['group_hit_delta'],1)
    def test_public(self):
        self.assertEqual(prior.public_row({'response':{},'decoded':{},'validated':{},'outcome':'accepted'}),{'outcome':'accepted'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--audit',action='store_true');p.add_argument('--inputs');p.add_argument('--plan');p.add_argument('--original');p.add_argument('--baseline');p.add_argument('--reference');p.add_argument('--output');p.add_argument('--free-tier-confirmed',action='store_true');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:audit(a) if a.audit else run(a)
        except SystemExit:raise
        except Exception as e:print('Reader pilot failed:',type(e).__name__,flush=True);raise SystemExit(1)
