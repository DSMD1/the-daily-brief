"""V56.2 isolated diagnostic; candidates are NOT validated evidence."""
import argparse, json, re, math, unittest
from pathlib import Path
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from extract_article import allowed, extract, tokens
from collect_news_v2 import clean
STOP=set('the a an of in on to for and or is are was were with from by as at after over says said news latest update updates live new has have had will would could this that their its more about what how'.split())
def terms(s): return {x for x in tokens(s or '')-STOP if not x.isdigit()}
def date(s):
    try:
        d=datetime.fromisoformat(s.replace('Z','+00:00')); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError,AttributeError): return None
def key(u):
    p=urlsplit(u); return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),p.query if p.hostname=='news.google.com' else '', ''))
def meta(a): return {k:a.get(k,'') for k in ('title','source','url','published_at','category','summary')}
def rank(a, anchors, freq, size):
    t=terms(a.get('title','')); s=terms(a.get('summary','')); best=0; evidence=[]
    for anchor in anchors:
        x=terms(anchor.get('title','')); y=terms(anchor.get('summary','')); common=x&(t|s); strong=x&t
        score=sum(math.log(1+size/(1+freq[z])) for z in strong)+.35*sum(math.log(1+size/(1+freq[z])) for z in (common-strong)|(y&t))
        if len(common| (y&t))>=2 and score>best: best=score; evidence=sorted(common|(y&t))
    return round(best,3),evidence

def queries(anchors,freq):
    out=[]
    for a in anchors:
        title=a.get('title',''); english=re.findall(r'[A-Za-z][A-Za-z0-9-]+',title); han=re.findall(r'[\u3400-\u9fff]+',title)
        if len(english)>=3:
            w=list(dict.fromkeys(x for x in english if x.lower() not in STOP)); w=sorted(w,key=lambda x:(freq[x.lower()],not x[0].isupper()))[:7]; q=' '.join(w)
        else: q=' '.join(han)[:65]
        if q and q not in out: out.append(q)
    return out[:2]
def external(q,start,end):
    cn=bool(re.search(r'[\u3400-\u9fff]',q)); loc={'hl':'zh-HK','gl':'HK','ceid':'HK:zh-Hant'} if cn else {'hl':'en-US','gl':'US','ceid':'US:en'}
    query=f'{q} after:{start.date()} before:{(end+timedelta(days=1)).date()}'
    endpoints={'google':'https://news.google.com/rss/search?'+urlencode({'q':query,**loc}), 'bing':'https://www.bing.com/news/search?'+urlencode({'q':q,'format':'rss','setlang':loc['hl']})}
    rows=[]; logs=[]
    for engine,url in endpoints.items():
        try:
            with urlopen(Request(url,headers={'User-Agent':'DailyBrief RSS reader/1.0'}),timeout=12) as r: root=ET.fromstring(r.read(2_000_000))
            items=root.findall('.//item'); kept=0
            for item in items[:25]:
                try: d=parsedate_to_datetime(item.findtext('pubDate')); d=d if d.tzinfo else d.replace(tzinfo=timezone.utc)
                except (ValueError,TypeError,OverflowError): continue
                if not start<=d<=end: continue
                title=clean(item.findtext('title')); src=clean(item.findtext('source')); link=(item.findtext('link') or '').strip()
                if not link.startswith(('http://','https://')) or not title: continue
                if src and title.endswith(' - '+src): title=title[:-len(src)-3]
                rows.append(dict(title=title,source=src or urlsplit(link).hostname,url=link,published_at=d.isoformat(),summary='',engine=engine,query=q)); kept+=1
            logs.append(dict(engine=engine,query=q,status='ok',returned=len(items),in_window=kept))
        except Exception as e: logs.append(dict(engine=engine,query=q,status=type(e).__name__,detail=str(e)[:160]))
    return rows,logs

def probe(a):
    try:
        r=extract(a); return dict(status=r['status'],chars=len(r.get('text','')),method=r.get('method',''))
    except Exception as e: return dict(status=type(e).__name__,chars=0)
