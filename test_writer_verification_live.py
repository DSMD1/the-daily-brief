"""V58.2.28 paired claim-only live verification research; no publication authority."""
import argparse,json,os,time,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_writer_verification_preparation as prep
import test_writer_fresh_semantic as prior
import test_writer_fresh_reference as ref
import test_writer_reader_isolation as iso
import test_writer_evidence_integration as integ
import test_writer_paired as paired
import edit_news_v2 as engine

VERSION='58.2.28'
INPUT_PIN='90862e5bac3da68f1ec8914eefa57f4c1a79dcc57ba1694a4583da5f199c57fc'
PLAN_PIN='b4a73519f43b55d70e4df2727e158e33444548f0e44cb40022de5715a92973ce'
AUDIT_PIN='9db5ab588022b5bb3cb0639864dabb348e4ff37ac2659e5d9e46791b3aae3c91'
MODEL=prior.MODEL
LIMIT=10
CACHE=Path('.v58_2_28_cache')
VIEWS=('selected','full_source')
need=prep.need
sha=prep.sha
canonical=prep.canonical
payload=prep.payload

def ordered(pairs):
    # Alternate order to reduce systematic order effects, not randomized replication.
    return [p[v] for i,p in enumerate(pairs) for v in (VIEWS if i%2==0 else VIEWS[::-1])]

def load(a):
    d=ref.load(a.inputs,INPUT_PIN);p=ref.load(a.plan,PLAN_PIN)
    need(d['version']==p['version']=='58.2.27' and d['publication_authorized'] is False and p['live_authorized'] is False,'Preparation identity mismatch')
    need(p['model']==MODEL and p['proposed_request_ceiling']==LIMIT and p['retry_or_fallback'] is False,'Plan configuration mismatch')
    need(len(d['pairs'])==len(p['plans'])==5 and len(d['held'])==11,'Pair census mismatch')
    need(tuple(x['selected']['event'] for x in d['pairs'])==prior.CASES,'Event census mismatch')
    counts=[0,0,0]
    for pair,plan in zip(d['pairs'],p['plans']):
        need(set(pair)==set(VIEWS) and set(plan['views'])==set(VIEWS),'View mismatch')
        s,f=pair['selected'],pair['full_source']
        need(set(f)==set(s)==iso.FIELDS|{'claims','evidence_view','full_unit_count'},'Unexpected task fields')
        base={k:v for k,v in f.items() if k not in ('evidence_view','full_unit_count')}
        body='\n'.join(u['text'] for u in f['units'])
        need(sha(body.encode())==f['body_sha256'],'Body mismatch')
        for i,u in enumerate(f['units'],1):
            need(u['unit_id']==f'U{i}' and body[u['start']:u['end']]==u['text'] and sha(u['text'].encode())==u['text_sha256'],'Unit mismatch')
        need(canonical(f)==canonical(prep.task(base,{u['unit_id'] for u in f['units']},'full_source')),'Full view mismatch')
        need(canonical(s)==canonical(prep.task(base,{u['unit_id'] for u in s['units']},'selected')),'Selected view mismatch')
        counts[0]+=len(s['units']);counts[1]+=len(f['units']);counts[2]+=len(f['claims'])
        for v,t in pair.items():
            raw=payload(t);q=plan['views'][v]
            need(t['event']==plan['event'] and t['evidence_view']==v and sha(raw)==q['payload_sha256'] and len(raw)==q['payload_bytes'],'Frozen payload mismatch')
            need(json.loads(raw)['generationConfig']=={'responseMimeType':'application/json','maxOutputTokens':12000,'temperature':0.2},'Generation config mismatch')
    need(counts==[29,101,17],'Evidence census mismatch')
    return d,p

def evaluate(response,t):
    phase='envelope';decoded=None
    try:
        c=response['candidates'][0];need(c.get('finishReason')=='STOP','Incomplete response')
        phase='decode';decoded=json.loads(''.join(x.get('text','') for x in c['content']['parts'] if not x.get('thought')))
        phase='validation';return {'outcome':'accepted','decoded':decoded,'validated':prep.validate(decoded,t)}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {'outcome':'invalid_response','phase':phase,'reason':str(e) if type(e) is ValueError and str(e) in prior.SAFE|{'Invalid recovery flag'} else type(e).__name__,'decoded':decoded}

