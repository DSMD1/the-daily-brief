"""V58.3.5b bounded paired background decisions, not search authorization."""
import argparse,json,os,time,unittest
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError,URLError
import edit_news_v2 as engine
import test_writer_multisource_reference as ref
import test_writer_ab_comparison as ab
import test_writer_background_gap as gap
VERSION='58.3.5b'
PIN='fd75572de877a14dddf8b87e491c9ec4a661ce69dde536743414b6cf7fb4508b'
MODEL=ab.MODEL
LIMIT=8
CACHE=Path('.v58_3_5b_cache')
ARMS=('full','reduced')
need=ref.need
sha=ref.sha
def load_inputs(path):
    d=ref.load(path,PIN)
    need(set(d)=={'version','prompt','cases','publication_authorized'} and d['version']==gap.VERSION and d['publication_authorized'] is False,'Input identity')
    need(d['prompt']==gap.PROMPT and [c['event'] for c in d['cases']]==ab.EVENTS,'Prompt or case drift')
    counts=[]
    for c in d['cases']:
        need(set(c)=={'event','full','reduced'},'Case fields')
        a,b=c['full'],c['reduced']
        for t in (a,b):
            need(set(t)=={'event','title','sources','units'} and t['event']==c['event'],'View identity')
            ids={s['source_id'] for s in t['sources']}
            need(all(set(s)=={'source_id','publisher','title','published_at'} and datetime.fromisoformat(s['published_at']).tzinfo is not None for s in t['sources']) and len(ids)==len(t['sources']),'Source metadata')
            need(all(set(u)=={'unit_id','source_id','text'} and u['source_id'] in ids and isinstance(u['text'],str) and u['text'] for u in t['units']),'Evidence fields')
            need(len({u['unit_id'] for u in t['units']})==len(t['units']),'Duplicate unit')
        need(a['title']==b['title'] and a['sources']==b['sources'],'View metadata drift')
        hidden=set(gap.REMOVE[c['event']])
        need(hidden<={u['unit_id'] for u in a['units']} and b['units']==[u for u in a['units'] if u['unit_id'] not in hidden],'View text drift')
        counts.append([len(a['units']),len(b['units'])])
    need(counts==[[31,27],[33,32],[52,48],[28,21]],'View census')
    return d
def cutoff(t):
    return max(datetime.fromisoformat(s['published_at']) for s in t['sources'])
def payload(prompt,t):
    # Identical prompt and field structure; no arm labels, reference questions,
    # withheld identifiers, or expected decisions sent to the model.
    return json.dumps({'contents':[{'parts':[{'text':prompt+'\n資料：\n'+json.dumps(t,ensure_ascii=False)}]}],
        'generationConfig':{'responseMimeType':'application/json','temperature':0.2,'maxOutputTokens':12000}},sort_keys=True).encode()
def evaluate(response,t):
    decoded=None;shape='unknown'
    try:
        c=response['candidates'][0];need(c.get('finishReason')=='STOP','Incomplete response')
        decoded=json.loads(''.join(p.get('text','') for p in c['content']['parts'] if not p.get('thought')))
        v=decoded;shape='object' if isinstance(v,dict) else 'other'
        if isinstance(v,list) and len(v)==1 and isinstance(v[0],dict) and 'event' in v[0]:
            v=v[0];shape='singleton_object_list'
        gap.validate(v,t)
        return {'outcome':'accepted','original_root':shape,'decoded':decoded,'decision':v,'routing':gap.route(v,t,cutoff(t))}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {'outcome':'invalid_response','original_root':shape,'decoded':decoded,'error_type':type(e).__name__}
def execute(d,request,save,attempts):
    rows=[];stop='complete'
    for i,c in enumerate(d['cases']):
        for arm in (ARMS if i%2==0 else ARMS[::-1]):
            if len(rows)>=LIMIT or attempts()>=LIMIT:return rows,'request_ceiling'
            t=c[arm];raw=payload(d['prompt'],t)
            row={'event':c['event'],'arm':arm,'model':MODEL,'payload_sha256':sha(raw),'payload_bytes':len(raw)}
            start=time.monotonic()
            try:
                r=request(MODEL,raw,c['event']+'_'+arm);row['response']=r
                row['usage']={k:v for k,v in r.get('usageMetadata',{}).items() if k in ('promptTokenCount','candidatesTokenCount','totalTokenCount','thoughtsTokenCount','cachedContentTokenCount') and type(v) is int}
                row.update(evaluate(r,t))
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
    return [{**{k:r[k] for k in ('event','arm','outcome','seconds','usage','original_root','status') if k in r},
             **({'decision':r['decision']['decision'],'core_unresolved':r['decision']['core_unresolved'],
                 'selected_count':len(r['decision']['selections']),'route':r['routing']['route']} if r['outcome']=='accepted' else {})} for r in rows]
