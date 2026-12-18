"""V58.2.1 offline detail-review preparation. No semantic authorization or writing."""
import argparse, copy, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_source_validity as validity
import test_writer_handoff as handoff

VERSION='58.2.1'
CASES=('E032','E038','E064','E023','E033','E069')
PACKAGE_HASH='9478988746c8df2b2b0a04ff3bd5d9d6ee9f6d476cfd49649110372fdf3865c6'
CACHE=Path('.v58_2_1_cache')
REPORT=Path('writer-detail-preparation-report.json')
need=validity.need
sha=validity.sha
canonical=validity.canonical

def prepare_event(p,d):
    k=p['event_key']
    need(p['role']=='primary' and p['state']=='core_supported_candidate' and p['draft_allowed'] is True,'Not eligible primary')
    need(p['publication_authorized'] is False and d['id']==k,'Event mismatch')
    need([s['source_id'] for s in d['sources']]==p['source_ids'],'Source ownership mismatch')
    sources={s['source_id']:s for s in d['sources']}
    need(len(sources)==len(d['sources']),'Duplicate source')
    core=p['core_material']
    need(bool(core),'Missing core')
    for m in core:
        i=m['source_id']
        need(i in sources and i not in p['blocked_source_ids'] and sources[i]['level']=='body','Invalid core source')
        need(m['event_key']==k and m['type']=='core_claim_support' and m['text'] in sources[i]['text'] and sha(m['text'].encode())==m['text_sha256'],'Core mismatch')
    rows=[];seen=set()
    for ref in p['detail_review_candidates']:
        i=ref['source_id']
        need(ref['event_key']==k and i in sources and i not in seen and i not in p['blocked_source_ids'],'Invalid detail owner')
        need(ref['requires_detail_review'] is True and ref['writer_evidence_authorized'] is False,'Unexpected detail authority')
        s=sources[i];body=s['text']
        need(s['level']=='body' and len(body)==ref['characters'] and sha(body.encode())==ref['text_sha256'],'Detail body mismatch')
        seen.add(i)
        spans=[]
        # Existing indexed span method preserves overlapping exact text.
        # Do not remove candidates solely for sharing a core fragment.
        for idx,q in validity.span_table(s).items():
            need(q in body and bool(q.strip()),'Invalid span')
            spans.append({'span_id':idx,'text':q,'text_sha256':sha(q.encode()),
                'already_in_core':any(m['source_id']==i and q in m['text'] for m in core),
                'writer_evidence_authorized':False})
        rows.append({'event_key':k,'source_id':i,'publisher':s['publisher'],'published_at':s['published_at'],
                     'title':s['title'],'url':s['url'],'body_sha256':ref['text_sha256'],
                     'characters':len(body),'spans':spans,'requires_semantic_review':True})
    return {'event_key':k,'article_id':p['article_id'],'core_material':copy.deepcopy(core),
            'context_material':copy.deepcopy(p['context_material']),'claims':copy.deepcopy(p['claims']),
            'prior_flags':copy.deepcopy(p['prior_flags']),'detail_sources':rows,
            'publication_authorized':False,'writer_executed':False}

def prepare(package,private):
    need(sha(canonical(package))==PACKAGE_HASH,'Pinned writer package mismatch')
    need(package['version']=='58.1' and package['publication_authorized'] is False and package['writer_executed'] is False and package['historical_materials']==[],'Unsafe package')
    need(len(package['articles'])==89 and len(package['events'])==93 and len(package['held'])==9,'Plan census mismatch')
    need(sha(canonical(private['integration_report']))==package['original_integration_sha256'],'Original plan mismatch')
    by={d['id']:d for d in private['data']}
    need(len(by)==len(private['data'])==12,'Frozen sample mismatch')
    articles={a['primary_event']:a for a in package['articles'] if a['draft_allowed']}
    need(set(articles)==set(CASES),'Candidate set mismatch')
    tasks=[]
    for k in CASES:
        p=package['events'][k];a=articles[k]
        need(a['article_id']==p['article_id'] and a['publication_authorized'] is False,'Article mismatch')
        t=prepare_event(p,by[k])
        t['article_plan']=copy.deepcopy(a)
        tasks.append(t)
    return {'version':VERSION,'package_sha256':PACKAGE_HASH,
            'original_integration_sha256':package['original_integration_sha256'],
            'tasks':tasks,'publication_authorized':False,'writer_executed':False}

