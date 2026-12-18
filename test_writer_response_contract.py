"""V58.2.29 offline response contract audit; never promotes historical results."""
import argparse,json,unittest
from pathlib import Path
from copy import deepcopy
import test_writer_verification_live as live
import test_writer_verification_preparation as prep
import test_writer_fresh_reference as ref
import test_writer_fresh_semantic as prior

VERSION='58.2.29'
PIN='36c6aa454d8d775383c4248e2bc7ac473819f4a12bdebb2bc1d0d669b3ff22c1'
ID='21e7856326ddc19d229ad21a517bcd69248041d4145e544462227c6a2701e61b'
need=prep.need
sha=prep.sha
canonical=prep.canonical

def inspect(decoded,t):
    """Only exact wrapper removal is an identity-bearing candidate.
    Bare claim rows are bound to the archived request for diagnostics only.
    Neither category authorizes evidence or changes the historical outcome.
    """
    shape='unsupported';candidate=None;identity_present=False
    if isinstance(decoded,dict):
        shape='object';candidate=decoded;identity_present=True
    elif isinstance(decoded,list) and len(decoded)==1 and isinstance(decoded[0],dict) and set(decoded[0])=={'event','claims'}:
        shape='single_object_list';candidate=decoded[0];identity_present=True
    elif isinstance(decoded,list) and decoded and all(isinstance(x,dict) and set(x)=={'claim_id','support','unit_ids','limit_ids','context_ids','qualifications','needs_full_source','reason'} for x in decoded):
        shape='bare_claim_rows';candidate={'event':t['event'],'claims':decoded}
    base={'shape':shape,'model_event_present':identity_present,'candidate_valid':False,
          'identity_bearing_candidate':False,'request_bound_diagnostic_only':shape=='bare_claim_rows',
          'historical_output_repaired':False,'writer_evidence_authorized':False,'publication_authorized':False}
    if candidate is None:return {**base,'reason':'Unsupported response shape'}
    try:
        validated=prep.validate(candidate,t)
    except (ValueError,KeyError,TypeError,AttributeError) as e:
        return {**base,'reason':str(e) if type(e) is ValueError and str(e) in prior.SAFE|{'Invalid recovery flag'} else type(e).__name__}
    # No values or rows changed. In bare rows, the event is request metadata,
    # explicitly NOT evidence of model identity.
    need(canonical(validated['claims'])==canonical(candidate['claims']),'Claim mutation')
    return {**base,'candidate_valid':True,'identity_bearing_candidate':identity_present,
            'diagnostic_claims':deepcopy(validated['claims']),
            'recovery_requested':validated['recovery_requested'],
            'full_source_review_required':validated['full_source_review_required']}

def audit_one(t,row,r):
    need(row['event']==t['event'] and row['view']==t['evidence_view'] and row['model']==live.MODEL,'Row identity mismatch')
    raw=live.payload(t)
    need(row['payload_sha256']==sha(raw) and row['payload_bytes']==len(raw),'Payload mismatch')
    actual=live.evaluate(row['response'],t)
    need(all(canonical(row.get(k))==canonical(v) for k,v in actual.items()),'Original response replay mismatch')
    need(row['response']['candidates'][0].get('finishReason')=='STOP','Incomplete response')
    before=canonical(row['decoded']);x=inspect(row['decoded'],t)
    need(canonical(row['decoded'])==before,'Original response mutated')
    item={'event':t['event'],'view':t['evidence_view'],'original_outcome':row['outcome'],'original_reason':row.get('reason'),
          'usage':row['usage'],'seconds':row['seconds'],**x}
    if x['candidate_valid']:
        v={'claims':x['diagnostic_claims'],'recovery_requested':x['recovery_requested'],'full_source_review_required':x['full_source_review_required']}
        item['diagnostic_comparison']=live.compare(v,t,r)
        item['context_ids_count']=sum(len(c['context_ids']) for c in v['claims'])
        item['diagnostic_only']=True
    return item