def run(a):
    need(a.free_tier_confirmed,'Free tier confirmation required')
    d=load_inputs(a.inputs);need(not CACHE.exists(),'Existing cache')
    key=os.environ['GEMINI_API_KEY'];need(bool(key),'Missing key')
    engine.CACHE=CACHE;engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,'Existing attempts');engine.BUDGET[MODEL]=LIMIT
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(rows,stop):
        common={'version':VERSION,'input_sha256':PIN,'model':MODEL,'attempts':dict(engine.ATTEMPTS),'request_ceiling':LIMIT,'stop':stop,'external_searches':0,'background_search_authorized':False,'publication_authorized':False}
        engine.atomic_json(out/'background-gap-live-review.json',{**common,'rows':rows})
        engine.atomic_json(Path('writer-background-gap-live-report.json'),{**common,'rows':public_rows(rows)})
    save([],'started')
    rows,stop=execute(d,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop)
    print('Background gap pilot:',len(rows),'observations; stop:',stop,flush=True)
    if stop!='complete':raise SystemExit(1)
class Tests(unittest.TestCase):
    def task(self):return {'event':'T02','title':'fixture','sources':[{'published_at':'2026-12-16T12:00:00+00:00'}],'units':[{'unit_id':'U1'}]}
    def decision(self):return {'event':'T02','decision':'none','core_unresolved':False,'selections':[],'research_gap':None,'reason':'fixture'}
    def response(self,v,finish='STOP'):return {'candidates':[{'finishReason':finish,'content':{'parts':[{'text':json.dumps(v)}]}}]}
    def test_valid(self):self.assertEqual(evaluate(self.response(self.decision()),self.task())['routing']['route'],'no_external_search')
    def test_wrapper(self):self.assertEqual(evaluate(self.response([self.decision()]),self.task())['outcome'],'accepted')
    def test_wrong_identity(self):
        v=self.decision();v['event']='1';self.assertEqual(evaluate(self.response(v),self.task())['outcome'],'invalid_response')
    def test_truncated(self):self.assertEqual(evaluate(self.response(self.decision(),'MAX_TOKENS'),self.task())['outcome'],'invalid_response')
    def test_missing_unit(self):
        v=self.decision();v.update(decision='available',selections=[{'unit_id':'U2','type':'background','reason':'fixture'}])
        self.assertEqual(evaluate(self.response(v),self.task())['outcome'],'invalid_response')
    def test_payload(self):
        raw=json.loads(payload('prompt',self.task()));t=json.loads(raw['contents'][0]['parts'][0]['text'].split('\n資料：\n')[1]);self.assertEqual(t,self.task())
    def fixture(self):return {'prompt':'prompt','cases':[{'event':'T02','full':self.task(),'reduced':self.task()},{'event':'T03','full':self.task(),'reduced':self.task()}]}
    def test_order(self):
        calls=[]
        def req(m,p,n):calls.append(n);return self.response(self.decision())
        rows,stop=execute(self.fixture(),req,lambda *a:None,lambda:len(calls));self.assertEqual(calls,['T02_full','T02_reduced','T03_reduced','T03_full']);self.assertEqual(stop,'complete')
    def test_ceiling(self):
        rows,stop=execute(self.fixture(),lambda *a:self.fail('request'),lambda *a:None,lambda:8);self.assertEqual(rows,[]);self.assertEqual(stop,'request_ceiling')
    def test_429(self):
        calls=[]
        def req(*a):calls.append(a);raise HTTPError('https://example.invalid',429,'fixture',{},None)
        rows,stop=execute(self.fixture(),req,lambda *a:None,lambda:len(calls));self.assertEqual(len(calls),1);self.assertEqual(stop,'http_429')
    def test_503(self):
        calls=[]
        def req(*a):calls.append(a);raise HTTPError('https://example.invalid',503,'fixture',{},None)
        rows,stop=execute(self.fixture(),req,lambda *a:None,lambda:len(calls));self.assertEqual(len(calls),4);self.assertEqual(stop,'complete')
    def test_private(self):
        row={'event':'T02','arm':'full',**evaluate(self.response(self.decision()),self.task())}
        p=public_rows([row])[0];self.assertEqual(p['decision'],'none');self.assertNotIn('decoded',p);self.assertNotIn('routing',p)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--preflight',action='store_true');p.add_argument('--free-tier-confirmed',action='store_true');p.add_argument('--inputs');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            if a.preflight:load_inputs(a.inputs);print('Pinned background inputs checked')
            else:run(a)
        except SystemExit:raise
        except Exception as e:print('Background pilot failed:',type(e).__name__,flush=True);raise SystemExit(1)
