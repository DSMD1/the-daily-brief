"""V56 diagnostic only: match selected seed stories to direct URLs in fresh RSS pool.
No Gemini, no publication, no changes to production checkpoints.
"""
import json, re, unittest
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from extract_article import allowed, extract, tokens

STOP=set('the a an of in on to for and or is are was were with from by as at after over says said news latest update updates live new'.split())
ALIASES={'bbc news':'bbc','bbc':'bbc','香港電台':'rthk','rthk':'rthk','channel news asia':'cna','channel newsasia':'cna','cna':'cna'}
def publisher(a):
    s=' '.join(re.findall(r'\w+',a.get('source','').casefold())); return ALIASES.get(s,s)
def words(s): return tokens(s)-STOP

def match(a,b):
    if a['url']==b['url'] or not allowed(b['url']): return 0
    try:
        h=abs((datetime.fromisoformat(a['published_at'])-datetime.fromisoformat(b['published_at'])).total_seconds())/3600
    except (ValueError,TypeError,KeyError): return 0
    if h>36: return 0
    x,y=words(a['title']),words(b['title']); overlap=len(x&y)
    if min(len(x),len(y))<4 or overlap<4: return 0
    if set(re.findall(r'\d+',a['title']))!=set(re.findall(r'\d+',b['title'])): return 0
    j=overlap/len(x|y); containment=overlap/min(len(x),len(y))
    # Candidate suggestions only; no automatic event merge or assertion of independence.
    return round(j,3) if j>=.55 and containment>=.72 else 0

def rank(seed,pool):
    rows=[]; seen=set()
    for b in pool:
        score=match(seed,b)
        if score: rows.append((score,b))
    rows.sort(key=lambda x:(publisher(x[1])!=publisher(seed),x[0]),reverse=True)
    out=[]
    for score,b in rows:
        p=publisher(b)
        if p in seen: continue
        seen.add(p); out.append((score,b))
        if len(out)==3: break
    return out

def metadata(a): return {k:a.get(k,'') for k in ('title','source','url','published_at','category')}
def probe(a):
    try:
        r=extract(a); return {'status':r['status'],'chars':len(r.get('text','')),'method':r.get('method','')}
    except Exception as e: return {'status':'error_'+type(e).__name__,'chars':0,'method':''}

def run():
    pool=json.loads(Path('raw_news.json').read_text())['articles']; seeds=[]
    # Deterministic sample across categories and original URL types.
    for cat in dict.fromkeys(a['category'] for a in pool):
        for direct in (False,True):
            seeds.extend([a for a in pool if a['category']==cat and allowed(a['url'])==direct][:2])
    def inspect(a):
        baseline=probe(a); candidates=[]
        for score,b in rank(a,pool):
            candidates.append({**metadata(b),'score':score,'different_publisher_label':publisher(a)!=publisher(b),'extraction':probe(b)})
        return {**metadata(a),'baseline':baseline,'candidates':candidates}
    with ThreadPoolExecutor(max_workers=4) as ex: rows=list(ex.map(inspect,seeds))
    report={'sample_type':'RSS seeds, not Chief Editor selections; candidate relevance not human verified','pool_size':len(pool),'sample_size':len(rows),'baseline_article':sum(r['baseline']['status']=='article' for r in rows),'candidate_article_possible':sum(r['baseline']['status']=='article' or any(c['extraction']['status']=='article' for c in r['candidates']) for r in rows),'different_publisher_candidate_article':sum(any(c['different_publisher_label'] and c['extraction']['status']=='article' for c in r['candidates']) for r in rows),'rows':rows}
    Path('source-enrichment-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)); print({k:v for k,v in report.items() if k!='rows'})

class Tests(unittest.TestCase):
    def row(self,title,url='https://www.bbc.com/news/a',source='BBC',date='2026-12-04T00:00:00+00:00'):
        return dict(title=title,url=url,source=source,published_at=date)
    def test_match(self):
        a=self.row('Malaysia school exam papers leaked 420000 students retake', 'https://news.google.com/rss/articles/a')
        b=self.row('Malaysia exam papers leaked 420000 students retake tests','https://www.channelnewsasia.com/asia/b','CNA')
        self.assertGreater(match(a,b),0)
        self.assertEqual(match(a,{**b,'title':b['title'].replace('420000','42000')}),0)
        self.assertEqual(match(a,{**b,'published_at':'2026-11-30T00:00:00+00:00'}),0)
        self.assertEqual(match(a,{**b,'url':'https://unknown.example/news'}),0)
        self.assertEqual(match(a,{**b,'title':'Malaysia students celebrate school graduation'}),0)
    def test_alias(self): self.assertEqual(publisher({'source':'BBC News'}),publisher({'source':'BBC'}))
    def test_chinese(self):
        a=self.row('香港天文台推出人工智能熱帶氣旋概率預報服務','https://news.google.com/rss/articles/a')
        b=self.row('香港天文台擬推出人工智能熱帶氣旋概率預報服務','https://news.rthk.hk/a','香港電台')
        self.assertGreater(match(a,b),0)
if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv: unittest.main(argv=[sys.argv[0]])
    else: run()
