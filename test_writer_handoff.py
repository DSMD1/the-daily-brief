"""V58.1 event-scoped writer handoff; offline, no draft or publication."""
import argparse,copy,json,tempfile,unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_source_validity as validity
import test_editorial_background as bg

VERSION='58.1'
CACHE=Path('.v58_1_writer_cache')
REPORT=Path('writer-handoff-report.json')
CONTEXT_HASH='40e9587dee8ec958ecee9595d3d3244c746e40dec36852d24475c5da54a926e0'
PASSIVE_HASH='1bf4762a287dc2bc7fe005a672cadcb8fba8d774e76deca97df43499c6979bdb'
need=validity.need
canonical=validity.canonical
sha=validity.sha

def read(p):return json.loads(Path(p).read_text())
def restore(path,dest):
    with patch.object(base,'CACHE',dest):
        base.checkpoint('restore',path)

def replay(vr,private,vs,rr,sr,fr,br,bi,bs,pr):
    # Reuse existing validation and context preparation, rather than accept
    # public counts or trust arbitrary regenerated evidence.
    tasks,routes,original_hash=bg.prepare(vr,private,vs,rr,sr,fr)
    need(sha(canonical(br))==CONTEXT_HASH and br['complete'] is True,'Context report mismatch')
    need(bi=={'tasks':tasks,'routes':routes,'original_sha256':original_hash},'Context input mismatch')
    digest=sha(canonical([bg.VERSION,bg.FEEDBACK_HASH,bg.PROMPT,tasks,routes,original_hash]))
    need(bs['version']==bg.VERSION and bs['input_sha256']==br['input_sha256']==digest,'Context checkpoint mismatch')
    context=[]
    for t in tasks:
        k='background_'+t['id']+':'+sha(canonical([bg.PROMPT,t]))
        need(k in bs['tasks'],'Missing context task')
        context.append(bg.decode(bs['tasks'][k],t))
    need(context==br['reviews'],'Context replay mismatch')
    # Reconstruct the validated private quotations from the original
    # checkpoint, including compact/indexed and no-material routes.
    v=validity.Validity.__new__(validity.Validity)
    v.data=private['data'];v.s=vs
    raw=v.recovered()
    need(v.out==vr['reviews'],'Validity replay mismatch')
    original=private['integration_report']
    need(sha(canonical(pr))==PASSIVE_HASH and pr['complete'] is True,'Passive report mismatch')
    need(pr['overlay_type']=='non_consumable_advisory_sidecar' and pr['production_plan_changed'] is False,'Unsafe passive overlay')
    need(len(pr['events'])==102,'Passive census mismatch')
    for r in original['publication_ledger']:
        e=pr['events'][r['key']]
        need(e['ledger_sha256']==sha(canonical(r)) and e['current_source_ids']==r['event_record']['source_ids'],'Passive event drift')
        need(e['writer_evidence_authorized'] is False and e['editorial_action']=='none' and e['source_action']=='none','Passive authorization drift')
    return {k:r for k,(r,method) in raw.items()},context,routes

def material_ref(event,source,kind,text,claim_id=None):
    need(source['level']=='body' and isinstance(text,str) and bool(text.strip()) and text in source['text'],'Invalid body excerpt')
    need(kind in ('core_claim_support','background','analysis'),'Invalid material type')
    # Content address includes the event, role, source and exact excerpt.
    identity=[event,source['source_id'],kind,claim_id,sha(text.encode())]
    return {'material_id':'W-'+sha(canonical(identity))[:24],'event_key':event,
        'source_id':source['source_id'],'type':kind,'claim_id':claim_id,
        'publisher':source['publisher'],'published_at':source['published_at'],'url':source['url'],
        'text':text,'text_sha256':identity[-1],
        'attribution_required':kind=='analysis','independent_truth_verified':False,
        'core_event_evidence':kind=='core_claim_support'}