def inspect(story,pool,index,freq,now,search=external,extractor=probe):
    anchors=[]; original=set()
    for s in story['sources']:
        k=key(s['url']); original.add(k)
        if k in index: anchors.append(index[k])
    # Never construct search identity from the generated article body.
    if not anchors: return dict(id=story['id'],title=story['title'],status='no_original_anchor',candidates=[])
    dates=[date(a.get('published_at','')) for a in anchors]; dates=[d for d in dates if d]; center=max(dates) if dates else now
    start=center-timedelta(hours=48); end=min(now,center+timedelta(hours=36)); allrows=[]; logs=[]; seen=set(original)
    def add(a,origin):
        k=key(a['url']); d=date(a.get('published_at',''))
        if k in seen or not d or not start<=d<=end: return
        score,overlap=rank(a,anchors,freq,len(pool)); seen.add(k)
        allrows.append({**meta(a),'origin':origin,'engine':a.get('engine',''),'query':a.get('query',''),'score':score,'matched_terms':overlap,'number_tokens':re.findall(r'\d+',a['title']),'direct_allowed':allowed(a['url'])})
    for a in pool: add(a,'internal')
    for q in queries(anchors,freq):
        rows,l=search(q,start,end); logs+=l
        for a in rows: add(a,'external')
    # Keep ranking separately from extractability; retain zero-score external results for audit.
    candidates=[]; counts={}
    for origin in ('internal','external'):
        subset=sorted((a for a in allrows if a['origin']==origin),key=lambda a:a['score'],reverse=True)
        eligible=[a for a in subset if a['score']>0 or origin=='external']; counts[origin]={'in_window':len(subset),'positive_score':sum(a['score']>0 for a in subset),'retained':min(12,len(eligible))}
        picked=eligible[:12]; direct=[a for a in eligible if a['direct_allowed']][:3]
        for a in direct:
            if a not in picked: picked.append(a)
        for a in picked:
            a['extraction']=extractor(a) if a in direct else {'status':'not_probed'}; candidates.append(a)
    return dict(id=story['id'],title=story['title'],baseline_evidence=story.get('evidence_level'),status='candidate_only',anchors=[meta(a) for a in anchors],window=[start.isoformat(),end.isoformat()],search_logs=logs,counts=counts,candidates=candidates)

def run(args):
    raw=json.loads(Path(args.raw).read_text()); preview=json.loads(Path(args.preview).read_text()); pool=raw['articles']; now=datetime.now(timezone.utc); index={key(a['url']):a for a in pool}; freq=Counter(z for a in pool for z in terms(a['title'])); ids=set(map(str,preview['essential_ids'])); stories=preview['stories']; chosen=[s for s in stories if str(s['id']) in ids]; chosen+= [s for s in stories if str(s['id']) not in ids and s.get('evidence_level')!='article'][:6]; chosen+= [s for s in stories if str(s['id']) not in ids and s.get('evidence_level')=='article'][:4]
    if not chosen or not any(key(x['url']) in index for s in chosen for x in s['sources']): raise SystemExit('No matching original source anchors; use artifacts from same run')
    with ThreadPoolExecutor(max_workers=3) as ex: rows=list(ex.map(lambda s:inspect(s,pool,index,freq,now),chosen))
    report=dict(run_id=args.run_id,edition=preview['date'],pool_size=len(pool),sample_size=len(rows),generated_at=now.isoformat(),warning='Candidate discovery only; no semantic validation, no confirmed coverage gains. External search performed after original edition; not contemporaneous.',rows=rows)
    Path('source-discovery-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)); print('Sample:',len(rows),'matched anchors:',sum(r['status']=='candidate_only' for r in rows),'candidates:',sum(len(r['candidates']) for r in rows))
class Tests(unittest.TestCase):
    def test_numbers_and_angles(self):
        a={'title':'Federal Reserve cuts interest rates by 25 basis points','summary':'US central bank lowers borrowing costs'}; b={'title':'US central bank lowers borrowing costs by 0.25 percent'}
        self.assertGreater(rank(b,[a],Counter(),100)[0],0)
    def test_unrelated(self): self.assertEqual(rank({'title':'Football championship final'},[{'title':'Federal Reserve interest rates'}],Counter(),100)[0],0)
    def test_chinese(self): self.assertGreater(rank({'title':'香港天文台公布新預報'},[{'title':'香港天文台推出人工智能預報'}],Counter(),100)[0],0)
    def test_url(self): self.assertEqual(key('https://bbc.com/a?utm=x'),key('https://bbc.com/a'))
    def test_inspect(self):
        a=dict(title='Federal Reserve cuts interest rates',url='https://bbc.com/news/a',source='BBC',published_at='2026-12-04T00:00:00+00:00'); b={**a,'title':'Federal Reserve lowers interest rates 25 points','url':'https://bbc.com/news/b'}; now=date('2026-12-05T00:00:00+00:00'); r=inspect(dict(id='1',title='test',sources=[a]),[a,b],{key(a['url']):a},Counter(),now,lambda *x:([],[]),lambda a:{'status':'article'}); self.assertEqual(len(r['candidates']),1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--raw');p.add_argument('--preview');p.add_argument('--run-id',default='');a=p.parse_args(); unittest.main(argv=['test']) if a.self_test else run(a)
