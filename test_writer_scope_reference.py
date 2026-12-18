"""V58.2.16 offline reference contract, not a live model or publication gate.
Manually annotated regression cases are design tests, not model performance."""
import argparse,json,unittest
from pathlib import Path
import test_writer_evidence_relationship as prior
import test_writer_relationship_pilot as pilot
import test_writer_paired as paired
import edit_news_v2 as engine

VERSION='58.2.16'
PIN='d9b67cafa37d308258af1131ec282859c3bfa1b0ba6d2d097436576584b515ee'
need=prior.need
sha=prior.sha
# Frozen reference annotations for this archive ONLY. No inference from
# keyword matches, publisher count, or merely sharing an event.
# (unit, component, scope relation, entailment, source nature)
REFERENCE={
'E032':[('U1','C1.1','same','full','attributed'),('U1','C1.2','same','full','attributed')],
'E064':[('U1','C1.1','same','full','reported'),('U11','C1.2','same','full','reported')],
'E023':[('U2','C1.1','same','full','attributed'),('U11','C1.1','subset','partial','official_statement'),
        ('U3','C2.1','same','partial','qualified'),('U3','C2.2','same','partial','qualified'),
        ('U6','C2.1','same','limit','verification_limit'),('U6','C2.2','same','limit','verification_limit'),
        ('U14','C1.1','different','none','official_statement')],
'E033':[('U1','C1.1','same','partial','attributed'),('U1','C1.3','same','full','attributed'),
        ('U2','C1.2','same','none','qualified')]}
# Coverage groups are independent of claim support. Alternatives inside a
# group are not a claim that every unit expresses exactly the same detail.
COVERAGE={
'E032':{'official_account':['U1'],'attributed_response':['U2'],'response_status':['U3']},
'E064':{'domestic_demand':['U3'],'industry_transition':['U4'],'housing':['U5'],'debt_finance':['U6'],
        'external_opening':['U7'],'livelihood':['U8'],'overall_strategy':['U12'],
        'fiscal_direction':['U13'],'fiscal_measures':['U14'],'monetary_direction':['U16'],
        'monetary_instruments':['U17'],'financial_support':['U18']},
'E023':{'researcher_account':['U2','U24','U29'],'qualified_identity':['U1','U3','U23','U25','U28'],
        'verification_limit':['U6'],'national_confirmation':['U11'],'government_responses':['U14','U27'],
        'scope_qualification':['U15','U16'],'remediation':['U12','U26'],'risk_context':['U19']},
'E033':{'source_account':['U1'],'qualified_details':['U2']}}
SCOPES={'same','subset','different','unknown'}
ENTAILMENTS={'full','partial','none','limit','contradicts'}
NATURES={'reported','attributed','qualified','official_statement','verification_limit','analysis'}

def assess(components,links,selected):
    ids={x['component_id'] for x in components}
    need(len(ids)==len(components),'Duplicate components')
    by={i:[] for i in ids};seen=set()
    for row in links:
        uid,cid,scope,entail,nature=row
        need(uid in selected and cid in ids and (uid,cid) not in seen,'Unknown or duplicate link')
        seen.add((uid,cid))
        need(scope in SCOPES and entail in ENTAILMENTS and nature in NATURES,'Invalid relation')
        # Scope must be established independently; a subset cannot refute a
        # broader existential claim merely by denying one instance.
        need(entail!='contradicts' or scope=='same','Contradiction scope mismatch')
        need(entail!='full' or scope=='same','Full support scope mismatch')
        need(entail not in ('full','partial') or (scope in ('same','subset') and nature not in ('verification_limit','analysis')),'Invalid support')
        need(entail!='limit' or scope in ('same','subset'),'Limit scope mismatch')
        by[cid].append(row)
    out=[]
    for c in components:
        ls=by[c['component_id']]
        kinds={x[3] for x in ls}
        support='full' if 'full' in kinds else 'partial' if 'partial' in kinds else 'none'
        qualification=[]
        if any(x[4] in ('attributed','official_statement') for x in ls if x[3] in ('full','partial')):qualification.append('retain_attribution')
        if any(x[4]=='qualified' for x in ls if x[3] in ('full','partial')) or 'limit' in kinds:qualification.append('retain_uncertainty')
        if 'contradicts' in kinds:qualification.append('conflicting_accounts')
        out.append({**c,'source_entailment':support,'qualification':qualification,
                    'independent_truth_verified':False,'links':ls})
    claims=[]
    for cid in dict.fromkeys(c['claim_id'] for c in components):
        cc=[c for c in out if c['claim_id']==cid]
        statuses={c['source_entailment'] for c in cc}
        status='full' if statuses=={'full'} else 'partial' if statuses&{'full','partial'} else 'none'
        claims.append({'claim_id':cid,'source_entailment':status,
                       'qualification':sorted({q for c in cc for q in c['qualification']}),
                       'components':cc,'independent_truth_verified':False,
                       'writer_evidence_authorized':False})
    return claims

