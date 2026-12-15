"""V58.2.20 offline boundary stress tests and fresh RSS acquisition.
An explicit independently reviewed scope ledger is an input, not an automatic classifier.
No Gemini calls, no Writer or publication authorization."""
import argparse,hashlib,json,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from collections import Counter
import test_writer_compact_live_pilot as pilot
import test_writer_scope_reference as reference
import test_writer_paired as paired

VERSION='58.2.20'
PIN='e7e6779fc19cc24e55b5096ffcb082111e38a06c78953d0c48f74de9a0938861'
need=paired.need
sha=paired.sha
canonical=paired.canonical
# Human reviewed regression ledger, specific to pinned archive. Not a classifier
# and never injected into a fresh model input as expected answers.
FROZEN_SCOPE={'E032':{'U1':'same_event','U2':'same_event','U3':'same_event',
                      'U4':'other_event','U5':'other_event','U6':'other_event'}}
# Synthetic examples distinguish event scope from proposition scope.
# References are author-supplied; passing them cannot establish model accuracy.
STRESS=[
 {'case':'same_day_different_event','event':'A','units':[('1','same_event'),('2','other_event')],'selected':['1','2'],'expected':['2']},
 {'case':'relevant_history','event':'A','units':[('1','same_event'),('2','necessary_context')],'selected':['1','2'],'expected':[]},
 {'case':'ambiguous_followup','event':'A','units':[('1','same_event'),('2','unresolved')],'selected':['1','2'],'expected':['2']},
 {'case':'unreviewed_unit','event':'A','units':[('1','same_event')],'selected':['1','2'],'expected':['2']},
 {'case':'legitimate_detail','event':'A','units':[('1','same_event'),('2','same_event')],'selected':['2'],'expected':[]}
]
def boundary_gate(event,ledger,selected):
    """Prototype gate with external human-reviewed metadata. No auto repair."""
    need(isinstance(event,str) and bool(event),'Invalid event')
    need(isinstance(selected,list) and all(isinstance(x,str) for x in selected) and len(selected)==len(set(selected)),'Invalid selection')
    need(all(v in ('same_event','necessary_context','other_event','unresolved') for v in ledger.values()),'Invalid ledger')
    blocked=[x for x in selected if ledger.get(x) not in ('same_event','necessary_context')]
    return {'event':event,'blocked':blocked,'eligible_for_further_review':[x for x in selected if x not in blocked],
            'boundary_pass':not blocked,'publication_authorized':False}

def same_json(a,b):
    # JSON archives serialize Python tuples as arrays. Compare the exact
    # canonical JSON content, not transient Python container types.
    return canonical(a)==canonical(b)

def historical(path):
    raw=Path(path).read_bytes();need(sha(raw)==PIN,'Archive hash mismatch')
    d=json.loads(raw)
    need(d['version']=='58.2.19' and d['identity']=='5e65096e4fd837c29a50a138a75cc820babaa2e66dc434d271f835a1171a558d','Archive identity mismatch')
    need(d['stop']=='complete' and sum(d['attempts'].values())==4 and len(d['rows'])==4,'Archive census mismatch')
    need(sha(canonical(d['tasks']))==d['task_sha256'],'Task hash mismatch')
    need(d['publication_authorized'] is False and d['writer_evidence_authorized'] is False,'Authorization mismatch')
    tasks={t['event']:t for t in d['tasks']};need(set(tasks)==set(pilot.CASES),'Task mismatch')
    out=[]
    for row in d['rows']:
        e=row['event'];t=tasks[e];payload=pilot.payload(t,row['model'])
        need(sha(payload)==row['payload_sha256'] and len(payload)==row['payload_bytes'],'Payload mismatch')
        need(sha(canonical([pilot.VERSION,row['model'],sha(payload)]))==row['fingerprint'],'Fingerprint mismatch')
        actual=pilot.evaluate(row['response'],t)
        need(actual['outcome']==row['outcome'] and actual['decoded']==row['decoded'],'Replay mismatch')
        if row['outcome']=='accepted':need(same_json(actual['validated'],row['validated']),'Validated mismatch')
        else:need(actual['reason']==row['reason'],'Rejected mismatch')
        ids=[u['unit_id'] for u in row['decoded']['units']]
        universe={u['unit_id'] for u in t['units']}
        need(set(ids)<=universe,'Unknown unit')
        for u in t['units']:need(sha(u['text'].encode())==u['text_sha256'] and len(u['text'])==u['end']-u['start'],'Unit mismatch')
        result={'event':e,'original_outcome':row['outcome'],'selected_ids':ids,'reference_scope_gate':None}
        if e in FROZEN_SCOPE:
            need(set(FROZEN_SCOPE[e])==universe,'Ledger census mismatch')
            result['reference_scope_gate']=boundary_gate(e,FROZEN_SCOPE[e],ids)
        # No invented independent annotations for unreviewed units.
        out.append(result)
    need(len({x['event'] for x in out})==4,'Duplicate observation')
    return out

