"""V58.2.31b: frozen editorial candidate acquisition, no model calls."""
import argparse, hashlib, json, unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
import extract_article as ex
import test_writer_fresh_acquisition as ac
import test_source_locator as locator

VERSION='58.2.31b'
RAW_PIN='b9e959a05e14fa67401eb902a50d57e39a97c70abd838cb2b26795985daeb3ac'
PLAN_BLOB='eb4d197589d55fa618efcbe003cb457ea8fc3ccd'
OLD_PIN='3c7c10f676331056ece883b03a1c92b1498f217286b9f025f493a7947c65da7e'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def blob(raw): return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()
def pinned(path,pin,git=False):
    raw=Path(path).read_bytes()
    need((blob(raw) if git else sha(raw))==pin,'Pinned input mismatch')
    return json.loads(raw)
def prepare(snap,plan,expected_groups=6,expected_count=15):
    need(plan['version']==VERSION and plan['snapshot_sha256']==RAW_PIN and plan['publication_authorized'] is False,'Plan identity mismatch')
    groups=plan['groups'];need(len(groups)==expected_groups,'Group census mismatch')
    seen=set();urls=set();out=[]
    for i,g in enumerate(groups,1):
        gid=f'T{i:02d}'
        need(g['id']==gid and 2<=len(g['members'])<=4,'Group identity mismatch')
        need(g['members'][0]['role']=='anchor' and sum(m['role']=='anchor' for m in g['members'])==1,'Anchor mismatch')
        pubs=set();positives=0
        for k,m in enumerate(g['members'],1):
            cid=f'{gid}-S{k}'
            idx=m['snapshot_index']
            need(type(idx) is int and 0<=idx<len(snap['articles']) and idx not in seen,'Snapshot index mismatch')
            a=snap['articles'][idx]
            need(m['candidate_id']==cid and all(m[x]==a[x] for x in ('url','title','source')),'Frozen metadata mismatch')
            need(a['url'] not in urls and ex.allowed(a['url']) and not ex.google_url(a['url']),'Direct URL required')
            role=m['role'];need(role in ('anchor','same_event_candidate','distinct_event_control'),'Invalid role')
            if role!='distinct_event_control':
                positives+=1;pubs.add(locator.pub(a['source']))
            seen.add(idx);urls.add(a['url'])
            out.append({'candidate_id':cid,'group_id':gid,'metadata_role':role,'snapshot_index':idx,'article':a})
        need(positives>=2 and len(pubs)>=2,'Insufficient candidate publisher diversity')
    need(len(out)==expected_count,'Candidate census mismatch')
    return out
def reuse(c,old):
    matches=[r for r in old['rows'] if r['article']['url']==c['article']['url'] and r['article']['title']==c['article']['title'] and r['article']['source']==c['article']['source']]
    need(len(matches)<=1,'Ambiguous old source')
    if not matches:return None
    r=matches[0]
    if r['status']!='article':return None
    need(r['text_sha256']==sha(r['text'].encode()) and r['characters']==len(r['text']),'Prior body integrity mismatch')
    return {**r,'previous_candidate_id':r['candidate_id'],'candidate_id':c['candidate_id'],'reused_frozen_body':True}
def metrics(rows,complete,calls):
    group_ids={r['group_id'] for r in rows}
    return {'version':VERSION,'candidate_count':15,'observed_candidates':len(rows),'acquisition_complete':complete,'group_count':len(group_ids),'body_available':sum(r['status']=='article' for r in rows),'groups_with_multiple_candidate_bodies':sum(sum(r['group_id']==g and r['metadata_role']!='distinct_event_control' and r['status']=='article' for r in rows)>=2 for g in group_ids),'status_counts':dict(Counter(r['status'] for r in rows)),'reused_frozen_bodies':sum(r.get('reused_frozen_body',False) for r in rows),'http_fetch_calls':calls,'http_fetch_ceiling':ac.HTTP_LIMIT,'gemini_api_requests':0,'event_identity_reviewed':False,'publication_authorized':False}