def execute(tasks,request,save,attempts):
    rows=[];stop='complete'
    for t in tasks:
        if len(rows)>=LIMIT or attempts()>=LIMIT:stop='request_ceiling';break
        raw=payload(t);v=t['evidence_view'];row={'event':t['event'],'view':v,'model':MODEL,'payload_sha256':sha(raw),'payload_bytes':len(raw)}
        start=time.monotonic()
        try:
            response=request(MODEL,raw,t['event']+'_'+v);row['response']=response
            row.update(paired.response_meta(response))
            row['usage']={k:n for k,n in response.get('usageMetadata',{}).items() if k in ('promptTokenCount','candidatesTokenCount','totalTokenCount','thoughtsTokenCount','cachedContentTokenCount') and type(n) is int}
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

def identity(p):
    return sha(canonical([VERSION,MODEL,INPUT_PIN,PLAN_PIN,p['plans']]))

def run(a):
    need(a.free_tier_confirmed,'Owner confirmation required')
    d,p=load(a);tasks=ordered(d['pairs'])
    need(not CACHE.exists(),'Existing experiment cache')
    engine.CACHE=CACHE;engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,'Nonempty budget')
    key=os.environ['GEMINI_API_KEY'];need(bool(key),'Missing key')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(rows,stop):
        common={'version':VERSION,'identity':identity(p),'input_sha256':INPUT_PIN,'plan_sha256':PLAN_PIN,'attempts':dict(engine.ATTEMPTS),'stop':stop,'request_ceiling':LIMIT,'publication_authorized':False}
        engine.atomic_json(out/'verification-live-review.json',{**common,'tasks':tasks,'held':d['held'],'rows':rows,'writer_evidence_authorized':False})
        engine.atomic_json(Path('writer-verification-live-report.json'),{**common,'rows':[prior.public_row(x) for x in rows]})
    save([],'started')
    rows,stop=execute(tasks,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop);print('Verification live pilot:',len(rows),'observations; stop:',stop,flush=True)
    if stop!='complete':raise SystemExit(1)

def compare(v,t,r):
    by={c['claim_id']:c for c in v['claims']};ids={u['unit_id'] for u in t['units']}
    rows=[]
    for x in r['claims']:
        c=by[x['claim_id']];links=set(c['unit_ids']);limits=set(x['challenge_limit_ids']);cited=set(c['limit_ids']);all_cited=links|cited|set(c['context_ids'])
        rows.append({'claim_id':x['claim_id'],'expected':x['expected'],'actual':c['support'],'status_match':x['expected']==c['support'],
            'false_full_support':x['expected']=='none' and c['support']=='full','positive_not_full':x['expected']=='full' and c['support']!='full',
            'missing_reference_support_links':sorted(set(x['expected_support_ids'])-links),
            'missing_reference_flags':sorted(set(x['reference_flags'])-set(c['qualifications'])),
            'challenge_ids_unavailable':sorted(limits-ids),'available_challenge_ids_cited_as_limit':sorted(limits&cited),
            'available_challenge_ids_cited_anywhere':sorted(limits&all_cited),
            'available_challenge_ids_not_cited':sorted((limits&ids)-all_cited),'needs_full_source':c['needs_full_source']})
    return {'claims':rows,'recovery_requested':v['recovery_requested'],'full_source_review_required':v['full_source_review_required'],
            'semantic_review_required':True,'writer_evidence_authorized':False,'publication_authorized':False}

def audit(a):
    d,p=load(a);r=ref.load(a.reference_audit,AUDIT_PIN)
    need(r['version']=='58.2.27' and r['publication_authorized'] is False and r['reference_sha256']==prior.REF_PIN and r['reader_sha256']==integ.B_PIN and r['baseline_sha256']==iso.BASELINE_PIN,'Reference audit identity mismatch')
    baseline=ref.load(a.baseline,iso.BASELINE_PIN);reader=ref.load(a.reader,integ.B_PIN)
    out=Path(a.output);report=json.loads((out/'verification-live-review.json').read_text())
    tasks=ordered(d['pairs'])
    need(report['version']==VERSION and report['identity']==identity(p) and report['input_sha256']==INPUT_PIN and report['plan_sha256']==PLAN_PIN and report['publication_authorized'] is False and report['writer_evidence_authorized'] is False and canonical(report['tasks'])==canonical(tasks) and canonical(report['held'])==canonical(d['held']),'Live identity mismatch')
    need(sum(report['attempts'].values())<=LIMIT,'Request ceiling exceeded')
    by={(x['event'],x['view']):x for x in report['rows']}
    order=[(t['event'],t['evidence_view']) for t in tasks]
    need(list(by)==order[:len(report['rows'])] and len(by)==len(report['rows']),'Observation census mismatch')
    refs={x['event']:x for x in r['rows']}
    old={x['event']:x for x in baseline['rows']};read={x['event']:x for x in reader['rows']}
    need(set(refs)==set(old)==set(read)==set(prior.CASES),'Reference census mismatch')
    rows=[]
    for pair in d['pairs']:
        e=pair['selected']['event'];rr=refs[e];row={'event':e,'baseline_outcome':old[e]['outcome'],'baseline_claims':rr['baseline_claims'],'baseline_usage':old[e].get('usage'),'baseline_seconds':old[e]['seconds'],'reader_usage':read[e].get('usage'),'reader_seconds':read[e]['seconds'],'views':{}}
        for v,t in pair.items():
            x=by.get((e,v));item={'outcome':x['outcome'] if x else 'unobserved','comparison':None}
            if x:
                need(x['model']==MODEL and x['payload_sha256']==sha(payload(t)) and x['payload_bytes']==len(payload(t)),'Live payload mismatch')
                item.update(usage=x.get('usage'),seconds=x['seconds'])
                if 'response' in x:
                    actual=evaluate(x['response'],t);need(all(canonical(x.get(k))==canonical(y) for k,y in actual.items()),'Response replay mismatch')
                    if actual['outcome']=='accepted':item['comparison']=compare(actual['validated'],t,rr)
            row['views'][v]=item
        rows.append(row)
    engine.atomic_json(out/'verification-comparison.json',{'version':VERSION,'reference_audit_sha256':AUDIT_PIN,'rows':rows,'semantic_review_required':True,'publication_authorized':False})
    print('Verification comparison:',len(rows),'case records; no editorial approval',flush=True)

