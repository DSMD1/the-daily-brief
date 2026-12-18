"""V58.3.1 offline component and evidence boundary contract.
Manually declared components/scope/qualification requirements are diagnostic
inputs, not automated semantic judgments or Writer authorization.
"""
import argparse,json,unittest
from pathlib import Path
from collections import Counter
import test_writer_multisource_reference as ref
import test_writer_ab_comparison as ab
VERSION='58.3.1'
LIVE_PIN='2e7770e76f83c1b217dfa27605fb3741e0f695a6a85d9c10ee54e5b4c609a81a'
need=ref.need
FLAGS=ab.FLAGS
# The four composite partial probes already defined before .31d.
# These are retrospective manual component annotations, NOT new blind scores.
PARTS={
'T02':('C6',[('Parents can select chronological feeds','full',['S1-P3','S2-P2'],[]),('All participating competitors already adopted protections','none',[],['S2-P6','S2-P12','S2-P13'])]),
'T03':('C5',[('Zelensky expressed conditional willingness to step down','full',['S1-P18','S2-P5'],[]),('Kremlin accepted the offer','none',[],['S1-P19'])]),
'T04':('C5',[('Proposal reduces the current fee to £150','full',['S1-P2','S2-P1'],[]),('Opposition parties unanimously endorsed it','none',[],['S1-P34','S1-P37','S1-P39','S1-P40'])]),
'T06':('C5',[('German ministry attributed technical adjustments to Tesla agreement','full',['S1-P4'],[]),('Independent published evidence proves improved safety','none',[],['S2-P15','S2-P16'])])}
def aggregate(parts):
    need(isinstance(parts,list) and parts,'Missing components')
    seen=set();out=[]
    for p in parts:
        need(set(p)=={'id','status','support','limits','flags'},'Component fields')
        need(isinstance(p['id'],str) and p['id'] not in seen,'Duplicate component');seen.add(p['id'])
        need(p['status'] in ('full','partial','none'),'Invalid status')
        for k in ('support','limits','flags'):
            v=p[k];need(isinstance(v,list) and all(isinstance(x,str) for x in v) and len(v)==len(set(v)),'Invalid list')
        need(bool(p['support'])==(p['status']!='none'),'Support mismatch')
        need(not set(p['support'])&set(p['limits']),'Support-limit overlap')
        need(set(p['flags'])<=FLAGS,'Invalid flags')
        out.append(p)
    statuses={p['status'] for p in out}
    return {'status':'full' if statuses=={'full'} else 'partial' if statuses&{'full','partial'} else 'none',
            'supported_components':[p['id'] for p in out if p['status']!='none'],
            'unresolved_components':[p['id'] for p in out if p['status']!='full'],
            'flags':sorted({q for p in out for q in p['flags']}),
            'publication_authorized':False,'writer_evidence_authorized':False}
def inspect(v,scope,deps,expected_flags):
    """Detect explicit known-boundary violations; do not infer scope from prose."""
    ids=set(scope);reader={r['unit_id'] for r in v['reader']}
    need(reader<=ids,'Unknown reader ID')
    use=set(reader);issues=[]
    for uid in sorted(reader):
        if scope[uid]!='candidate_in_scope':issues.append({'kind':'excluded_reader','unit':uid})
    for c in v['claims']:
        support=set(c['unit_ids']);limits=set(c['limit_ids']);context=set(c['context_ids'])
        need(support|limits|context<=ids,'Unknown claim link')
        for uid in sorted(support|context):
            if scope[uid]!='candidate_in_scope':issues.append({'kind':'excluded_support_or_context','claim':c['claim_id'],'unit':uid})
        for uid in sorted(support&limits):
            issues.append({'kind':'support_limit_overlap','claim':c['claim_id'],'unit':uid})
        for flag in sorted(set(expected_flags.get(c['claim_id'],[]))-set(c['qualifications'])):
            issues.append({'kind':'missing_reference_flag','claim':c['claim_id'],'flag':flag})
        use|=support|limits|context
    for a,b in deps:
        need(a in ids and b in ids,'Unknown dependency')
        if a in use and b not in use:issues.append({'kind':'missing_known_context','unit':a,'requires':b})
    return {'issues':issues,'hard_boundary_issue':any(i['kind'] in ('excluded_reader','excluded_support_or_context','support_limit_overlap') for i in issues),'semantic_review_required':True,'writer_evidence_authorized':False}