def run(a):
    snap=pinned(a.snapshot,RAW_PIN);plan=pinned(a.plan,PLAN_BLOB,True);old=pinned(a.old,OLD_PIN)
    need(old['version']=='58.2.31a' and old['complete'] is True and old['publication_authorized'] is False,'Prior acquisition mismatch')
    candidates=prepare(snap,plan)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    rows=[];budget=ac.Budget()
    def save(complete):
        report={'version':VERSION,'snapshot_sha256':RAW_PIN,'plan_blob':PLAN_BLOB,'prior_acquisition_sha256':OLD_PIN,'rows':rows,'metrics':metrics(rows,complete,budget.calls)}
        tmp=out/'review.tmp';tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(out/'targeted-acquisition.json')
    save(False)
    ex.robots.cache_clear();ex.resolve_google.cache_clear()
    with patch.object(ex,'fetch_once',budget.fetch):
        for c in candidates:
            r=reuse(c,old)
            if r is None:
                if budget.calls>=ac.HTTP_LIMIT:
                    r={'candidate_id':c['candidate_id'],'article':c['article'],'status':'network_budget_exhausted','text':'','text_sha256':None,'characters':0}
                else:r=ac.acquire(c,[],[])
                r['reused_frozen_body']=False
            r.update(group_id=c['group_id'],metadata_role=c['metadata_role'],snapshot_index=c['snapshot_index'],event_identity_reviewed=False,source_independence_reviewed=False,historical_overlap_review_pending=True,source_evidence_authorized=False,publication_authorized=False)
            rows.append(r);save(False)
            print(c['candidate_id'],r['status'],r['characters'],flush=True)
    need(len(rows)==15,'Incomplete census')
    save(True)
    Path('writer-targeted-multisource-test-report.json').write_text(json.dumps(metrics(rows,True,budget.calls),indent=2),encoding='utf-8')
class Tests(unittest.TestCase):
    def fixture(self):
        rows=[{'source':'BBC','url':'https://bbc.co.uk/news/a','title':'A'},{'source':'CNA','url':'https://www.channelnewsasia.com/a','title':'B'}]
        m=[dict(a,snapshot_index=i,candidate_id=f'T01-S{i+1}',role='anchor' if i==0 else 'same_event_candidate') for i,a in enumerate(rows)]
        return {'articles':rows},{'version':VERSION,'snapshot_sha256':RAW_PIN,'publication_authorized':False,'groups':[{'id':'T01','members':m}]}
    def test_plan(self):
        s,p=self.fixture();self.assertEqual(len(prepare(s,p,1,2)),2)
    def test_wrong_title(self):
        s,p=self.fixture();p['groups'][0]['members'][0]['title']='wrong'
        with self.assertRaises(ValueError):prepare(s,p,1,2)
    def test_duplicate(self):
        s,p=self.fixture();p['groups'][0]['members'][1]['snapshot_index']=0
        with self.assertRaises(ValueError):prepare(s,p,1,2)
    def test_aggregator(self):
        s,p=self.fixture();u='https://news.google.com/rss/articles/a';s['articles'][0]['url']=u;p['groups'][0]['members'][0]['url']=u
        with self.assertRaises(ValueError):prepare(s,p,1,2)
    def test_control_not_positive(self):
        s,p=self.fixture();p['groups'][0]['members'][1]['role']='distinct_event_control'
        with self.assertRaises(ValueError):prepare(s,p,1,2)
    def test_no_authorization(self):
        self.assertFalse(metrics([],False,0)['publication_authorized'])
    def test_reuse(self):
        s,p=self.fixture();c=prepare(s,p,1,2)[0];r={'article':c['article'],'candidate_id':'M01-S1','status':'article','text':'body','characters':4,'text_sha256':sha(b'body')}
        self.assertTrue(reuse(c,{'rows':[r]})['reused_frozen_body'])
    def test_bad_reuse(self):
        s,p=self.fixture();c=prepare(s,p,1,2)[0];r={'article':c['article'],'status':'article','text':'body','characters':4,'text_sha256':'wrong'}
        with self.assertRaises(ValueError):reuse(c,{'rows':[r]})
    def test_no_failed_reuse(self):
        s,p=self.fixture();c=prepare(s,p,1,2)[0];self.assertIsNone(reuse(c,{'rows':[{'article':c['article'],'status':'paywall_declared'}]}))
    def test_control_not_counted(self):
        r={'group_id':'T01','status':'article','metadata_role':'anchor'}
        self.assertEqual(metrics([r,{**r,'metadata_role':'distinct_event_control'}],False,0)['groups_with_multiple_candidate_bodies'],0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--snapshot');p.add_argument('--plan');p.add_argument('--old');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Targeted acquisition failed:',type(e).__name__);raise SystemExit(1)
