"""V58.3.5g manual background evidence review and held handoff prototype."""
import argparse,json,unittest
from pathlib import Path
from datetime import datetime
from email.utils import parsedate_to_datetime
from collections import Counter
import test_writer_targeted_background as prior
import test_writer_multisource_reference as ref
import edit_news_v2 as engine
VERSION='58.3.5g'
PIN='ee58c9c74bd60f907490a7fb4cf9d75491953be81c860b6e72a721b502db6b76'
need=ref.need
# Manual review of archived paragraphs; no new semantic inference by Python.
# Only historical statement and attributed explanation are candidates.
PLAN={
'D01-refinement':{
 'publisher':'GOV.UK','author':'UK Government','type':'official_consultation',
 'candidate':{1:'historical_rule_and_charter',18:'historical_charter_review'},
 'held':{2:'historical_enforcement_not_current_verified',8:'dated_concession_and_policy',20:'stale_fee',38:'truncated_fragment'}},
'R01':{
 'publisher':'The Straits Times','author':'Reuters','type':'reported_news',
 'candidate':{},'held':{3:'temporal_version_uncertain',7:'temporal_version_uncertain'}},
'R02':{
 'publisher':'The Guardian','author':'John Mair','type':'opinion',
 'candidate':{5:'attributed_scope_explanation',7:'attributed_exemption_explanation'},
 'held':{2:'mixed_old_proposal_and_rule',3:'legal_interpretation',4:'legal_claim_and_advocacy',8:'mixed_analysis_and_statistics',9:'advocacy',10:'conditional_forecast',11:'advocacy',12:'advocacy'}}
}
def temporal(row,end):
    meta=row.get('metadata',row.get('page_metadata',{}))
    nodes=meta.get('document_dates') or meta.get('article_dates') or []
    if len(nodes)!=1:return 'hold_missing_or_ambiguous_dates'
    try:
        pub=datetime.fromisoformat(nodes[0]['datePublished'].replace('Z','+00:00'))
        mod=datetime.fromisoformat(nodes[0]['dateModified'].replace('Z','+00:00'))
        if pub.tzinfo is None or mod.tzinfo is None:return 'hold_missing_or_ambiguous_dates'
        if max(pub,mod)>end:return 'hold_after_cutoff'
        header=meta.get('last_modified_header')
        if header:
            h=parsedate_to_datetime(header)
            if h.tzinfo is None:return 'hold_missing_or_ambiguous_dates'
            if h>end:return 'hold_http_version_uncertain'
        return 'metadata_pre_cutoff_not_version_proof'
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):return 'hold_missing_or_ambiguous_dates'
def units(row,end,plan):
    body=row['text'];need(ref.sha(body.encode())==row['text_sha256'] and len(body)==row['characters'],'Body integrity')
    need(row['source_evidence_authorized'] is False and row['publication_authorized'] is False,'Unexpected authority')
    paras=body.split('\n');need(all(1<=i<=len(paras) for i in set(plan['candidate'])|set(plan['held'])),'Unknown paragraph')
    need(not set(plan['candidate'])&set(plan['held']),'Conflicting review')
    state=temporal(row,end);out=[];offset=0
    for i,text in enumerate(paras,1):
        use=plan['candidate'].get(i)
        disposition='review_candidate' if use and state=='metadata_pre_cutoff_not_version_proof' else 'held'
        reason=use if disposition=='review_candidate' else (state if use else plan['held'].get(i,'not_selected_for_question'))
        if row.get('metadata',{}).get('truncated') and i==len(paras):
            disposition='held';reason='truncated_fragment'
        item={'unit_id':row['candidate_id']+'-P'+str(i),'paragraph':i,'start':offset,'end':offset+len(text),
              'text':text,'text_sha256':ref.sha(text.encode()),'disposition':disposition,'reason':reason,
              'role':'background' if disposition=='review_candidate' else None,
              'qualifications':['attribution','temporal','scope'] if disposition=='review_candidate' else [],
              'current_event_support':False,'writer_evidence_authorized':False}
        need(body[item['start']:item['end']]==text,'Span mismatch')
        out.append(item);offset+=len(text)+1
    return state,out