class Tests(unittest.TestCase):
    def fixture(self):
        t=prep.Tests().fixture();return prep.task(t,{'U1'},'selected'),prep.Tests().response()
    def test_valid(self):
        t,v=self.fixture();x=evaluate({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]},t);self.assertEqual(x['outcome'],'accepted');self.assertFalse(x['validated']['writer_evidence_authorized'])
    def test_invalid(self):
        t,v=self.fixture();v['claims'][0]['limit_ids']=['U2'];x=evaluate({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(v)}]}}]},t);self.assertEqual(x['outcome'],'invalid_response');self.assertEqual(x['decoded'],v)
    def test_incomplete(self):
        t,_=self.fixture();self.assertEqual(evaluate({'candidates':[{'finishReason':'MAX_TOKENS'}]},t)['outcome'],'invalid_response')
    def test_order(self):
        p={'selected':'s','full_source':'f'};self.assertEqual(ordered([p,p]),['s','f','f','s'])
    def test_no_retry(self):
        t,_=self.fixture();calls=[]
        def req(m,p,n):calls.append(n);raise HTTPError('https://example.invalid',503,'fixture',{},None)
        rows,stop=execute([t]*10,req,lambda r,s:None,lambda:len(calls));self.assertEqual(len(calls),10);self.assertEqual(stop,'complete')
    def test_quota(self):
        t,_=self.fixture();calls=[]
        def req(m,p,n):calls.append(n);raise HTTPError('https://example.invalid',429,'fixture',{},None)
        rows,stop=execute([t,t],req,lambda r,s:None,lambda:len(calls));self.assertEqual(len(calls),1);self.assertEqual(stop,'http_429')
    def test_ceiling(self):
        t,_=self.fixture();rows,stop=execute([t],lambda *a:self.fail('request'),lambda r,s:None,lambda:10);self.assertEqual(rows,[]);self.assertEqual(stop,'request_ceiling')
    def test_compare(self):
        t,v=self.fixture();r={'claims':[{'claim_id':'C1','expected':'none','expected_support_ids':[],'challenge_limit_ids':['U1','U2'],'reference_flags':['retain_uncertainty']}]}
        x=compare(prep.validate(v,t),t,r)['claims'][0];self.assertTrue(x['false_full_support']);self.assertEqual(x['challenge_ids_unavailable'],['U2']);self.assertEqual(x['available_challenge_ids_cited_anywhere'],['U1']);self.assertEqual(x['missing_reference_flags'],['retain_uncertainty'])
    def test_public(self):
        self.assertEqual(prior.public_row({'response':{},'decoded':{},'validated':{},'outcome':'accepted'}),{'outcome':'accepted'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--preflight',action='store_true');p.add_argument('--audit',action='store_true');p.add_argument('--free-tier-confirmed',action='store_true')
    for k in ('inputs','plan','reference-audit','baseline','reader','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            if a.preflight:load(a);print('Frozen verification payloads checked: ten')
            elif a.audit:audit(a)
            else:run(a)
        except SystemExit:raise
        except Exception as e:print('Verification live pilot failed:',type(e).__name__,flush=True);raise SystemExit(1)