def run(a):
    d,p=live.load(a)
    archive=ref.load(a.archive,PIN);r=ref.load(a.reference_audit,live.AUDIT_PIN)
    tasks=live.ordered(d['pairs'])
    need(archive['version']=='58.2.28' and archive['identity']==ID==live.identity(p) and archive['input_sha256']==live.INPUT_PIN and archive['plan_sha256']==live.PLAN_PIN,'Archive identity mismatch')
    need(archive['stop']=='complete' and archive['request_ceiling']==10 and archive['attempts'][live.MODEL]==10 and sum(archive['attempts'].values())==10 and len(archive['rows'])==10,'Archive census mismatch')
    need(archive['publication_authorized'] is False and archive['writer_evidence_authorized'] is False and canonical(archive['tasks'])==canonical(tasks) and canonical(archive['held'])==canonical(d['held']),'Archive source mismatch')
    need(r['version']=='58.2.27' and r['publication_authorized'] is False and r['reference_sha256']==prior.REF_PIN,'Reference audit identity mismatch')
    refs={x['event']:x for x in r['rows']}
    need(set(refs)==set(prior.CASES) and len(r['rows'])==5,'Reference census mismatch')
    rows=[audit_one(t,x,refs[t['event']]) for t,x in zip(tasks,archive['rows'])]
    need(sum(x['original_outcome']=='accepted' for x in rows)==4,'Original outcome census mismatch')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(n,v):(out/n).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
    save('response-contract-review.json',{'version':VERSION,'archive_sha256':PIN,'archive_identity':ID,'reference_audit_sha256':live.AUDIT_PIN,'rows':rows,'gemini_api_requests':0,'historical_results_promoted':False,'publication_authorized':False})
    public={'version':VERSION,'rows':[{k:x.get(k) for k in ('event','view','original_outcome','shape','model_event_present','candidate_valid','identity_bearing_candidate','request_bound_diagnostic_only','context_ids_count')}|{'diagnostic_status_matches':sum(c['status_match'] for c in x.get('diagnostic_comparison',{}).get('claims',[])),
        'diagnostic_claim_count':len(x.get('diagnostic_claims',[])),
        'missing_reference_flags':sum(len(c['missing_reference_flags']) for c in x.get('diagnostic_comparison',{}).get('claims',[])),
        'diagnostic_recovery_requested':x.get('recovery_requested')} for x in rows],
        'original_accepted':sum(x['original_outcome']=='accepted' for x in rows),
        'identity_bearing_candidates':sum(x['identity_bearing_candidate'] for x in rows),
        'request_bound_diagnostics_valid':sum(x['candidate_valid'] and x['request_bound_diagnostic_only'] for x in rows),
        'gemini_api_requests':0,'historical_results_promoted':False,'publication_authorized':False}
    save('response-contract-summary.json',public)
    save('manifest.json',{'version':VERSION,'files':{f.name:{'sha256':sha(f.read_bytes()),'bytes':f.stat().st_size} for f in sorted(out.iterdir())}})
    Path('writer-response-contract-report.json').write_text(json.dumps(public,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Response contract review: ten historical observations; zero model calls')

class Tests(unittest.TestCase):
    def fixture(self):
        return live.Tests().fixture()
    def test_object(self):
        t,v=self.fixture();x=inspect(v,t);self.assertTrue(x['identity_bearing_candidate'])
    def test_wrapper(self):
        t,v=self.fixture();x=inspect([v],t);self.assertTrue(x['identity_bearing_candidate']);self.assertEqual(x['diagnostic_claims'],v['claims'])
    def test_wrong_event(self):
        t,v=self.fixture();v['event']='F999';self.assertFalse(inspect([v],t)['candidate_valid'])
    def test_bare(self):
        t,v=self.fixture();x=inspect(v['claims'],t);self.assertTrue(x['candidate_valid']);self.assertTrue(x['request_bound_diagnostic_only']);self.assertFalse(x['identity_bearing_candidate']);self.assertFalse(x['model_event_present'])
    def test_duplicate(self):
        t,v=self.fixture();v['claims']*=2;self.assertFalse(inspect(v['claims'],t)['candidate_valid'])
    def test_missing(self):
        t,v=self.fixture();v['claims']=[];self.assertFalse(inspect([v],t)['candidate_valid'])
    def test_hidden(self):
        t,v=self.fixture();v['claims'][0]['context_ids']=['U2'];self.assertFalse(inspect([v],t)['candidate_valid'])
    def test_unknown_claim(self):
        t,v=self.fixture();v['claims'][0]['claim_id']='C9';self.assertFalse(inspect(v['claims'],t)['candidate_valid'])
    def test_bad_flag(self):
        t,v=self.fixture();v['claims'][0]['needs_full_source']=1;self.assertFalse(inspect([v],t)['candidate_valid'])
    def test_extra_key(self):
        t,v=self.fixture();v['extra']=1;self.assertFalse(inspect([v],t)['candidate_valid'])
    def test_multiple_objects(self):
        t,v=self.fixture();self.assertFalse(inspect([v,v],t)['candidate_valid'])
    def test_empty(self):
        t,v=self.fixture();self.assertFalse(inspect([],t)['candidate_valid'])
    def test_no_mutation(self):
        t,v=self.fixture();before=canonical(v);x=inspect([v],t);self.assertEqual(before,canonical(v));self.assertFalse(x['historical_output_repaired'])
    def test_no_authority(self):
        t,v=self.fixture()
        for raw in (v,[v],v['claims']):
            x=inspect(raw,t);self.assertFalse(x['writer_evidence_authorized']);self.assertFalse(x['publication_authorized'])
    def test_no_semantic_repair(self):
        t,v=self.fixture();v['claims'][0]['support']='partial';v['claims'][0]['qualifications']=[];x=inspect([v],t);self.assertEqual(x['diagnostic_claims'],v['claims'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','plan','archive','reference-audit','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Response contract review failed:',type(e).__name__,flush=True);raise SystemExit(1)