def build(d,c,end,old):
    need(d['version']=='58.3.5f' and d['cutoff']==end.isoformat() and d['metrics']['complete'] is True and d['metrics']['publication_authorized'] is False,'Archive identity')
    need([r['candidate_id'] for r in d['rows']]==list(PLAN),'Source census')
    sources=[];all_units=[]
    for r in d['rows']:
        p=PLAN[r['candidate_id']]
        need(r['status']==('document' if p['type']=='official_consultation' else 'article'),'Body status')
        state,us=units(r,end,p)
        url=r['resolved_url'];need(url and all(url!=s['url'] for s in old),'Original URL overlap')
        need(not r.get('historical_exact_match_signals'),'Original overlap')
        sources.append({'source_id':r['candidate_id'],'publisher':p['publisher'],'author':p['author'],'source_type':p['type'],
                        'url':url,'title':prior.DIRECT[0]['title'] if p['type']=='official_consultation' else r['article']['title'],
                        'metadata':r.get('metadata',r.get('page_metadata',{})),'retrieved_at':r['retrieved_at'],
                        'body_sha256':r['text_sha256'],'temporal_status':state,'historical_version_verified':False})
        all_units.extend({**u,'source_id':r['candidate_id']} for u in us)
    selected=[u for u in all_units if u['disposition']=='review_candidate']
    need(len(selected)==4,'Candidate census')
    need(not any(u['source_id']=='R01' for u in selected),'Temporal hold violated')
    # Keep original reduced view intact; no withheld original paragraphs reintroduced.
    base=c['reduced'];full=c['full']
    need(len(base['units'])==48 and len(full['units'])==52,'Original census')
    need(not set(u['unit_id'] for u in base['units'])&set(u['unit_id'] for u in all_units),'ID collision')
    return {'event':'T04','question_id':'Q1','cutoff':end.isoformat(),'original_reduced':base,
            'background_sources':sources,'background_units':all_units,'candidate_unit_ids':[u['unit_id'] for u in selected],
            'editorial_constraints':['GOV.UK describes arrangements in a 2020 consultation; not proof of current law.',
             'Guardian is John Mair opinion; attribute rule explanation, do not import advocacy or forecast.',
             'Reuters body directly relevant but held due to post-cutoff HTTP modification header.',
             'Do not confuse earlier rejected top-up with later universal proposal.',
             'Do not use background to establish current proposal or future enforcement.',
             'Additional information is new relative to reduced view, not necessarily full original.'],
            'annotation_kind':'manual_reference_not_model_output','historical_version_verified':False,
            'writer_evidence_authorized':False,'publication_authorized':False}
def run(a):
    q,c,end,old=prior.load(a);d=ref.load(a.retrieval,PIN)
    need(d['question']==q,'Question identity')
    p=build(d,c,end,old);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    engine.atomic_json(out/'background-handoff-review.json',{'version':VERSION,'retrieval_sha256':PIN,'package':p})
    engine.atomic_json(Path('writer-background-handoff-report.json'),{'version':VERSION,'source_count':len(p['background_sources']),
       'original_reduced_units':len(p['original_reduced']['units']),'background_units':len(p['background_units']),
       'dispositions':dict(Counter(u['disposition'] for u in p['background_units'])),
       'temporal_statuses':dict(Counter(s['temporal_status'] for s in p['background_sources'])),
       'gemini_api_requests':0,'external_searches':0,'writer_executed':False,'publication_authorized':False,'writer_evidence_authorized':False})
class Tests(unittest.TestCase):
    def end(self):return datetime.fromisoformat('2026-12-16T09:09:25+00:00')
    def row(self):
        t='First paragraph.\nSecond paragraph.'
        return {'candidate_id':'X','text':t,'characters':len(t),'text_sha256':ref.sha(t.encode()),
        'source_evidence_authorized':False,'publication_authorized':False,
        'page_metadata':{'article_dates':[{'datePublished':'2026-12-14T00:00:00Z','dateModified':'2026-12-14T00:00:00Z'}]}}
    def plan(self):return {'candidate':{1:'fixture'},'held':{2:'fixture hold'}}
    def test_candidate(self):
        state,u=units(self.row(),self.end(),self.plan());self.assertEqual(u[0]['disposition'],'review_candidate');self.assertFalse(u[0]['current_event_support'])
    def test_http_hold(self):
        r=self.row();r['page_metadata']['last_modified_header']='Thu, 17 Dec 2026 08:47:13 GMT'
        state,u=units(r,self.end(),self.plan());self.assertEqual(state,'hold_http_version_uncertain');self.assertEqual(u[0]['disposition'],'held')
    def test_missing(self):
        r=self.row();r['page_metadata']={};self.assertEqual(temporal(r,self.end()),'hold_missing_or_ambiguous_dates')
    def test_future(self):
        r=self.row();r['page_metadata']['article_dates'][0]['dateModified']='2026-12-17T00:00:00Z';self.assertEqual(temporal(r,self.end()),'hold_after_cutoff')
    def test_hash(self):
        r=self.row();r['text']='tampered'
        with self.assertRaises(ValueError):units(r,self.end(),self.plan())
    def test_span(self):
        r=self.row();_,u=units(r,self.end(),self.plan());self.assertEqual(r['text'][u[1]['start']:u[1]['end']],u[1]['text'])
    def test_no_authority(self):
        _,u=units(self.row(),self.end(),self.plan());self.assertTrue(all(not x['writer_evidence_authorized'] for x in u))
    def test_truncation(self):
        r=self.row();r['metadata']={**r['page_metadata'],'truncated':True}
        _,u=units(r,self.end(),{'candidate':{2:'fixture'},'held':{}});self.assertEqual(u[1]['reason'],'truncated_fragment')
    def test_conflict(self):
        with self.assertRaises(ValueError):units(self.row(),self.end(),{'candidate':{1:'x'},'held':{1:'y'}})
    def test_unknown(self):
        with self.assertRaises(ValueError):units(self.row(),self.end(),{'candidate':{3:'x'},'held':{}})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','reference','original','retrieval','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Background handoff failed:',type(e).__name__,flush=True);raise SystemExit(1)