def event_package(job,d,review,route):
    k=job['event_key']
    out={'event_key':k,'article_id':job['article_id'],'role':job['role'],'tier':job['tier'],
         'source_ids':list(job['source_ids']),'identity_review_required':job['identity_review_required'],
         'article_identity_review_required':job['article_identity_review_required'],
         'information_review_required':job['information_review_required'],
         'source_ownership_review_ids':list(job['source_ownership_review_ids']),
         'prior_flags':copy.deepcopy(route['prior_flags']) if route else [],
         'context_route':route['route'] if route else 'not_assessed',
         'claims':[],'core_material':[],'detail_review_candidates':[],'context_material':[],
         'blocked_source_ids':[],'limited_source_ids':[],'publication_authorized':False,
         'independent_truth_verified':False,'draft_allowed':False}
    if d is None:
        out['state']='not_assessed';return out
    need(d['id']==k and [s['source_id'] for s in d['sources']]==job['source_ids'],'Event source ownership mismatch')
    sources={s['source_id']:s for s in d['sources']}
    out['limited_source_ids']=[i for i,s in sources.items() if s['level']!='body']
    if review is None:
        out['claims']=[{'claim_id':c['claim_id'],'text':c['text'],'kind':c['kind'],'status':'unreviewed','material_ids':[]} for c in d['claims']]
        out['state']='pending_validity';out['blocked_source_ids']=list(sources);return out
    judgments={s['source_id']:s for s in review['sources']}
    claims={c['claim_id']:c for c in d['claims']}
    need(set(judgments)==set(sources) and {c['claim_id'] for c in review['claims']}==set(claims),'Review coverage mismatch')
    shadow=bool(route and route['route']=='defer_unaccepted_shadow')
    for c in review['claims']:
        cid=c['claim_id'];row={**claims[cid],'status':c['status'],'material_ids':[]}
        if not shadow and row['kind']=='fact' and c['status']=='supported_by_body':
            for r in c['refs']:
                i=r['source_id'];need(i in sources,'Foreign claim source')
                # A mixed source is not promoted as a whole. For the pilot,
                # hold its excerpts too until the event scope is reconciled.
                if r['polarity']!='supports' or judgments[i]['relation']!='same_event':continue
                m=material_ref(k,sources[i],'core_claim_support',r['quote'],cid)
                if m['material_id'] not in row['material_ids']:
                    row['material_ids'].append(m['material_id']);out['core_material'].append(m)
        out['claims'].append(row)
    out['blocked_source_ids']=[i for i,s in judgments.items() if shadow or s['relation']!='same_event' or sources[i]['level']!='body']
    # Preserve available depth without silently promoting an entire article to
    # evidence: these are private source-local candidates for later review,
    # never part of the Writer fact input in this version.
    if not shadow:
        for i,s in sources.items():
            if s['level']=='body' and judgments[i]['relation']=='same_event':
                out['detail_review_candidates'].append({'event_key':k,'source_id':i,'text_sha256':sha(s['text'].encode()),'characters':len(s['text']),
                    'requires_detail_review':True,'writer_evidence_authorized':False})
    if shadow:out['state']='deferred_scope_reassessment'
    elif route and route['route']=='core_recovery_unresolved':out['state']='limited_source_recovery'
    elif route and route['route']=='analysis_supplement_only':out['state']='analysis_not_selected'
    elif out['claims'] and all(c['kind']=='fact' and c['status']=='supported_by_body' and c['material_ids'] for c in out['claims']):
        out['state']='core_supported_candidate'
        # Original flags remain visible; no verified-fact or publication gate.
        out['draft_allowed']=True
    elif out['core_material']:out['state']='partial_core_support'
    else:out['state']='core_unresolved'
    return out

def attach_context(packages,data,contexts,tasks):
    by={d['id']:{s['source_id']:s for s in d['sources']} for d in data}
    tby={t['id']:t for t in tasks}
    for review in contexts:
        k=review['id'];target=packages[k]
        mats={(m['event_id'],m['source_id']):m for m in tby[k]['materials']}
        for r in review['selected_context']:
            e=r['event_id'];i=r['source_id'];kind=r['type']
            need(e in packages and packages[e]['article_id']==target['article_id'],'Foreign context article')
            need((e,i) in mats and i in by[e] and i in packages[e]['source_ids'],'Foreign context source')
            need(mats[e,i]['role']!='analysis_only' or kind=='analysis','Analysis cannot become background')
            q=mats[e,i]['spans'][str(r['span'])]
            need(sha(q.encode())==r['quote_sha256'] and r['core_event_evidence'] is False,'Context reference mismatch')
            m=material_ref(e,by[e][i],kind,q)
            target['context_material'].append(m)
    return packages