def run(a):
    d=ab.load_inputs(a.inputs);r=ref.load(a.reference,ab.REF_PIN);s=ref.load(a.reference_audit,ab.AUDIT_PIN);live=ref.load(a.live,LIVE_PIN)
    need(live['version']=='58.2.31d' and live['tasks']==d['tasks'] and live['stop']=='complete' and sum(live['attempts'].values())==16 and live['publication_authorized'] is False,'Live identity')
    need(len(live['rows'])==16 and len({(x['event'],x['stage']) for x in live['rows']})==16,'Observation census')
    rows=[];components=[]
    for t,rr,ss in zip(d['tasks'],r['cases'],s['cases']):
        e=t['event'];need(e==rr['event']==ss['event'],'Case mismatch')
        cid,parts=PARTS[e];claim=next(c for c in rr['claims'] if c['id']==cid)
        need(claim['status']=='partial','Reference mismatch')
        pp=[]
        for n,(label,status,support,limits) in enumerate(parts,1):
            need(set(support+limits)<=set(ss['scope']) and all(ss['scope'][u]=='candidate_in_scope' for u in support),'Invalid reference links')
            pp.append({'id':f'{cid}.{n}','status':status,'support':support,'limits':limits,'flags':[]})
        agg=aggregate(pp);need(agg['status']==claim['status'],'Component aggregation mismatch')
        components.append({'event':e,'claim_id':cid,'parts':[{**p,'text':part[0]} for p,part in zip(pp,parts)],'aggregate':agg,'annotation_kind':'retrospective_manual_reference_not_model'})
        for x in live['rows']:
            if x['event']!=e:continue
            stage=x['stage'];selected=set(x['selected_ids']) if x['selected_ids'] is not None else None
            need(ref.sha(ab.payload(t,stage,selected))==x['payload_sha256'],'Payload mismatch')
            row={'event':e,'stage':stage,'original_outcome':x['outcome'],'inspection':None}
            if 'response' in x:
                result=ab.evaluate(x['response'],t,stage,selected)
                need(all(x.get(k)==v for k,v in result.items()),'Replay mismatch')
                if result['outcome']=='accepted':
                    v=result['validated']
                    # A reader-only response has no claim assessment.
                    view={**v,'claims':v.get('claims',[])}
                    row['inspection']=inspect(view,ss['scope'],rr['deps'],{c['id']:c['flags'] for c in rr['claims']})
                    if stage!='B_reader':
                        c=next(c for c in v['claims'] if c['claim_id']==cid)
                        row['composite_actual']=c['support'];row['composite_reference']='partial'
                        row['component_model_assessed']=False
            rows.append(row)
    need(len(rows)==16 and len(components)==4,'Audit census')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    report={'version':VERSION,'rows':rows,'component_reference':components,'historical_outputs_changed':False,'gemini_api_requests':0,'publication_authorized':False}
    (out/'foundation-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    public={'version':VERSION,'observations':len(rows),'inspected':sum(x['inspection'] is not None for x in rows),'manual_component_probes':len(components),'component_count':sum(len(c['parts']) for c in components),'issues':dict(Counter(i['kind'] for x in rows if x['inspection'] for i in x['inspection']['issues'])),'gemini_api_requests':0,'publication_authorized':False}
    Path('writer-foundation-audit-report.json').write_text(json.dumps(public,indent=2),encoding='utf-8')
class Tests(unittest.TestCase):
    def part(self,id='C1.1',status='full'):
        return {'id':id,'status':status,'support':['U1'] if status!='none' else [],'limits':[],'flags':[]}
    def test_partial(self):self.assertEqual(aggregate([self.part(),self.part('C1.2','none')])['status'],'partial')
    def test_full(self):self.assertEqual(aggregate([self.part(),self.part('C1.2')])['status'],'full')
    def test_none(self):self.assertEqual(aggregate([self.part(status='none')])['status'],'none')
    def test_empty(self):
        with self.assertRaises(ValueError):aggregate([])
    def test_overlap(self):
        p=self.part();p['limits']=['U1']
        with self.assertRaises(ValueError):aggregate([p])
    def test_duplicate(self):
        with self.assertRaises(ValueError):aggregate([self.part(),self.part()])
    def test_flags(self):
        p=self.part();p['flags']=['conditional'];self.assertEqual(aggregate([p])['flags'],['conditional'])
    def test_excluded(self):
        x=inspect({'reader':[{'unit_id':'U2'}],'claims':[]},{'U2':'other_event'},[],{});self.assertTrue(x['hard_boundary_issue'])
    def test_limit_control_allowed(self):
        v={'reader':[],'claims':[{'claim_id':'C1','unit_ids':[],'limit_ids':['U2'],'context_ids':[],'qualifications':[]}]}
        self.assertFalse(inspect(v,{'U2':'other_event'},[],{})['hard_boundary_issue'])
    def test_context_dependency(self):
        v={'reader':[{'unit_id':'U1'}],'claims':[]}
        self.assertEqual(inspect(v,{'U1':'candidate_in_scope','U2':'candidate_in_scope'},[['U1','U2']],{})['issues'][0]['kind'],'missing_known_context')
    def test_no_authority(self):self.assertFalse(aggregate([self.part()])['writer_evidence_authorized'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','reference','reference-audit','live','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Foundation audit failed:',type(e).__name__);raise SystemExit(1)