def public(prepared):
    rows=[]
    for t in prepared['tasks']:
        rows.append({'event_key':t['event_key'],'article_id':t['article_id'],
                     'core_material_count':len(t['core_material']),'context_material_count':len(t['context_material']),
                     'unready_supplement_ids':t['article_plan']['unready_supplement_ids'],
                     'sources':[{'source_id':s['source_id'],'body_sha256':s['body_sha256'],
                                 'characters':s['characters'],'span_count':len(s['spans']),
                                 'span_characters':sum(len(q['text']) for q in s['spans']),
                                 'already_in_core_count':sum(q['already_in_core'] for q in s['spans'])}
                                for s in t['detail_sources']]})
    return {'version':VERSION,'complete':True,'package_sha256':prepared['package_sha256'],
            'original_integration_sha256':prepared['original_integration_sha256'],
            'prepared_sha256':sha(canonical(prepared)),'events':rows,
            'summary':{'articles':len(rows),'detail_sources':sum(len(r['sources']) for r in rows),
                       'candidate_spans':sum(s['span_count'] for r in rows for s in r['sources']),
                       'candidate_span_characters':sum(s['span_characters'] for r in rows for s in r['sources'])},
            'api_requests':0,'external_searches':0,'new_extractions':0,'writer_executed':False,
            'semantic_scope_reviewed':False,'publication_authorized':False,'original_plan_unchanged':True,
            'limitations':['Exact span membership and hashes do not establish semantic scope or truth.',
                           'Only six original primary draft candidates. Unready supplements not promoted.',
                           'All detail spans remain unauthorized until semantic review. No writing quality conclusion.']}

class Tests(unittest.TestCase):
    def fixture(self):
        body='The ferry service was suspended on Monday. The operator announced a replacement bus.'
        s={'source_id':1,'level':'body','text':body,'publisher':'Fixture','title':'Ferry','published_at':'2026-12-01','url':'https://example.test'}
        q='The ferry service was suspended on Monday.'
        p={'event_key':'E1','article_id':'A1','role':'primary','state':'core_supported_candidate','draft_allowed':True,
           'publication_authorized':False,'source_ids':[1],'blocked_source_ids':[],
           'core_material':[{'event_key':'E1','source_id':1,'type':'core_claim_support','text':q,'text_sha256':sha(q.encode())}],
           'context_material':[],'claims':[],'prior_flags':['fixture'],
           'detail_review_candidates':[{'event_key':'E1','source_id':1,'characters':len(body),'text_sha256':sha(body.encode()),
                                        'requires_detail_review':True,'writer_evidence_authorized':False}]}
        return p,{'id':'E1','sources':[s]}
    def test_spans_exact_and_not_authorized(self):
        p,d=self.fixture();t=prepare_event(p,d)
        self.assertTrue(t['detail_sources'][0]['spans'])
        for q in t['detail_sources'][0]['spans']:
            self.assertIn(q['text'],d['sources'][0]['text']);self.assertFalse(q['writer_evidence_authorized'])
        self.assertEqual(t['core_material'],p['core_material'])
        self.assertEqual(t['prior_flags'],p['prior_flags'])
    def test_body_drift(self):
        p,d=self.fixture();d['sources'][0]['text']+=' Changed.'
        with self.assertRaises(ValueError):prepare_event(p,d)
    def test_foreign_source(self):
        p,d=self.fixture();p['detail_review_candidates'][0]['source_id']=2
        with self.assertRaises(ValueError):prepare_event(p,d)
    def test_blocked_source(self):
        p,d=self.fixture();p['blocked_source_ids']=[1]
        with self.assertRaises(ValueError):prepare_event(p,d)
    def test_unready(self):
        p,d=self.fixture();p['draft_allowed']=False
        with self.assertRaises(ValueError):prepare_event(p,d)
    def test_authority_not_promoted(self):
        p,d=self.fixture();p['detail_review_candidates'][0]['writer_evidence_authorized']=True
        with self.assertRaises(ValueError):prepare_event(p,d)
    def test_public_metadata_only(self):
        p,d=self.fixture();t=prepare_event(p,d);t['article_plan']={'unready_supplement_ids':['E2']}
        result=public({'tasks':[t],'package_sha256':'fixture','original_integration_sha256':'fixture'})
        self.assertNotIn('ferry',json.dumps(result).lower())
        self.assertEqual(result['events'][0]['unready_supplement_ids'],['E2'])
        self.assertFalse(result['semantic_scope_reviewed'])
    def test_duplicate_reference(self):
        p,d=self.fixture();p['detail_review_candidates']*=2
        with self.assertRaises(ValueError):prepare_event(p,d)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--writer-checkpoint');p.add_argument('--validity-checkpoint')
    p.add_argument('--self-test',action='store_true');p.add_argument('--seal')
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:
        with patch.object(base,'CACHE',CACHE):base.checkpoint('seal',a.seal)
    else:
        w=Path('.v58_2_writer_input');v=Path('.v58_2_validity_input')
        handoff.restore(a.writer_checkpoint,w);handoff.restore(a.validity_checkpoint,v)
        data=prepare(handoff.read(w/'source-private-writer-package.json'),handoff.read(v/'source-private-validity-input.json'))
        engine.atomic_json(CACHE/'source-private-writer-detail-preparation.json',data)
        result=public(data);engine.atomic_json(REPORT,result)
        print(json.dumps(result['summary']))
