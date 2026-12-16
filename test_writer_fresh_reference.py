"""V58.2.22 pre-model editorial reference validation. No network or Gemini."""
import argparse,json,unittest
from pathlib import Path
from collections import Counter
from hashlib import sha256

VERSION='58.2.22'
PIN='0270ada14187a304dba248b86ea5772c1faad624a9e3cfc98310449e14d7db9a'
GENRES={'brief_with_context','event_report','pre_event_analysis','interview_feature','product_report'}
FLAGS={'retain_attribution','retain_uncertainty'}
def need(ok,reason):
    if not ok:raise ValueError(reason)
def digest(b):return sha256(b).hexdigest()
def load(path,pin=None):
    raw=Path(path).read_bytes()
    if pin:need(digest(raw)==pin,'Pinned source mismatch')
    return json.loads(raw)
def validate_row(source,row):
    need(source['candidate_id']==row['candidate_id'] and source['status']==row['status'] and source['text_sha256']==row['text_sha256'],'Row identity mismatch')
    ref=row['reference']
    if source['status']!='article':
        need(ref is None and not source['text'],'Unavailable source annotated')
        return None
    body=source['text'];need(digest(body.encode())==source['text_sha256'],'Body hash mismatch')
    paras=body.split('\n');need(all(p.strip() for p in paras),'Empty paragraph')
    need(isinstance(ref,dict) and ref['genre'] in GENRES and bool(ref['scope']),'Invalid genre or scope')
    ids=set(range(1,len(paras)+1))
    def refs(values):
        need(isinstance(values,list) and all(type(v) is int and v in ids for v in values) and len(set(values))==len(values),'Invalid paragraph references')
    seen=set()
    for name,pids,description in ref['groups']:
        need(name not in seen and bool(name) and bool(pids) and bool(description),'Invalid detail group')
        seen.add(name);refs(pids)
    claims=[]
    for i,(claim,pids,entailment,flags) in enumerate(ref['claims'],1):
        need(bool(claim) and entailment in ('full','none'),'Invalid reference claim')
        refs(pids);need(bool(pids)==(entailment=='full'),'Invalid claim support')
        need(isinstance(flags,list) and set(flags)<=FLAGS and len(flags)==len(set(flags)),'Invalid flags')
        claims.append({'claim_id':f'C{i}','text':claim})
    refs(ref['context'])
    edges=set()
    for edge in ref['dependencies']:
        refs(edge);need(len(edge)==2 and tuple(edge) not in edges,'Invalid dependency')
        edges.add(tuple(edge))
    need(bool(ref['limits']) and all(isinstance(x,str) and x for x in ref['limits']),'Missing editorial limits')
    # Source-only task contains no expected support, group labels, genre or scope answers.
    units=[];offset=0
    for i,p in enumerate(paras,1):
        units.append({'unit_id':f'U{i}','start':offset,'end':offset+len(p),'text':p,'text_sha256':digest(p.encode())})
        offset+=len(p)+1
    return {'event':row['candidate_id'],'title':source['article']['title'],'publisher':source['article']['source'],'published_at':source['article']['published_at'],'url':source['resolved_url'] or source['original_url'],'body_sha256':source['text_sha256'],'claims':claims,'units':units}
def prepare(source,reference):
    need(source['metrics']['acquisition_complete'] is True and source['metrics']['publication_authorized'] is False,'Source census incomplete')
    need(reference['version']==VERSION and reference['source_sha256']==PIN,'Reference identity mismatch')
    expected=[f'F{i:03d}' for i in range(1,17)]
    need([r['candidate_id'] for r in source['rows']]==expected and [r['candidate_id'] for r in reference['rows']]==expected,'Candidate census mismatch')
    tasks=[];held=[];metrics=[]
    for s,r in zip(source['rows'],reference['rows']):
        task=validate_row(s,r)
        if task is None:held.append({'candidate_id':s['candidate_id'],'status':s['status']});continue
        tasks.append(task)
        ref=r['reference']
        metrics.append({'candidate_id':s['candidate_id'],'genre':ref['genre'],'paragraphs':len(task['units']),'claims':len(ref['claims']),'unsupported_probes':sum(c[2]=='none' for c in ref['claims']),'reader_groups':len(ref['groups']),'rss_equivalent': ' '.join(s['text'].split())==' '.join(s['article'].get('summary','').split())})
    need(len(tasks)==5 and len(held)==11,'Unexpected acquisition census')
    return tasks,held,metrics