def build(private,raw,contexts,routes,context_tasks):
    h=private['handoff_report']['handoff'];original=private['integration_report']
    before=sha(canonical(original));data=private['data'];by={d['id']:d for d in data};rb={r['id']:r for r in routes}
    need(len(h['jobs'])==93 and len(h['held'])==9 and set(by)==set(rb),'Handoff census mismatch')
    packages={k:event_package(j,by.get(k),raw.get(k),rb.get(k)) for k,j in h['jobs'].items()}
    attach_context(packages,data,contexts,context_tasks)
    articles=[]
    for a in original['selected_articles']:
        pk=a['primary_key'];ids=[pk]+[s['event_key'] for s in a['supplements']]
        need(ids==h['article_events'][a['article_id']],'Article ownership mismatch')
        need(set(a['source_ids'])=={i for k in ids for i in packages[k]['source_ids']},'Source union mismatch')
        core=packages[pk];supp=[packages[k] for k in ids[1:]]
        articles.append({'article_id':a['article_id'],'primary_event':pk,'supplement_events':ids[1:],
            'tier':a['tier'],'rank':a['rank'],'display_order':a['display_order'],
            'original_article_sha256':sha(canonical(a)),
            'primary_state':core['state'],'draft_allowed':core['draft_allowed'],
            'supplement_states':{s['event_key']:s['state'] for s in supp},
            'unready_supplement_ids':[s['event_key'] for s in supp if not s['draft_allowed']],
            'publication_authorized':False})
    need(len(articles)==89 and sha(canonical(original))==before,'Original plan changed')
    held=[{'event_key':k,'source_ids':v['source_ids'],'state':'held_original','draft_allowed':False} for k,v in sorted(h['held'].items())]
    # Private data contains selected excerpts only. Full source bodies remain in
    # authenticated upstream checkpoint, not indiscriminately exported to Writer.
    return {'version':VERSION,'original_integration_sha256':before,'articles':articles,'events':packages,'held':held,
            'historical_materials':[],'publication_authorized':False,'writer_executed':False}

def public(package):
    events={}
    for k,p in package['events'].items():
        row=copy.deepcopy(p)
        # Remove excerpt and hypothesis text, keep only identifiers and digests.
        row['claims']=[{f:v for f,v in c.items() if f!='text'} for c in row['claims']]
        for field in ('core_material','context_material'):
            row[field]=[{f:v for f,v in m.items() if f!='text'} for m in row[field]]
        events[k]=row
    return {'version':VERSION,'complete':True,'package_sha256':sha(canonical(package)),
        'original_integration_sha256':package['original_integration_sha256'],'articles':package['articles'],
        'events':events,'held':package['held'],'summary':{
            'events':len(events),'held':len(package['held']),'articles':len(package['articles']),
            'event_states':dict(Counter(p['state'] for p in events.values())),
            'draft_candidate_articles':sum(a['draft_allowed'] for a in package['articles']),
            'core_materials':sum(len(p['core_material']) for p in events.values()),
            'context_types':dict(Counter(m['type'] for p in events.values() for m in p['context_material'])),
            'detail_review_candidates':sum(len(p['detail_review_candidates']) for p in events.values())},
        'api_requests':0,'external_searches':0,'new_extractions':0,'writer_executed':False,'publication_authorized':False,
        'limitations':['Frozen V57.7 sample: 12 of 93 planned events assessed, not a fresh edition.',
            'Draft eligibility is a provisional supported-claim route, not evidence sufficiency, factual truth or publication acceptance.',
            'Mixed-source claim excerpts held conservatively; original shadow not adopted.',
            'Selected exact excerpts may omit valuable details; separate detail-review references retained, V58.2 to assess real writing depth.',
            'Context never opens core gate, analysis attributed, historical proxy hints excluded.',
            'No fresh writing, real reader-quality or fidelity test yet.']}

