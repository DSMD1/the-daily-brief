"""V57.8.1 offline cross-day candidate retrieval; not semantic identity or publication."""
import argparse, hashlib, json, math, tempfile, unittest
from collections import Counter
from datetime import date,timedelta
from pathlib import Path
from urllib.parse import urlsplit
from evidence_selection_rules import terms

VERSION='57.8.1'
REPORT=Path('historical-event-index-report.json')
BASE='d5673f5bf36146e718eacfc9dd6f28525ce03d1a'
# Git blob IDs of the 18 editions at the reviewed base. No latest.json alias.
BLOBS={
'2026-11-27':'4e07157c7ccee95d60167054cf1889d7e1c6342d',
'2026-11-28':'125029e1f28fac7d707ffebb86ae1f861d696e17',
'2026-11-29':'7e36837835e2396c44ff4fe71fba467703b051cd',
'2026-11-30':'d26549d13d45fb447b769e8069fb1123a75e81ab',
'2026-12-01':'1fd2c17bca0611fa401b8bc86cc1c0497149c73e',
'2026-12-02':'d221c621c085f5e75c762e6189f3dbd10cf0f1f0',
'2026-12-03':'3fbffc008cb1096bc0373c697efed5ea30b57307',
'2026-12-04':'24307a170781ee1f10a8e3b5e17029bd5ec8f277',
'2026-12-05':'392f1df001287bcd5ad9395a8ce5ac6fc7a967ae',
'2026-12-06':'4dcb3d6620cd75d9d28eb6c16bf9e73a3a753607',
'2026-12-07':'83fa1924904216b612fab1967ed742e7ad3e42e9',
'2026-12-08':'979768cd64b361686a712a3b5ae00374824f5b40',
'2026-12-09':'45c7c403a4eac9fd2021040b69642c836b523eff',
'2026-12-10':'824a01a43fa43e5374212823e59b1588893fb858',
'2026-12-11':'37d00a6e41547ce8c7e396c58d28480eb8952f36',
'2026-12-12':'6a10b757a529a37bf8ff0f7dd95e599b174058e2',
'2026-12-13':'97e6863c37db249fdd4fda8ebaa0f00e72579118',
'2026-12-14':'0ed1e6312a9116f9765447eb8f1edd042cc1f083'}
# Purpose-selected title-level retrieval hypotheses, not factual or semantic gold.
# Ordinals refer only to pinned edition files. Candidate IDs are content-based.
CASES=[
('2026-11-28',8,'2026-11-27',7,'possible_restatement'),
('2026-11-29',3,'2026-11-28',4,'possible_restatement'),
('2026-11-30',1,'2026-11-29',5,'related_development'),
('2026-12-01',7,'2026-11-30',2,'related_development'),
('2026-12-02',1,'2026-12-01',1,'related_development'),
('2026-12-04',5,'2026-12-02',10,'related_development'),
('2026-12-06',3,'2026-11-27',4,'related_development_long_gap'),
('2026-12-07',5,'2026-12-06',3,'possible_restatement'),
('2026-12-09',7,'2026-12-08',12,'related_development'),
('2026-12-10',10,'2026-12-09',3,'possible_restatement'),
('2026-12-12',3,'2026-12-11',1,'related_development'),
('2026-12-14',1,'2026-12-13',2,'related_development')]
CONTROLS=[
('2026-11-29',8,'2026-11-28',6,'different_data_incidents'),
('2026-12-03',6,'2026-12-03',4,'same_day_excluded'),
('2026-12-05',5,'2026-12-03',6,'different_data_incidents'),
('2026-12-09',1,'2026-11-30',2,'different_elections'),
('2026-12-13',5,'2026-12-12',7,'different_data_incidents'),
('2026-12-14',4,'2026-12-13',2,'shared_summit_not_same_action'),
('2026-12-14',9,'2026-12-05',3,'shared_region_not_same_episode'),
('2026-12-14',13,'2026-12-09',2,'shared_technology_not_same_action')]