def sample(snapshot):
    """Predeclared category-stratified sample using stable URL hashes.
    No model outputs, source content quality, or semantic labels used for choice.
    This is a candidate census, not an event census or full-text evaluation."""
    need(isinstance(snapshot,dict) and isinstance(snapshot.get('articles'),list) and snapshot['articles'],'Empty snapshot')
    at=datetime.fromisoformat(snapshot['collected_at'])
    need(at.tzinfo is not None,'Missing collection timezone')
    categories={};seen=set()
    for a in snapshot['articles']:
        for k in ('category','source','title','url','published_at','summary'):
            need(isinstance(a.get(k),str),'Invalid article')
        need(a['url'].startswith(('https://','http://')) and a['url'] not in seen,'Invalid or duplicate URL')
        seen.add(a['url'])
        pub=datetime.fromisoformat(a['published_at'])
        need(pub.tzinfo is not None and at-timedelta(hours=36)<=pub<=at+timedelta(hours=1),'Invalid collection window')
        key=sha(a['url'].encode())
        categories.setdefault(a['category'],[]).append((key,a))
    # One candidate per primary category, up to two if more than one
    # distinct publisher is available; no substitutes after seeing content.
    rows=[]
    for cat,group in sorted(categories.items()):
        group.sort(key=lambda x:x[0])
        first=group[0];chosen=[first]
        other=next((x for x in group[1:] if x[1]['source']!=first[1]['source']),None)
        if other:chosen.append(other)
        for key,a in chosen:rows.append({'candidate_id':f'F{len(rows)+1:03d}','url_sha256':key,'article':a})
    return {'collected_at':snapshot['collected_at'],'article_count':len(seen),
            'category_counts':{k:len(v) for k,v in sorted(categories.items())},
            'candidates':rows,'selection_rule':'primary category; lowest URL SHA256; second lowest from distinct publisher if available',
            'full_text_acquired':False,'fresh_evaluation_complete':False}

