"""V58.3.2 manually scoped writing material comparison preparation.
No model calls, no automatic semantic eligibility or publication authority.
Both future writing arms receive the exact same source units in the same order.
Only the explicit role/qualification/context contract differs.
"""
import argparse,json,unittest,copy
from pathlib import Path
from collections import Counter
import test_writer_multisource_reference as ref
import test_writer_ab_comparison as ab
import test_writer_foundation_audit as foundation
import edit_news_v2 as engine
VERSION='58.3.2'
AUDIT_PIN='cb70bf4bfa2bc84e89204c87a52759988931f2b8ac183a63178cb1f260d8c5f6'
need=ref.need
ROLES={'core','detail','background','analysis','limitation'}
# Manually reviewed source-local role and qualifier plan, not AI output.
# Source passages can contain mixed propositions; role is intended use,
# not blanket assertion authority. Unselected is not proven irrelevant.
PLAN={
'T02':[
('core','attribution temporal conditional','S1-P1 S1-P2 S1-P3 S2-P14 S2-P15'),
('detail','attribution temporal','S1-P4 S1-P5 S1-P6 S1-P7 S2-P5'),
('background','attribution temporal','S2-P20 S2-P21 S2-P22'),
('analysis','attribution uncertainty','S2-P8 S2-P10 S2-P11 S2-P16 S2-P17 S2-P18'),
('limitation','attribution conditional uncertainty','S1-P8 S2-P12 S2-P13')],
'T03':[
('core','attribution temporal','S1-P1 S1-P2 S1-P5 S2-P2'),
('detail','attribution temporal','S1-P7 S1-P8 S1-P9'),
('background','temporal','S1-P3'),
('analysis','attribution conditional uncertainty','S1-P10 S1-P11 S1-P23 S1-P24'),
('limitation','attribution conditional temporal','S1-P18 S1-P19 S2-P4 S2-P5')],
'T04':[
('core','attribution temporal conditional','S1-P1 S1-P2 S1-P3 S2-P1'),
('detail','attribution uncertainty','S1-P5 S1-P9 S1-P12 S1-P13 S1-P20 S1-P35 S1-P37 S1-P39 S1-P40'),
('background','temporal','S1-P10 S1-P14 S1-P15 S2-P2'),
('analysis','attribution conditional uncertainty','S1-P24 S1-P25 S1-P27 S1-P28'),
('limitation','attribution uncertainty','S1-P4 S1-P23')],
'T06':[
('core','attribution temporal conditional','S1-P1 S1-P2 S1-P4 S1-P8 S2-P3'),
('detail','attribution','S1-P7 S2-P6 S2-P19'),
('background','temporal','S1-P5 S2-P2 S2-P7 S2-P17 S2-P18'),
('analysis','attribution uncertainty','S1-P6 S2-P4 S2-P5 S2-P11 S2-P12 S2-P14 S2-P15 S2-P16'),
('limitation','attribution uncertainty','S2-P8 S2-P13')]
}
# Additional source-specific editorial cautions; not ready-made article prose.
CAUTIONS={
'T02':['Initial December rollout vs February default limit and later restrictions','Up to $18bn; $5.3bn conditional; no inference of payment','Non-response is not proof of competitor nonadoption','Participating US states, not worldwide rollout'],
'T03':['502 on each side Wednesday; 2,004 total over two days','Earlier approximately 3,400 forecast vs later 3,404 planned total not reached','Prospective ceasefires; six days only if successful','Resignation statement conditional; Kremlin said it had not seen it'],
'T04':['Proposal conditional on parliamentary approval, 2028','£150 vs current £180; lower individual charge does not mean every household saves','Enforcement and non-payment penalties unclear','BBC reporting on its own funding; PM figures are attributed','Separate diplomatic leak sanctions excluded'],
'T06':['Approval vote distinct from rollout after Commission publication','Active driver supervision required; not autonomous','UK separate, no announced date','ETSC safety evidence criticism attributed, not conclusive proof of harm','German ministry account of agreed modifications']
}
# These dependencies are scoped to the supplied reading material, not a
# generic discovered context graph.
DEPS={
'T02':[('S2-P11','S2-P10'),('S2-P18','S2-P17'),('S2-P15','S2-P14'),('S1-P6','S1-P4')],
'T03':[('S1-P24','S1-P23'),('S2-P5','S2-P4'),('S1-P19','S1-P18')],
'T04':[('S1-P25','S1-P24'),('S1-P28','S1-P27'),('S1-P14','S1-P3')],
'T06':[('S2-P12','S2-P11'),('S2-P16','S2-P15')]
}
def build_case(t,scope,plan,deps,cautions):
    units={u['unit_id']:u for u in t['units']}
    sources={s['source_id']:s for s in t['sources']}
    roles={}
    for role,flags,ids in plan:
        need(role in ROLES,'Invalid role')
        q=flags.split();need(set(q)<=ab.FLAGS and len(q)==len(set(q)),'Invalid qualification')
        need(role!='analysis' or 'attribution' in q,'Analysis attribution required')
        for uid in ids.split():
            need(uid in units and uid not in roles,'Unknown or duplicate selected unit')
            need(scope.get(uid)=='candidate_in_scope','Excluded material')
            roles[uid]={'role':role,'qualifications':q}
    need(any(x['role']=='core' for x in roles.values()),'Missing core')
    for a,b in deps:
        need(a in units and b in units,'Unknown dependency')
        need(a not in roles or b in roles,'Missing required context')
    evidence=[]
    for u in t['units']:
        if u['unit_id'] not in roles:continue
        need(ref.sha(u['text'].encode())==u['text_sha256'],'Unit hash mismatch')
        evidence.append({**u,**roles[u['unit_id']]})
    used={u['source_id'] for u in evidence}
    src=[s for s in t['sources'] if s['source_id'] in used]
    need(used<=set(sources),'Unknown source')
    return {'event':t['event'],'title':t['title'],'sources':src,'evidence':evidence,
            'dependencies':[list(p) for p in deps if p[0] in roles],
            'cautions':cautions,'unselected_unit_ids':[u for u in units if u not in roles],
            'manual_editorial_selection':True,'independent_truth_verified':False,
            'writer_evidence_authorized':False,'publication_authorized':False}