def need(ok,msg):
    if not ok:raise ValueError(msg)

def canonical(o):return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()

def url_key(u):
    p=urlsplit(u)
    need(p.scheme in ('http','https') and bool(p.hostname) and not p.username and not p.password,'Invalid historical source URL')
    # Preserve query parameters: two articles may differ only in the query.
    return (p.scheme.lower(),p.netloc.lower(),p.path,p.query)

def ingest(d,origin):
    day=d['date'];need(date.fromisoformat(day).isoformat()==day,'Invalid edition date')
    need(isinstance(d['stories'],list),'Invalid edition stories')
    rows=[];seen=set()
    for n,s in enumerate(d['stories'],1):
        need(isinstance(s.get('title'),str) and s['title'].strip(),'Missing article title')
        need(isinstance(s.get('summary'),str),'Missing article summary')
        need(isinstance(s.get('sources'),list) and bool(s['sources']),'Missing source provenance')
        ss=[]
        for a in s['sources']:
            need(isinstance(a.get('url'),str),'Missing source URL');url_key(a['url'])
            ss.append({'name':a.get('name'),'url':a['url'],'published_at':a.get('published_at')})
        digest=sha(canonical(s));key='H-'+day+'-'+digest[:24]
        need(key not in seen,'Duplicate historical record');seen.add(key)
        rows.append({'record_id':key,'edition_date':day,'ordinal':n,'origin_blob':origin,'record_sha256':digest,
                     'title':s['title'],'summary':s['summary'],'sources':ss,
                     'publication_state':'legacy_published','record_type':'article_proxy',
                     'event_id':None,'event_at':None,'evidence_status':'unverified_legacy_generated',
                     'core_event_evidence':False})
    return rows

def load(folder):
    archive=json.loads((folder/'archive.json').read_text())
    need(isinstance(archive,list) and set(BLOBS)<=set(archive),'Pinned edition absent from archive index')
    rows=[];manifest=[]
    for day,expected in sorted(BLOBS.items()):
        raw=(folder/(day+'.json')).read_bytes()
        need(blob(raw)==expected,'Frozen edition changed: '+day)
        d=json.loads(raw);need(d['date']==day,'Edition date mismatch')
        rr=ingest(d,expected);rows+=rr
        manifest.append({'date':day,'blob_sha1':expected,'sha256':sha(raw),'records':len(rr)})
    need(len({r['record_id'] for r in rows})==len(rows),'Historical ID collision')
    return rows,manifest

def features(r):
    return {'title':terms(r['title']),'summary':terms(r['summary']),
            'urls':{url_key(s['url']) for s in r['sources']}}

def cosine(a,b,idf):
    if not a or not b:return 0.0
    weight=lambda x:idf.get(x,1.0)**2
    return sum(weight(x) for x in a&b)/math.sqrt(sum(weight(x) for x in a)*sum(weight(x) for x in b))

def rank(query,history,feat,mode):
    need(mode in ('title','title_summary'),'Invalid retrieval mode')
    prior=[r for r in history if r['edition_date']<query['edition_date']]
    q=feat[query['record_id']]
    # IDF only sees prior editions. Never look ahead or use the same edition.
    df=Counter()
    for r in prior:
        f=feat[r['record_id']];df.update(f['title'] if mode=='title' else f['title']|f['summary'])
    idf={w:1+math.log((1+len(prior))/(1+n)) for w,n in df.items()}
    result=[]
    for r in prior:
        f=feat[r['record_id']]
        tt=cosine(q['title'],f['title'],idf)
        score=tt
        if mode=='title_summary':
            score=0.65*tt+0.15*cosine(q['title'],f['summary'],idf)+0.15*cosine(q['summary'],f['title'],idf)+0.05*cosine(q['summary'],f['summary'],idf)
        shared=len(q['urls']&f['urls'])
        # Shared URL is a retrieval signal, never proof of same event or novelty.
        if shared:score+=1
        if score>0:
            result.append({'record_id':r['record_id'],'edition_date':r['edition_date'],'score':round(score,8),
                           'shared_source_urls':shared,'title_overlap':len(q['title']&f['title']),
                           'relationship':'unassessed_candidate','core_event_evidence':False})
    return sorted(result,key=lambda x:(-x['score'],-date.fromisoformat(x['edition_date']).toordinal(),x['record_id']))

