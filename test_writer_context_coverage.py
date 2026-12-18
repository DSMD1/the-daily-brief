"""V58.3.5d: manual reader-question coverage reference and contract prototype.
No automatic semantic assessment, model calls, search or publication.
"""
import argparse,json,unittest
from pathlib import Path
import edit_news_v2 as engine
import test_writer_ab_comparison as ab
import test_writer_background_gap_live as gap
import source_department as source
VERSION='58.3.5d'
need=gap.need
# Questions and relevance judgments are manually authored, independent of
# the arm. Answer groups contain alternative sets of sufficient references
# for each component, NOT automatic entailment or exhaustive alternatives.
QUESTIONS={
'T03':[
 ('Q1','How large is the exchange relative to earlier exchanges?','optional','context',[[['S1-P3']]]),
 ('Q2','How many people were exchanged so far and what is the announced total?','material','current_details',[[['S1-P2']],[['S1-P5']]]),
 ('Q3','Will the planned ceasefires actually produce lasting peace?','material','future',[]),
 ('Q4','What is the recent diplomatic setting of the envoys’ involvement?','optional','context',[[['S1-P12']]])],
'T04':[
 ('Q1','Who must pay under the current rules and who would pay under the proposal?','material','context',[[['S1-P10'],['S2-P2']],[['S1-P1','S1-P3'],['S2-P1']]]),
 ('Q2','How does the proposed charge compare with the current amount, and when could it apply?','material','current_details',[[['S1-P2'],['S2-P1']],[['S1-P3'],['S2-P1']]]),
 ('Q3','What institutional framework explains the proposed implementation year?','optional','context',[[['S1-P14','S1-P15']]]),
 ('Q4','Will non-payment actually be criminalised under the new system?','material','future',[]),
 ('Q5','What financial pressures are reported for the BBC?','optional','context',[[['S1-P20']]])]}
KINDS={'context','analysis','current_details','future'}
STATUSES={'full','partial','none'}
def reference(event,t,full):
    ids={u['unit_id'] for u in t['units']};universe={u['unit_id'] for u in full['units']}
    rows=[]
    for q,text,importance,kind,groups in QUESTIONS[event]:
        need(all(set(a)<=universe for g in groups for a in g),'Unknown reference unit')
        hits=[next((a for a in g if set(a)<=ids),[]) for g in groups]
        coverage='full' if hits and all(hits) else 'partial' if any(hits) else 'none'
        rows.append({'question_id':q,'question':text,'importance':importance,'kind':kind,
                     'coverage':coverage,'unit_ids':sorted({u for h in hits for u in h}),
                     'reason':'Manual reference coverage against predefined answer components; not independent truth.'})
    return rows
def validate(rows,t):
    need(isinstance(rows,list),'Question rows')
    ids={u['unit_id'] for u in t['units']};seen=set()
    for r in rows:
        need(isinstance(r,dict) and set(r)=={'question_id','question','importance','kind','coverage','unit_ids','reason'},'Question fields')
        q=r['question_id'];need(isinstance(q,str) and q and q not in seen,'Question identity');seen.add(q)
        need(all(isinstance(r[k],str) and 0<len(r[k].strip())<=600 for k in ('question','reason')),'Question rationale')
        need(r['importance'] in ('material','optional') and r['kind'] in KINDS and r['coverage'] in STATUSES,'Question state')
        links=r['unit_ids'];need(isinstance(links,list) and all(isinstance(u,str) and u in ids for u in links) and len(links)==len(set(links)),'Question links')
        need(bool(links)==(r['coverage']!='none'),'Coverage links mismatch')
    return rows
def route(rows,t,core_unresolved=False):
    validate(rows,t);need(type(core_unresolved) is bool,'Core flag')
    out=[]
    for r in rows:
        if r['kind']=='future':action='watch_unresolved'
        elif r['coverage']=='full':action='existing_answer'
        elif r['importance']=='optional':action='optional_no_search'
        elif r['kind']=='current_details':action='core_or_current_detail_review'
        elif core_unresolved:action='hold_context_pending_core'
        else:action='candidate_context_research'
        out.append({'question_id':r['question_id'],'route':action,'source_gap':r['kind'] if action=='candidate_context_research' else None,
                    'semantic_review_required':True,'search_authorized':False,'writer_evidence_authorized':False})
    return out
