"""V58.2.26 offline integration; provenance is not semantic authorization."""
import argparse,json,unittest
from pathlib import Path
import test_writer_reader_isolation as iso
import test_writer_reader_live as live
import test_writer_fresh_semantic as prior
import test_writer_fresh_reference as ref

VERSION='58.2.26'
B_PIN='382d54ecc4ee8d53b2401dc4053da932062aad6ab0c99d93a7c68b3739363f2b'
B_ID='3f6bb21cce44655a4473f3f9baa84d32d1bc2e3ad48e08a9bfd5844de85a4714'
need=iso.need
sha=iso.sha
canonical=iso.canonical

def pre_call_features(t):
    """Observable before any research call; no reference labels or model outputs."""
    units=t['units']
    return {'paragraph_count':len(units),'source_characters':sum(len(u['text']) for u in units),
            'source_count':1}

def integrate(t,a,b):
    # Input t is pinned source; response validation must already have been replayed.
    # Never promote a rejected full response, even if a reader subset looks valid.
    ledger={u['unit_id']:[] for u in t['units']}
    def reader_entries(row,label):
        if row['outcome']!='accepted':return
        for x in row['validated']['reader']:
            ledger[x['unit_id']].append({'origin':label,'kind':'reader','scope':x['scope'],
                                        'qualifications':x['qualifications'],'reason':x['reason']})
    reader_entries(a,'A');reader_entries(b,'B')
    claims=[]
    if a['outcome']=='accepted':
        for c in a['validated']['claims']:
            claims.append(c)
            for uid in c['unit_ids']:
                ledger[uid].append({'origin':'A','kind':'claim_link','claim_id':c['claim_id'],
                                    'support':c['support'],'qualifications':c['qualifications'],'reason':c['reason']})
    selected=[]
    for u in t['units']:
        entries=ledger[u['unit_id']]
        if not entries:continue
        readers=[x for x in entries if x['kind']=='reader']
        scopes=sorted({x['scope'] for x in readers})
        flags=sorted({f for x in entries for f in x['qualifications']})
        variants={tuple(sorted(x['qualifications'])) for x in readers}
        selected.append({'unit':u,'provenance':entries,'reader_scope_labels':scopes,
                         'scope_label_disagreement':len(scopes)>1,
                         'reader_qualification_disagreement':len(variants)>1,
                         'observed_qualification_union':flags,
                         'semantic_review_required':True,'writer_evidence_authorized':False})
    return {'event':t['event'],'body_sha256':t['body_sha256'],'units':selected,
            'claim_assessments':claims,'claim_assessment_status':'structurally_accepted' if a['outcome']=='accepted' else 'held',
            'a_outcome':a['outcome'],'b_outcome':b['outcome'],
            'publication_authorized':False,'writer_evidence_authorized':False}

def measure_ids(t,r,ids):
    # Reuse the prior descriptive group/dependency metric with neutral synthetic
    # reader rows ONLY for measurement, never as evidence or scope judgments.
    rows=[{'unit_id':u['unit_id'],'scope':'same_event','qualifications':[],'reason':'measurement only'}
          for u in t['units'] if u['unit_id'] in ids]
    return iso.measure(rows,t,r)

def audit_case(t,a,b,r):
    a_reader=iso.measure(a['decoded']['reader'],t,r) # diagnostic even if A rejected
    b_reader=iso.measure(b['validated']['reader'],t,r) if b['outcome']=='accepted' else None
    merged=integrate(t,a,b)
    ids={x['unit']['unit_id'] for x in merged['units']}
    c=measure_ids(t,r,ids)
    # Reference annotations only enter here, AFTER selection.
    expected=[{'claim_id':f'C{i}','reference_support':support,
               'reference_units_available_in_B':({f'U{x}' for x in pids}<=set(b_reader['selected_ids'])) if pids and b_reader is not None else None,
               'reference_units_available_in_C':({f'U{x}' for x in pids}<=ids) if pids else None}
              for i,(_,pids,support,_) in enumerate(r['claims'],1)]
    # No reference-dependent context automatically added; missing hints are review items.
    return merged,{'event':t['event'],'pre_call_features':pre_call_features(t),
        'A_reader_diagnostic':a_reader,'A_outcome':a['outcome'],'B_reader':b_reader,
        'B_outcome':b['outcome'],'C_integrated':c,
        'claim_reference_availability':expected,
        'scope_label_disagreements':[x['unit']['unit_id'] for x in merged['units'] if x['scope_label_disagreement']],
        'reader_qualification_disagreements':[x['unit']['unit_id'] for x in merged['units'] if x['reader_qualification_disagreement']],
        'claim_assessment_status':merged['claim_assessment_status'],
        'semantic_review_required':True,'publication_authorized':False}