def evaluate(rows,manifest):
    by={(r['edition_date'],r['ordinal']):r for r in rows}
    feat={r['record_id']:features(r) for r in rows}
    modes=('title','title_summary');ranked={m:{} for m in modes};queries=[]
    for r in rows:
        k=r['record_id'];out={'record_id':k,'edition_date':r['edition_date'],'prior_records':sum(x['edition_date']<r['edition_date'] for x in rows),'modes':{}}
        for m in modes:
            a=rank(r,rows,feat,m);ranked[m][k]=a
            need(all(x['edition_date']<r['edition_date'] for x in a),'Future or same-day leak')
            out['modes'][m]={'candidate_count':len(a),'top10':a[:10]}
        queries.append(out)
    results=[]
    for label,cases in [('plausible_pair',CASES),('challenge_control',CONTROLS)]:
        for qd,qn,hd,hn,kind in cases:
            q=by[qd,qn];p=by[hd,hn];positions={}
            for m in modes:
                positions[m]=next((n for n,x in enumerate(ranked[m][q['record_id']],1) if x['record_id']==p['record_id']),None)
            results.append({'case_type':label,'hypothesis':kind,'query_id':q['record_id'],'prior_id':p['record_id'],
                            'days_between':(date.fromisoformat(qd)-date.fromisoformat(hd)).days,'ranks':positions})
    summary={}
    for m in modes:
        pos=[r['ranks'][m] for r in results if r['case_type']=='plausible_pair']
        neg=[r['ranks'][m] for r in results if r['case_type']=='challenge_control' and r['days_between']>0]
        counts=[len(ranked[m][r['record_id']]) for r in rows if r['edition_date']!=min(BLOBS)]
        summary[m]={'plausible_pairs':len(pos),'plausible_in_top5':sum(x is not None and x<=5 for x in pos),
                    'plausible_in_top10':sum(x is not None and x<=10 for x in pos),
                    'plausible_any_rank':sum(x is not None for x in pos),
                    'prior_day_controls':len(neg),'controls_in_top5':sum(x is not None and x<=5 for x in neg),
                    'controls_in_top10':sum(x is not None and x<=10 for x in neg),
                    'queries_without_candidates':sum(x==0 for x in counts),'max_candidates':max(counts,default=0)}
    # No generated summaries copied into public diagnostic output; input record hash preserves provenance.
    return {'version':VERSION,'complete':True,'base_commit':BASE,'manifest':manifest,
            'record_count':len(rows),'edition_count':len(manifest),'input_sha256':sha(canonical(manifest)),
            'index_records':[{k:v for k,v in r.items() if k not in ('summary',)} for r in rows],
            'queries':queries,'benchmark':results,'summary':summary,'api_requests':0,'external_searches':0,
            'semantic_relationships_accepted':0,'publication_authorized':False,'production_plan_changed':False,
            'limitations':['Legacy V1 generated article proxies, not verified independent events or unpublished V2 catalog.',
                'Content-derived record ID changes if an edition record changes; no permanent event identity yet.',
                'Purpose-selected pair hypotheses and challenge controls are not complete ground truth or precision/recall.',
                'No semantic decisions, no automatic duplicate suppression or ranking changes; no match is not proof of unrelatedness.',
                'Title+summary is a retrieval comparison, not permission to treat generated text as evidence.',
                'No permanent registry, lifecycle, external research or future-day data; later semantic matching required.']}

