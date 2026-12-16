"""V58.2.31a: bounded fresh multi-source candidate acquisition, not event matching."""
import argparse, hashlib, json, unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
import extract_article as ex
import test_source_locator as locator
import test_writer_fresh_acquisition as acquisition

VERSION='58.2.31a'
ANCHORS=6
PER_ANCHOR=3
FLOOR=.12
# Metadata-only retrieval; relatedness and independence require later review.
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(raw): return hashlib.sha256(raw).hexdigest()
def stable(a): return digest(a['url'].encode())
def direct(a): return ex.allowed(a['url']) and not ex.google_url(a['url'])
def select(snapshot):
    at=datetime.fromisoformat(snapshot['collected_at'])
    need(at.tzinfo is not None,'Missing timezone')
    need(at>datetime.fromisoformat('2026-12-16T01:13:59+08:00'),'Not a new snapshot')
    rows=snapshot['articles'];need(isinstance(rows,list) and rows,'Empty census')
    seen=set()
    for a in rows:
        need(all(isinstance(a.get(k),str) for k in ('category','source','title','url','published_at','summary')),'Invalid metadata')
        need(a['url'].startswith(('http://','https://')) and a['url'] not in seen,'Duplicate or invalid URL')
        seen.add(a['url']);pub=datetime.fromisoformat(a['published_at'])
        need(pub.tzinfo is not None and at-timedelta(hours=36)<=pub<=at+timedelta(hours=1),'Invalid window')
    pool=[a for a in rows if direct(a)]
    # Rank anchors by whether another publisher has a lexical candidate, then stable URL hash.
    # Prefer category diversity, no substitutions after extraction.
    ranked=[]
    for a in pool:
        choices=[]
        for b in rows:
            if a['url']==b['url'] or locator.same_publisher(a['source'],b['source']): continue
            score=locator.similarity(a['title'],b['title'])
            if score>=FLOOR:
                choices.append((not direct(b),-score,stable(b),b))
        choices.sort(key=lambda x:x[:3])
        ranked.append((not bool(choices),stable(a),a,choices))
    ranked.sort(key=lambda x:x[:2])
    groups=[];used=set();cats=set()
    def add(entry):
        _,_,a,choices=entry
        if a['url'] in used:return
        selected=[a];scores=[None];publishers={locator.pub(a['source'])}
        for _,neg,_,b in choices:
            if b['url'] in used or locator.pub(b['source']) in publishers:continue
            selected.append(b);scores.append(-neg);publishers.add(locator.pub(b['source']))
            if len(selected)==PER_ANCHOR:break
        g={'group_id':f'M{len(groups)+1:02d}','members':[],'event_identity_reviewed':False}
        for i,(b,score) in enumerate(zip(selected,scores)):
            used.add(b['url'])
            g['members'].append({'candidate_id':f"{g['group_id']}-S{i+1}",'article':b,'title_similarity':score,'role':'anchor' if i==0 else 'retrieval_candidate'})
        groups.append(g);cats.add(a['category'])
    for entry in ranked:
        if len(groups)>=ANCHORS:break
        if entry[2]['category'] not in cats:add(entry)
    for entry in ranked:
        if len(groups)>=ANCHORS:break
        add(entry)
    return groups