class Tests(unittest.TestCase):
    def test_stress(self):
        for c in STRESS:
            with self.subTest(case=c['case']):
                self.assertEqual(boundary_gate(c['event'],dict(c['units']),c['selected'])['blocked'],c['expected'])
    def test_no_authority(self):
        self.assertFalse(boundary_gate('A',{'1':'same_event'},['1'])['publication_authorized'])
    def test_duplicate(self):
        with self.assertRaises(ValueError):boundary_gate('A',{'1':'same_event'},['1','1'])
    def test_unknown_scope(self):
        with self.assertRaises(ValueError):boundary_gate('A',{'1':'verified_truth'},['1'])
    def test_different_proposition(self):
        c=[{'claim_id':'C1','component_id':'C1.1','text':'claim'}]
        with self.assertRaises(ValueError):reference.assess(c,[('U1','C1.1','different','contradicts','official_statement')],{'U1'})
    def test_unsupported_specificity(self):
        c=[{'claim_id':'C1','component_id':'C1.1','text':'specific claim'}]
        self.assertEqual(reference.assess(c,[('U1','C1.1','same','none','qualified')],{'U1'})[0]['source_entailment'],'none')
    def fixture(self):
        def a(url,source,cat):
            return {'category':cat,'source':source,'title':'Synthetic title','url':'https://example.invalid/'+url,'published_at':'2026-12-15T10:00:00+00:00','summary':''}
        return {'collected_at':'2026-12-15T12:00:00+00:00','articles':[a('1','P','A'),a('2','P','A'),a('3','Q','A'),a('4','R','B')]}
    def test_sample_deterministic(self):
        d=self.fixture();x=sample(d);d['articles'].reverse();self.assertEqual(x,sample(d))
    def test_sample_diversity(self):
        x=sample(self.fixture());self.assertEqual(len(x['candidates']),3);self.assertEqual(len({c['article']['source'] for c in x['candidates'] if c['article']['category']=='A'}),2)
    def test_sample_duplicate(self):
        d=self.fixture();d['articles'].append(d['articles'][0])
        with self.assertRaises(ValueError):sample(d)
    def test_sample_old(self):
        d=self.fixture();d['articles'][0]['published_at']='2026-12-01T10:00:00+00:00'
        with self.assertRaises(ValueError):sample(d)
    def test_json_roundtrip_equivalence(self):
        a={'links':[('U1','C1.1','same','full','attributed')]}
        self.assertTrue(same_json(a,json.loads(json.dumps(a))))
    def test_json_semantic_change_rejected(self):
        self.assertFalse(same_json({'links':[('U1','C1.1','same','full','attributed')]},{'links':[['U1','C1.1','same','partial','attributed']]}))
        self.assertFalse(same_json({'ids':['U1','U2']},{'ids':['U2','U1']}))
    def test_safe_diagnostics(self):
        self.assertEqual(safe_failure(ValueError('Task hash mismatch')),'Task hash mismatch')
        self.assertEqual(safe_failure(ValueError('private source data')),'ValueError')
    def test_not_evaluation(self):
        self.assertFalse(sample(self.fixture())['fresh_evaluation_complete'])

def safe_failure(e):
    allowed={'Archive hash mismatch','Archive identity mismatch','Archive census mismatch','Task hash mismatch','Authorization mismatch','Task mismatch','Payload mismatch','Fingerprint mismatch','Replay mismatch','Validated mismatch','Rejected mismatch','Unknown unit','Unit mismatch','Ledger census mismatch','Duplicate observation','Empty snapshot','Missing collection timezone','Invalid article','Invalid or duplicate URL','Invalid collection window','Invalid selection','Invalid ledger','Invalid event'}
    return str(e) if type(e) is ValueError and str(e) in allowed else type(e).__name__

def run(a):
    try:
        old=historical(a.archive)
    except Exception as e:
        print('Historical verification failed:',safe_failure(e),flush=True);raise
    print('Historical verification passed:',len(old),'observations',flush=True)
    raw=Path(a.snapshot).read_bytes()
    try:
        fresh=sample(json.loads(raw))
    except Exception as e:
        print('Fresh sample verification failed:',safe_failure(e),flush=True);raise
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    (out/'raw-news.json').write_bytes(raw)
    report={'version':VERSION,'historical':old,'synthetic_stress':[
        {'case':c['case'],'result':boundary_gate(c['event'],dict(c['units']),c['selected'])} for c in STRESS],
        'fresh':fresh,'snapshot_sha256':sha(raw),'audit_api_requests':0,'publication_authorized':False}
    (out/'research-checkpoint.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={'version':VERSION,'files':{p.name:{'sha256':sha(p.read_bytes()),'bytes':p.stat().st_size} for p in sorted(out.iterdir())}}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    public={'version':VERSION,'historical_cases':len(old),'synthetic_cases':len(STRESS),'article_count':fresh['article_count'],
            'category_counts':fresh['category_counts'],'candidate_count':len(fresh['candidates']),
            'collected_at':fresh['collected_at'],'snapshot_sha256':sha(raw),'audit_api_requests':0,
            'fresh_evaluation_complete':False,'publication_authorized':False}
    Path('writer-research-checkpoint-report.json').write_text(json.dumps(public,indent=2),encoding='utf-8')
    print('Research checkpoint: four historical observations, five synthetic cases; fresh snapshot acquired; zero model calls')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--archive');p.add_argument('--snapshot');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Research checkpoint failed:',type(e).__name__);raise SystemExit(1)