class Tests(unittest.TestCase):
    def fixture(self):
        def edition(day,title,summary,url):
            return ingest({'date':day,'stories':[{'title':title,'summary':summary,'sources':[{'name':'Fixture','url':url}]}]},'fixture')[0]
        a=edition('2026-01-01','港口渡輪服務安排','臨時航班時間','https://example.com/a?x=1')
        b=edition('2026-01-02','港口渡輪服務更新','臨時航班時間更改','https://example.com/a?x=1')
        c=edition('2026-01-02','港口渡輪服務更新','另一個安排','https://example.com/a?x=2')
        d=edition('2026-01-03','港口渡輪服務安排','臨時航班時間','https://example.com/a?x=1')
        return a,b,c,d
    def test_prior_only(self):
        a,b,c,d=self.fixture();rows=[a,b,c,d];f={r['record_id']:features(r) for r in rows}
        for mode in ('title','title_summary'):
            self.assertEqual([x['record_id'] for x in rank(b,rows,f,mode)],[a['record_id']])
            self.assertEqual(rank(a,rows,f,mode),[])
    def test_no_future_idf_leak(self):
        a,b,c,d=self.fixture();f={r['record_id']:features(r) for r in (a,b,c,d)}
        self.assertEqual(rank(b,[a,b],f,'title_summary'),rank(b,[a,b,c,d],f,'title_summary'))
    def test_url_query_preserved(self):
        self.assertNotEqual(url_key('https://example.com/a?id=1'),url_key('https://example.com/a?id=2'))
    def test_url_only_candidate_not_identity(self):
        a,b,_,_=self.fixture();b.update(title='無關',summary='無關')
        f={r['record_id']:features(r) for r in (a,b)}
        v=rank(b,[a,b],f,'title')[0];self.assertEqual(v['shared_source_urls'],1)
        self.assertEqual(v['relationship'],'unassessed_candidate');self.assertFalse(v['core_event_evidence'])
    def test_record_id_content_based(self):
        d={'date':'2026-01-01','stories':[{'title':x,'summary':'fixture','sources':[{'url':'https://example.com/'+x}]} for x in ('a','b')]}
        a=ingest(d,'first');d['stories'].reverse();b=ingest(d,'second')
        self.assertEqual({x['record_id'] for x in a},{x['record_id'] for x in b})
        self.assertIsNone(a[0]['event_id']);self.assertFalse(a[0]['core_event_evidence'])
    def test_duplicate_rejected(self):
        s={'title':'fixture','summary':'fixture','sources':[{'url':'https://example.com/a'}]}
        with self.assertRaises(ValueError):ingest({'date':'2026-01-01','stories':[s,s]},'fixture')
    def test_missing_provenance(self):
        with self.assertRaises(ValueError):ingest({'date':'2026-01-01','stories':[{'title':'fixture','summary':'fixture','sources':[]}]},'fixture')
    def test_frozen_input_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'archive.json').write_text(json.dumps(list(BLOBS)));(p/'2026-11-27.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'Frozen edition changed'):load(p)
    def test_summary_can_retrieve_without_title_match(self):
        a,b,_,_=self.fixture();a.update(title='獨立題目',summary='港口渡輪服務更新')
        b.update(title='港口渡輪服務更新',summary='其他',sources=[{'url':'https://example.com/other'}])
        f={r['record_id']:features(r) for r in (a,b)}
        self.assertEqual(rank(b,[a,b],f,'title'),[])
        self.assertEqual(rank(b,[a,b],f,'title_summary')[0]['record_id'],a['record_id'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--data-dir',default='data');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        rows,manifest=load(Path(a.data_dir));out=evaluate(rows,manifest)
        REPORT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'record_count':out['record_count'],'edition_count':out['edition_count'],'summary':out['summary']},ensure_ascii=False))