def run(a):
    raw=Path(a.snapshot).read_bytes();snap=json.loads(raw)
    groups=select(snap)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    plan={'version':VERSION,'snapshot_sha256':digest(raw),'collected_at':snap['collected_at'],'snapshot_count':len(snap['articles']),'groups':groups,'source_authorized':False,'publication_authorized':False}
    (out/'candidate-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    rows=[];budget=acquisition.Budget()
    index=[x for x in snap['articles'] if direct(x)]
    def save(complete):
        data={'version':VERSION,'snapshot_sha256':digest(raw),'rows':rows,'complete':complete,'http_fetch_calls':budget.calls,'gemini_api_requests':0,'publication_authorized':False}
        tmp=out/'review.tmp';tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(out/'acquisition.json')
    save(False)
    ex.robots.cache_clear();ex.resolve_google.cache_clear()
    with patch.object(ex,'fetch_once',budget.fetch):
        for g in groups:
            for c in g['members']:
                if budget.calls>=acquisition.HTTP_LIMIT:
                    r={'candidate_id':c['candidate_id'],'article':c['article'],'status':'network_budget_exhausted','text':'','text_sha256':None,'characters':0,'source_evidence_authorized':False,'publication_authorized':False}
                else:r=acquisition.acquire(c,index,[])
                r['group_id']=g['group_id'];r['historical_overlap_review_pending']=True
                rows.append(r);save(False)
                print(c['candidate_id'],r['status'],r['characters'],flush=True)
    need(len(rows)==sum(len(g['members']) for g in groups),'Census mismatch')
    save(True)
    public={'version':VERSION,'snapshot_sha256':digest(raw),'snapshot_count':len(snap['articles']),'group_count':len(groups),'candidate_count':len(rows),'body_available':sum(r['status']=='article' for r in rows),'groups_with_multiple_bodies':sum(sum(r['group_id']==g['group_id'] and r['status']=='article' for r in rows)>=2 for g in groups),'status_counts':dict(Counter(r['status'] for r in rows)),'http_fetch_calls':budget.calls,'http_fetch_ceiling':acquisition.HTTP_LIMIT,'gemini_api_requests':0,'event_identity_reviewed':False,'publication_authorized':False}
    Path('writer-multisource-acquisition-report.json').write_text(json.dumps(public,indent=2),encoding='utf-8')

class Tests(unittest.TestCase):
    def fixture(self):
        def row(i,p,title,cat='world'):
            return dict(category=cat,source=p,title=title,url='https://bbc.co.uk/news/'+str(i),published_at='2026-12-17T00:00:00+00:00',summary='')
        return {'collected_at':'2026-12-17T01:00:00+00:00','articles':[row(1,'BBC','Harbor bridge opening announced'),row(2,'CNA','Harbor bridge opening delayed'),row(3,'BBC News','Harbor bridge opening tomorrow'),row(4,'Reuters','Harbor bridge traffic update'),row(5,'AP','Unrelated music album','arts')]}
    def test_order(self):
        s=self.fixture();a=select(s);s['articles'].reverse();self.assertEqual(a,select(s))
    def test_caps(self):
        g=select(self.fixture());self.assertLessEqual(len(g),ANCHORS);self.assertTrue(all(len(x['members'])<=PER_ANCHOR for x in g))
    def test_unique(self):
        members=[m['article']['url'] for g in select(self.fixture()) for m in g['members']];self.assertEqual(len(members),len(set(members)))
    def test_publishers(self):
        for g in select(self.fixture()):
            p=[locator.pub(m['article']['source']) for m in g['members']];self.assertEqual(len(p),len(set(p)))
    def test_no_identity_claim(self):
        self.assertTrue(all(not g['event_identity_reviewed'] for g in select(self.fixture())))
    def test_old_snapshot(self):
        s=self.fixture();s['collected_at']='2026-12-15T00:00:00+00:00'
        with self.assertRaises(ValueError):select(s)
    def test_duplicate(self):
        s=self.fixture();s['articles'].append(s['articles'][0])
        with self.assertRaises(ValueError):select(s)
    def test_old_article(self):
        s=self.fixture();s['articles'][0]['published_at']='2026-12-01T00:00:00+00:00'
        with self.assertRaises(ValueError):select(s)
    def test_category(self):
        self.assertEqual({g['members'][0]['article']['category'] for g in select(self.fixture())},{'world','arts'})
    def test_no_direct(self):
        s=self.fixture()
        for i,a in enumerate(s['articles']):a['url']='https://news.google.com/rss/articles/'+str(i)
        self.assertEqual(select(s),[])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--snapshot');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Multisource preparation failed:',type(e).__name__);raise SystemExit(1)