def coverage(event,selected):
    groups=COVERAGE[event]
    return {'represented':[k for k,v in groups.items() if selected.intersection(v)],
            'not_represented':[k for k,v in groups.items() if not selected.intersection(v)],
            'reference_group_count':len(groups),'not_a_quality_score':True}

def replay(path):
    raw=Path(path).read_bytes();need(sha(raw)==PIN,'Archive hash mismatch')
    d=json.loads(raw)
    need(d['version']=='58.2.15' and d['identity']=='c0a385523fce226990835c7f52c4887040c592c5aa1a1474b383c07c007e9173','Archive identity mismatch')
    need(d['stop']=='complete' and sum(d['attempts'].values())==4 and len(d['rows'])==4,'Archive census mismatch')
    need(d['writer_evidence_authorized'] is False and d['publication_authorized'] is False,'Authorization mismatch')
    tasks={t['event']:t for t in d['tasks']};need(set(tasks)==set(REFERENCE),'Task mismatch')
    result=[]
    for row in d['rows']:
        e=row['event'];t=tasks[e]
        raw_payload=pilot.payload(t,row['model'])
        need(sha(raw_payload)==row['payload_sha256'] and len(raw_payload)==row['payload_bytes'],'Payload mismatch')
        need(sha(paired.canonical([pilot.VERSION,row['model'],sha(raw_payload)]))==row['fingerprint'],'Fingerprint mismatch')
        actual=pilot.evaluate(row['response'],t)
        need(actual['outcome']==row['outcome'] and actual['decoded']==row['decoded'],'Replay mismatch')
        if row['outcome']=='accepted':need(actual['validated']==row['validated'],'Validated result mismatch')
        else:need(actual['reason']==row['reason'],'Rejection mismatch')
        units={u['unit_id']:u for u in t['units']}
        for u in units.values():need(sha(u['text'].encode())==u['text_sha256'] and len(u['text'])==u['end']-u['start'],'Unit mismatch')
        selected={s['unit_id'] for s in row['decoded']['selections']}
        need(selected<=set(units),'Unknown selected unit')
        refs=REFERENCE[e]
        need(all(x[0] in units for x in refs),'Unknown reference unit')
        need(all(set(v)<=set(units) for v in COVERAGE[e].values()),'Unknown coverage unit')
        # Human reference interpretation of original selected IDs only.
        # This is explicitly NOT a repair or new model result.
        claims=assess(t['components'],[x for x in refs if x[0] in selected],selected)
        result.append({'event':e,'original_outcome':row['outcome'],'original_claims':row.get('validated',{}).get('claims',[]),
                       'selected_ids':sorted(selected),'reference_claims':claims,
                       'coverage':coverage(e,selected),'annotation_kind':'manual_reference_not_model_output'})
    need(len({x['event'] for x in result})==4,'Duplicate observations')
    return {'version':VERSION,'source_identity':d['identity'],'source_sha256':PIN,'events':result,
            'audit_api_requests':0,'writer_evidence_authorized':False,'publication_authorized':False}