def writer_views(p):
    # Baseline receives the same manually curated passages; not the old
    # production input distribution. This isolates contract guidance, not
    # the quality of retrieval or automated A research.
    src=[{k:s[k] for k in ('source_id','publisher','title','published_at','url')} for s in p['sources']]
    bare=[{k:u[k] for k in ('unit_id','source_id','text')} for u in p['evidence']]
    common={'id':p['event'],'original_event':p['title'],'sources':src}
    a={**common,'evidence':bare}
    b={**common,'evidence':[{**u,'evidence_type':{'core':'current_event','detail':'detail','background':'background','analysis':'analysis','limitation':'limitation'}[v['role']],
             'qualifications':v['qualifications']} for u,v in zip(bare,p['evidence'])],
       'context_dependencies':p['dependencies'],'editorial_cautions':p['cautions']}
    need([{k:u[k] for k in ('unit_id','source_id','text')} for u in b['evidence']]==a['evidence'],'Treatment text drift')
    return {'event':p['event'],'baseline':a,'structured':b}
def run(a):
    d=ab.load_inputs(a.inputs);s=ref.load(a.reference_audit,ab.AUDIT_PIN);f=ref.load(a.foundation,AUDIT_PIN)
    need(f['version']=='58.3.1' and f['historical_outputs_changed'] is False and f['publication_authorized'] is False and len(f['rows'])==16,'Foundation identity')
    packs=[];views=[];audit=[]
    for t,x in zip(d['tasks'],s['cases']):
        e=t['event'];need(e==x['event'],'Case mismatch')
        p=build_case(t,x['scope'],PLAN[e],DEPS[e],CAUTIONS[e])
        packs.append(p);views.append(writer_views(p))
        audit.append({'event':e,'selected':len(p['evidence']),'unselected':len(p['unselected_unit_ids']),'sources':len(p['sources']),
             'roles':dict(Counter(u['role'] for u in p['evidence'])),'characters':sum(len(u['text']) for u in p['evidence']),
             'dependencies':len(p['dependencies'])})
    need(len(packs)==4,'Case census')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    for name,obj in [('writing-material-packages.json',{'version':VERSION,'packages':packs,'publication_authorized':False}),
                     ('matched-writing-inputs.json',{'version':VERSION,'cases':views,'baseline_prompt':engine.writer_prompt(True,'56.5.3'),'publication_authorized':False})]:
        (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
    public={'version':VERSION,'cases':audit,'gemini_api_requests':0,'writer_executed':False,'publication_authorized':False,
            'manual_scope_reference_used':True,'same_passage_text_both_arms':True}
    Path('writer-context-preparation-report.json').write_text(json.dumps(public,indent=2),encoding='utf-8')
class Tests(unittest.TestCase):
    def fixture(self):
        t={'event':'X','title':'example','sources':[{'source_id':'S1','publisher':'fixture','title':'title','published_at':'date','url':'https://example.invalid'}],
           'units':[{'unit_id':i,'source_id':'S1','text':i,'text_sha256':ref.sha(i.encode())} for i in ['U1','U2','U3']]}
        return t,{'U1':'candidate_in_scope','U2':'candidate_in_scope','U3':'other_event'},[('core','attribution','U1'),('analysis','attribution','U2')],[('U2','U1')],['fixture caution']
    def test_same_text(self):
        p=build_case(*self.fixture());v=writer_views(p)
        self.assertEqual([u['text'] for u in v['baseline']['evidence']],[u['text'] for u in v['structured']['evidence']])
        self.assertNotIn('editorial_cautions',v['baseline'])
    def test_excluded(self):
        t,s,p,d,c=self.fixture();p.append(('detail','','U3'))
        with self.assertRaises(ValueError):build_case(t,s,p,d,c)
    def test_duplicate(self):
        t,s,p,d,c=self.fixture();p.append(('detail','','U1'))
        with self.assertRaises(ValueError):build_case(t,s,p,d,c)
    def test_no_core(self):
        t,s,p,d,c=self.fixture()
        with self.assertRaises(ValueError):build_case(t,s,p[1:],d,c)
    def test_dependency(self):
        t,s,p,d,c=self.fixture();d.append(('U1','U3'))
        with self.assertRaises(ValueError):build_case(t,s,p,d,c)
    def test_attribution(self):
        t,s,p,d,c=self.fixture();p[1]=('analysis','','U2')
        with self.assertRaises(ValueError):build_case(t,s,p,d,c)
    def test_tamper(self):
        t,s,p,d,c=self.fixture();t['units'][0]['text']='tampered'
        with self.assertRaises(ValueError):build_case(t,s,p,d,c)
    def test_no_authority(self):self.assertFalse(build_case(*self.fixture())['writer_evidence_authorized'])
    def test_no_reference_answers(self):
        v=writer_views(build_case(*self.fixture()))
        self.assertNotIn('claims',v['structured']);self.assertNotIn('unselected_unit_ids',v['structured'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','reference-audit','foundation','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Context preparation failed:',type(e).__name__);raise SystemExit(1)