class Tests(unittest.TestCase):
    def fixture(self):
        j={'event_key':'E1','article_id':'A-E1','role':'primary','tier':'essential','source_ids':[1],
            'identity_review_required':True,'article_identity_review_required':True,'information_review_required':False,'source_ownership_review_ids':[]}
        d={'id':'E1','claims':[{'claim_id':'C1','text':'渡輪停航','kind':'fact'}],
           'sources':[{'source_id':1,'level':'body','text':'渡輪停航，復航日期未定。','publisher':'Fixture','published_at':'2026-01-01','url':'https://example.com/a'}]}
        r={'id':'E1','sources':[{'source_id':1,'relation':'same_event'}],
           'claims':[{'claim_id':'C1','status':'supported_by_body','refs':[{'source_id':1,'polarity':'supports','quote':'渡輪停航，復航日期未定。'}]}]}
        route={'route':'assess_context','prior_flags':['original_identity_flag']}
        return j,d,r,route
    def test_supported_claim_not_publication(self):
        p=event_package(*self.fixture());self.assertTrue(p['draft_allowed']);self.assertTrue(p['identity_review_required']);self.assertFalse(p['publication_authorized']);self.assertEqual(len(p['core_material']),1)
    def test_shadow_blocks(self):
        j,d,r,t=self.fixture();t['route']='defer_unaccepted_shadow';p=event_package(j,d,r,t);self.assertFalse(p['draft_allowed']);self.assertEqual(p['core_material'],[])
    def test_unreviewed(self):
        j,d,r,t=self.fixture();p=event_package(j,d,None,t);self.assertEqual(p['state'],'pending_validity');self.assertFalse(p['draft_allowed'])
    def test_mixed_not_core(self):
        j,d,r,t=self.fixture();r['sources'][0]['relation']='mixed';p=event_package(j,d,r,t);self.assertFalse(p['draft_allowed']);self.assertEqual(p['blocked_source_ids'],[1])
    def test_unowned_claim(self):
        j,d,r,t=self.fixture();r['claims'][0]['refs'][0]['source_id']=9;self.assertRaises(ValueError,event_package,j,d,r,t)
    def test_wrong_excerpt(self):
        j,d,r,t=self.fixture();r['claims'][0]['refs'][0]['quote']='invented';self.assertRaises(ValueError,event_package,j,d,r,t)
    def test_no_core_from_context(self):
        j,d,r,t=self.fixture();r['claims'][0]['status']='unresolved';p=event_package(j,d,r,t);s=d['sources'][0]
        p['context_material'].append(material_ref('E1',s,'background',s['text']));self.assertFalse(p['draft_allowed']);self.assertFalse(p['context_material'][0]['core_event_evidence'])
    def test_analysis_attributed(self):
        j,d,r,t=self.fixture();s=d['sources'][0];m=material_ref('E1',s,'analysis',s['text']);self.assertTrue(m['attribution_required']);self.assertFalse(m['core_event_evidence'])
    def test_not_sampled(self):
        j,d,r,t=self.fixture();p=event_package(j,None,None,None);self.assertEqual(p['state'],'not_assessed');self.assertFalse(p['draft_allowed'])
    def test_detail_material_not_authorized(self):
        p=event_package(*self.fixture());self.assertFalse(p['detail_review_candidates'][0]['writer_evidence_authorized']);self.assertNotIn('text',p['detail_review_candidates'][0])
    def test_public_no_excerpt(self):
        p=event_package(*self.fixture());r=public({'events':{'E1':p},'held':[],'articles':[{'draft_allowed':True}],'original_integration_sha256':'fixture'})
        self.assertNotIn('渡輪停航',json.dumps(r,ensure_ascii=False))
    def test_context_foreign_article(self):
        j,d,r,t=self.fixture();p=event_package(j,d,r,t);other=copy.deepcopy(p);other['article_id']='A-E2'
        with self.assertRaises(ValueError):attach_context({'E1':p,'E2':other},[d],[{'id':'E1','selected_context':[{'event_id':'E2','source_id':1,'type':'background'}]}],[{'id':'E1','materials':[]}])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('validity-report','validity-checkpoint','recovery-report','scope-report','feedback-report','context-report','context-checkpoint','passive-report'):p.add_argument('--'+name)
    p.add_argument('--self-test',action='store_true');p.add_argument('--seal');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:
        with patch.object(base,'CACHE',CACHE):base.checkpoint('seal',a.seal)
    else:
        vc=Path('.v58_1_validity_input');bc=Path('.v58_1_context_input')
        restore(a.validity_checkpoint,vc);restore(a.context_checkpoint,bc)
        private=read(vc/'source-private-validity-input.json');vs=read(vc/'validity.json')
        bi=read(bc/'source-private-background-input.json');bs=read(bc/'background.json')
        raw,context,routes=replay(read(a.validity_report),private,vs,read(a.recovery_report),read(a.scope_report),read(a.feedback_report),read(a.context_report),bi,bs,read(a.passive_report))
        package=build(private,raw,context,routes,bi['tasks'])
        engine.atomic_json(CACHE/'source-private-writer-package.json',package)
        result=public(package);engine.atomic_json(REPORT,result)
        print(json.dumps(result['summary'],ensure_ascii=False))