def run(a):
    d,p=live.load(a)
    original=prior.load_inputs(a.original)
    baseline=ref.load(a.baseline,iso.BASELINE_PIN)
    reference=ref.load(a.reference,prior.REF_PIN)
    tasks,base,plan=iso.prepare(original,baseline,reference)
    need(canonical(tasks)==canonical(d['tasks']) and canonical(base)==canonical(p['rows']) and canonical(plan)==canonical(p['plan']),'Baseline preparation mismatch')
    b=ref.load(a.reader,B_PIN)
    need(b['version']=='58.2.25' and b['identity']==B_ID and b['stop']=='complete' and b['input_sha256']==live.INPUT_PIN and b['plan_sha256']==live.PLAN_PIN,'Reader identity mismatch')
    need(b['publication_authorized'] is False and b['writer_evidence_authorized'] is False and canonical(b['tasks'])==canonical(tasks) and canonical(b['held'])==canonical(d['held']),'Reader source mismatch')
    need(sum(b['attempts'].values())==5 and b['attempts'][prior.MODEL]==5 and tuple(x['event'] for x in b['rows'])==prior.CASES,'Reader census mismatch')
    refs={x['candidate_id']:x['reference'] for x in reference['rows']}
    integrated=[];rows=[]
    for t,x,y in zip(tasks,baseline['rows'],b['rows']):
        need(y['event']==t['event'] and y['model']==prior.MODEL and y['payload_sha256']==sha(live.payload(t)) and y['payload_bytes']==len(live.payload(t)),'Reader payload mismatch')
        actual=live.evaluate(y['response'],t)
        need(all(canonical(y.get(k))==canonical(v) for k,v in actual.items()),'Reader replay mismatch')
        m,row=audit_case(t,x,y,refs[t['event']])
        integrated.append(m);rows.append(row)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    def save(name,data):(out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    save('integrated-evidence.json',{'version':VERSION,'cases':integrated,'held':d['held'],'publication_authorized':False,'writer_evidence_authorized':False})
    # Exploratory threshold sensitivity, NOT a learned or validated adaptive policy.
    # No candidate-specific tuning or reference labels in the trigger.
    sensitivity=[]
    for threshold in (500,1000,2000,4000):
        chosen=[x for x in rows if x['pre_call_features']['source_characters']>=threshold]
        sensitivity.append({'source_character_threshold':threshold,
            'would_request_reader_for':[x['event'] for x in chosen],
            'hypothetical_additional_requests':len(chosen),
            'retrospective_combined_group_hits':sum((x['C_integrated'] if x in chosen else x['A_reader_diagnostic'])['group_hits'] for x in rows),
            'diagnostic_only':True})
    save('integration-review.json',{'version':VERSION,'baseline_sha256':iso.BASELINE_PIN,'reader_sha256':B_PIN,'reference_sha256':prior.REF_PIN,
        'rows':rows,'adaptive_threshold_sensitivity':sensitivity,
        'limitations':['All source cases are single-source, development-seen. Exact ID union is not semantic deduplication or event validation.',
        'Qualification union only preserves reported flags, not complete safeguards. Original reasons are research annotations, not verified facts.',
        'Rejected A response contributes nothing to C; diagnostic A subset is retained for comparison only.',
        'Reference dependency hints are incomplete; reference group intersections do not measure actual writing quality.',
        'Threshold sensitivity is retrospective, not a selected routing policy or cost guarantee. Reader-first verification with reduced evidence is untested.'],
        'gemini_api_requests':0,'publication_authorized':False})
    public={'version':VERSION,'cases':[{'event':x['event'],'a_outcome':x['A_outcome'],'b_outcome':x['B_outcome'],
        'a_group_hits':x['A_reader_diagnostic']['group_hits'],'b_group_hits':x['B_reader']['group_hits'] if x['B_reader'] else None,
        'c_group_hits':x['C_integrated']['group_hits'],'group_total':x['C_integrated']['group_total'],
        'c_unit_count':x['C_integrated']['selected_count'],'c_characters':x['C_integrated']['selected_characters'],
        'claim_assessment_status':x['claim_assessment_status'],'scope_label_disagreements':len(x['scope_label_disagreements']),
        'reader_qualification_disagreements':len(x['reader_qualification_disagreements']),
        'dependency_hints_missing':len(x['C_integrated']['reader_only_missing_dependency_hints'])} for x in rows],
        'held':len(d['held']),'gemini_api_requests':0,'publication_authorized':False}
    save('integration-summary.json',public)
    save('manifest.json',{'version':VERSION,'files':{f.name:{'sha256':sha(f.read_bytes()),'bytes':f.stat().st_size} for f in sorted(out.iterdir())}})
    Path('writer-integration-report.json').write_text(json.dumps(public,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Integration review: five cases; eleven held; zero model calls')

class Tests(unittest.TestCase):
    def fixture(self):
        t,v,r=iso.Tests().fixture();t=iso.isolate(t)
        a={'outcome':'accepted','validated':{'reader':[{'unit_id':'U1','scope':'same_event','qualifications':['retain_attribution'],'reason':'A'}],
            'claims':[{'claim_id':'C1','support':'full','unit_ids':['U1'],'qualifications':['retain_temporal_status'],'reason':'claim'}]}}
        b={'outcome':'accepted','validated':{'reader':[{'unit_id':'U1','scope':'necessary_context','qualifications':[],'reason':'B'},v['reader'][0]]}}
        return t,a,b,r
    def test_union(self):
        t,a,b,_=self.fixture();m=integrate(t,a,b);self.assertEqual([x['unit']['unit_id'] for x in m['units']],['U1','U2']);self.assertEqual(len(m['units'][0]['provenance']),3)
    def test_flags(self):
        t,a,b,_=self.fixture();u=integrate(t,a,b)['units'][0];self.assertEqual(u['observed_qualification_union'],['retain_attribution','retain_temporal_status']);self.assertTrue(u['reader_qualification_disagreement'])
    def test_scope(self):
        t,a,b,_=self.fixture();self.assertTrue(integrate(t,a,b)['units'][0]['scope_label_disagreement'])
    def test_rejected_a(self):
        t,a,b,_=self.fixture();a['outcome']='invalid_response';m=integrate(t,a,b);self.assertEqual(m['claim_assessments'],[]);self.assertEqual(m['claim_assessment_status'],'held');self.assertTrue(all(x['origin']=='B' for u in m['units'] for x in u['provenance']))
    def test_rejected_b(self):
        t,a,b,_=self.fixture();b['outcome']='invalid_response';self.assertEqual([x['unit']['unit_id'] for x in integrate(t,a,b)['units']],['U1'])
    def test_both_rejected(self):
        t,a,b,_=self.fixture();a['outcome']=b['outcome']='invalid_response';self.assertEqual(integrate(t,a,b)['units'],[])
    def test_no_authorization(self):
        t,a,b,_=self.fixture();m=integrate(t,a,b);self.assertFalse(m['publication_authorized']);self.assertFalse(m['writer_evidence_authorized'])
    def test_no_reference_leak(self):
        t,a,b,r=self.fixture();m=integrate(t,a,b);r['groups']=[];self.assertEqual(m,integrate(t,a,b))
    def test_exact_text(self):
        t,a,b,_=self.fixture();self.assertEqual(integrate(t,a,b)['units'][0]['unit'],t['units'][0])
    def test_features(self):
        t,_,_,_=self.fixture();self.assertEqual(pre_call_features(t),{'paragraph_count':2,'source_characters':len('First paragraph.Second paragraph.'),'source_count':1})
    def test_measurement(self):
        t,_,_,r=self.fixture();m=measure_ids(t,r,{'U2'});self.assertEqual(m['group_hits'],1);self.assertEqual(len(m['reader_only_missing_dependency_hints']),1)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--inputs');p.add_argument('--plan');p.add_argument('--original');p.add_argument('--baseline');p.add_argument('--reference');p.add_argument('--reader');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Integration review failed:',type(e).__name__,flush=True);raise SystemExit(1)