class Tests(unittest.TestCase):
    def setUp(self):
        self.c=[{'claim_id':'C1','component_id':'C1.1','text':'test'}]
    def a(self,scope,entail,nature='attributed'):
        return assess(self.c,[('U1','C1.1',scope,entail,nature)],{'U1'})[0]
    def test_attributed_full(self):
        r=self.a('same','full');self.assertEqual(r['source_entailment'],'full');self.assertIn('retain_attribution',r['qualification']);self.assertFalse(r['independent_truth_verified'])
    def test_qualified_full(self):
        r=self.a('same','full','qualified');self.assertIn('retain_uncertainty',r['qualification'])
    def test_different_not_contradiction(self):
        with self.assertRaises(ValueError):self.a('different','contradicts')
    def test_subset_not_contradiction(self):
        with self.assertRaises(ValueError):self.a('subset','contradicts')
    def test_unknown_not_contradiction(self):
        with self.assertRaises(ValueError):self.a('unknown','contradicts')
    def test_same_conflict(self):
        r=self.a('same','contradicts');self.assertIn('conflicting_accounts',r['qualification'])
    def test_subset_not_full(self):
        with self.assertRaises(ValueError):self.a('subset','full')
    def test_no_support_from_analysis(self):
        with self.assertRaises(ValueError):self.a('same','full','analysis')
    def test_missing_subtype(self):
        self.assertEqual(self.a('same','none','qualified')['source_entailment'],'none')
    def test_limit_not_support(self):
        r=self.a('same','limit','verification_limit');self.assertEqual(r['source_entailment'],'none');self.assertIn('retain_uncertainty',r['qualification'])
    def test_limit_not_erase_entailment(self):
        r=assess(self.c,[('U1','C1.1','same','full','attributed'),('U2','C1.1','same','limit','verification_limit')],{'U1','U2'})[0]
        self.assertEqual(r['source_entailment'],'full');self.assertIn('retain_uncertainty',r['qualification'])
    def test_unknown_unit(self):
        with self.assertRaises(ValueError):assess(self.c,[('U2','C1.1','same','full','reported')],{'U1'})
    def test_missing_component(self):
        c=self.c+[{'claim_id':'C1','component_id':'C1.2','text':'second'}]
        self.assertEqual(assess(c,[('U1','C1.1','same','full','reported')],{'U1'})[0]['source_entailment'],'partial')
    def test_coverage_independent(self):
        r=coverage('E064',{'U1','U11'});self.assertEqual(r['represented'],[]);self.assertEqual(len(r['not_represented']),12)
    def test_coverage_detail(self):
        self.assertEqual(coverage('E064',{'U3','U5'})['represented'],['domestic_demand','housing'])
    def test_no_authorization(self):
        self.assertFalse(self.a('same','full')['writer_evidence_authorized'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--archive');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            r=replay(a.archive);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
            engine.atomic_json(out/'scope-reference-audit.json',r)
            engine.atomic_json(out/'manifest.json',{'version':VERSION,'files':{'scope-reference-audit.json':{'sha256':sha((out/'scope-reference-audit.json').read_bytes()),'bytes':(out/'scope-reference-audit.json').stat().st_size}}})
            engine.atomic_json(Path('writer-scope-reference-report.json'),{'version':VERSION,'source_sha256':PIN,'events':[{k:v for k,v in e.items() if k in ('event','original_outcome','coverage')} for e in r['events']],'audit_api_requests':0,'publication_authorized':False})
            print('Reference replay:',len(r['events']),'events; zero model calls')
        except Exception as e:print('Offline reference replay failed:',type(e).__name__);raise SystemExit(1)