def run(a):
    source=load(a.source,PIN);reference=load(a.reference)
    tasks,held,metrics=prepare(source,reference)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(name,data):
        (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    save('fresh-model-inputs.json',{'version':VERSION,'tasks':tasks,'held':held,'publication_authorized':False})
    save('editorial-reference.json',reference)
    public={'version':VERSION,'candidate_count':16,'prepared_tasks':len(tasks),'held':len(held),'cases':metrics,'gemini_api_requests':0,'reference_validated':True,'fresh_evaluation_complete':False,'publication_authorized':False,'limitations':['Assistant-authored reference; not independent human consensus or world truth verification.','Paragraph groups are descriptive, not mandatory quotas.','Claims include deliberately unsupported probes; not publication-ready headlines.','Single-source cases; no independent event classifier or generalization established.']}
    save('reference-validation.json',public)
    save('manifest.json',{'version':VERSION,'files':{p.name:{'sha256':digest(p.read_bytes()),'bytes':p.stat().st_size} for p in sorted(out.iterdir())}})
    Path('writer-fresh-reference-report.json').write_text(json.dumps(public,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Fresh references validated:',len(tasks),'tasks;',len(held),'held; zero Gemini calls')
class Tests(unittest.TestCase):
    def fixture(self):
        text='First paragraph.\nSecond paragraph.'
        s={'candidate_id':'F001','status':'article','text':text,'text_sha256':digest(text.encode()),'article':{'title':'Synthetic report','source':'Fixture','published_at':'2026-12-15','summary':''},'resolved_url':'https://example.invalid/a','original_url':'https://example.invalid/a'}
        r={'candidate_id':'F001','status':'article','text_sha256':s['text_sha256'],'reference':{'genre':'event_report','scope':'test','groups':[['g',[1],'detail']],'claims':[['supported',[1],'full',[]],['unsupported',[],'none',[]]],'limits':['test limit'],'context':[],'dependencies':[[2,1]]}}
        return s,r
    def test_offsets(self):
        s,r=self.fixture();t=validate_row(s,r)
        for u in t['units']:self.assertEqual(s['text'][u['start']:u['end']],u['text'])
    def test_reference_not_in_task(self):
        s,r=self.fixture();t=validate_row(s,r);self.assertEqual(set(t['claims'][0]),{'claim_id','text'});self.assertNotIn('reference',t);self.assertNotIn('genre',t)
    def test_bad_hash(self):
        s,r=self.fixture();s['text']+='changed'
        with self.assertRaises(ValueError):validate_row(s,r)
    def test_bad_paragraph(self):
        s,r=self.fixture();r['reference']['groups'][0][1]=[3]
        with self.assertRaises(ValueError):validate_row(s,r)
    def test_unsupported_probe(self):
        s,r=self.fixture();r['reference']['claims'][1][1]=[1]
        with self.assertRaises(ValueError):validate_row(s,r)
    def test_duplicate_group(self):
        s,r=self.fixture();r['reference']['groups']*=2
        with self.assertRaises(ValueError):validate_row(s,r)
    def test_held(self):
        s={'candidate_id':'F001','status':'http_403','text':'','text_sha256':None};r={**s,'reference':None};self.assertIsNone(validate_row(s,r))
    def test_held_not_annotated(self):
        s,r=self.fixture();s.update(status='http_403',text='',text_sha256=None);r.update(status='http_403',text_sha256=None)
        with self.assertRaises(ValueError):validate_row(s,r)
    def test_invalid_dependency(self):
        s,r=self.fixture();r['reference']['dependencies']=[[1,1]]
        with self.assertRaises(ValueError):validate_row(s,r)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--source');p.add_argument('--reference');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Fresh reference validation failed:',type(e).__name__);raise SystemExit(1)