def combined_validate(v,t,core_unresolved=False):
    # Proposed additive extension of A; no model execution or production adoption.
    need(isinstance(v,dict) and set(v)=={'event','reader','claims','reader_questions'},'Combined fields')
    ab.validate({k:v[k] for k in ('event','reader','claims')},t,'A')
    routes=route(v['reader_questions'],t,core_unresolved)
    need(all(r['source_gap'] is None or r['source_gap'] in source.GAPS for r in routes),'Source gap compatibility')
    return {'routes':routes,'publication_authorized':False,'writer_evidence_authorized':False}
def run(a):
    d=gap.load_inputs(a.inputs);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for c in d['cases']:
        if c['event'] not in QUESTIONS:continue
        for arm in ('full','reduced'):
            t=c[arm];qs=reference(c['event'],t,c['full'])
            rs=route(qs,t)
            rows.append({'event':c['event'],'arm':arm,'questions':qs,'routes':rs})
    need(len(rows)==4,'View census')
    common={'version':VERSION,'input_sha256':gap.PIN,'annotation_kind':'manual_reference_not_model_output',
            'gemini_api_requests':0,'external_searches':0,'publication_authorized':False,'automated_gap_detection_verified':False}
    engine.atomic_json(out/'context-coverage-reference.json',{**common,'rows':rows})
    engine.atomic_json(Path('writer-context-coverage-report.json'),{**common,'rows':[{'event':r['event'],'arm':r['arm'],'questions':len(r['questions']),'routes':r['routes']} for r in rows]})
class Tests(unittest.TestCase):
    def fixture(self):
        return {'event':'X','units':[{'unit_id':'U1'}]}, {'question_id':'Q1','question':'fixture','importance':'material','kind':'context','coverage':'none','unit_ids':[],'reason':'fixture'}
    def test_gap(self):
        t,q=self.fixture();r=route([q],t)[0];self.assertEqual(r['route'],'candidate_context_research');self.assertFalse(r['search_authorized'])
    def test_partial(self):
        t,q=self.fixture();q.update(coverage='partial',unit_ids=['U1']);self.assertEqual(route([q],t)[0]['route'],'candidate_context_research')
    def test_optional(self):
        t,q=self.fixture();q['importance']='optional';self.assertEqual(route([q],t)[0]['route'],'optional_no_search')
    def test_future(self):
        t,q=self.fixture();q['kind']='future';self.assertEqual(route([q],t)[0]['route'],'watch_unresolved')
    def test_current(self):
        t,q=self.fixture();q['kind']='current_details';self.assertEqual(route([q],t)[0]['route'],'core_or_current_detail_review')
    def test_core_hold(self):
        t,q=self.fixture();self.assertEqual(route([q],t,True)[0]['route'],'hold_context_pending_core')
    def test_full(self):
        t,q=self.fixture();q.update(coverage='full',unit_ids=['U1']);self.assertEqual(route([q],t)[0]['route'],'existing_answer')
    def test_hidden(self):
        t,q=self.fixture();q.update(coverage='full',unit_ids=['U2'])
        with self.assertRaises(ValueError):route([q],t)
    def test_empty_full(self):
        t,q=self.fixture();q['coverage']='full'
        with self.assertRaises(ValueError):route([q],t)
    def test_duplicate(self):
        t,q=self.fixture()
        with self.assertRaises(ValueError):route([q,q],t)
    def test_combined(self):
        t,q=self.fixture();t['claims']=[]
        v={'event':'X','reader':[],'claims':[],'reader_questions':[q]}
        self.assertFalse(combined_validate(v,t)['publication_authorized'])
    def test_combined_wrong_event(self):
        t,q=self.fixture();t['claims']=[]
        with self.assertRaises(ValueError):combined_validate({'event':'Y','reader':[],'claims':[],'reader_questions':[q]},t)
    def test_no_questions(self):
        t,q=self.fixture();self.assertEqual(route([],t),[])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--inputs');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Context coverage failed:',type(e).__name__);raise SystemExit(1)
