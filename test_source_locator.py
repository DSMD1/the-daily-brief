"""V56.2.1: locate publisher URLs, not validate event identity. No AI."""
import argparse, json, re, unittest, unicodedata
from pathlib import Path
from collections import Counter, defaultdict
from urllib.parse import urlsplit, parse_qs
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import xml.etree.ElementTree as ET
from extract_article import allowed, extract, read_page, tokens
from collect_news_v2 import FEEDS, clean

ALIASES={'香港電台新聞網':'香港電台','香港01':'hk01','the straits times':'straits times','ap news':'ap','associated press':'ap','channel newsasia':'cna','channelnewsasia':'cna','bbc news':'bbc','the star':'the star'}
# Explicit publisher mapping, never infer destination from article title alone.
HOSTS={'香港電台':'rthk.hk','bbc':'bbc.co.uk','cna':'channelnewsasia.com','espn':'espn.com','ap':'apnews.com','hk01':'hk01.com','the verge':'theverge.com','techcrunch':'techcrunch.com','reuters':'reuters.com','npr':'npr.org','cnbc':'cnbc.com','straits times':'straitstimes.com','the star':'thestar.com.my','rappler':'rappler.com','inquirer':'inquirer.net','vnexpress':'vnexpress.net'}
def pub(s):
    s=unicodedata.normalize('NFKC',s or '').strip().casefold(); return ALIASES.get(s,s)
def norm(s): return re.sub(r'[^\w]+','',unicodedata.normalize('NFKC',s or '').casefold())
def similarity(a,b):
    if norm(a) and norm(a)==norm(b): return 1.0
    x,y=tokens(a),tokens(b)
    return len(x&y)/len(x|y) if x and y else 0

def bing_destination(url):
    p=urlsplit(url)
    if p.hostname not in ('www.bing.com','bing.com') or p.path.lower()!='/news/apiclick.aspx': return ''
    values=parse_qs(p.query).get('url',[])
    return values[0] if len(values)==1 else ''

def same_publisher(a,b): return bool(pub(a) and pub(a)==pub(b))
def close_date(a,b):
    try: return abs((datetime.fromisoformat(a.replace('Z','+00:00'))-datetime.fromisoformat(b.replace('Z','+00:00'))).total_seconds())<=48*3600
    except (ValueError,TypeError,AttributeError): return False

def feed_index():
    # Existing known direct publisher feeds only; read_page enforces HTTPS, robots, redirect policy.
    feeds=list(dict.fromkeys((s,u) for _,s,u in FEEDS if allowed(u)))
    def one(pair):
        s,u=pair
        try:
            text,_=read_page(u); root=ET.fromstring(text); rows=[]
            from email.utils import parsedate_to_datetime
            for item in root.findall('.//item')[:100]:
                try: date=parsedate_to_datetime(item.findtext('pubDate')).isoformat()
                except (ValueError,TypeError,AttributeError): date=''
                rows.append(dict(source=s,title=clean(item.findtext('title')),url=(item.findtext('link') or '').strip(),published_at=date))
            ns='{http://www.w3.org/2005/Atom}'
            for item in root.findall('.//'+ns+'entry')[:100]:
                rows.append(dict(source=s,title=clean(item.findtext(ns+'title')),url=next((x.get('href','') for x in item.findall(ns+'link') if x.get('rel','alternate')=='alternate'),''),published_at=item.findtext(ns+'published') or item.findtext(ns+'updated') or ''))
            return {'publisher':s,'feed':u,'status':'ok','items':len(rows)},rows
        except Exception as e: return {'publisher':s,'feed':u,'status':type(e).__name__,'reason':str(e)[:200]},[]
    with ThreadPoolExecutor(max_workers=4) as ex: results=list(ex.map(one,feeds))
    return [a for a,b in results],[r for a,b in results for r in b if allowed(r['url'])]

def locate(c,index):
    url=bing_destination(c['url']); options=[]
    if url:
        if allowed(url): options.append((1.0,'bing_explicit_destination',url))
        else: return [],'bing_destination_outside_allowlist',url
    for a in index:
        if not same_publisher(c.get('source'),a.get('source')) or not allowed(a.get('url','')): continue
        score=similarity(c.get('title',''),a.get('title',''))
        # This is article identity matching, NOT event matching. Strict here deliberately.
        if score>=.82 and (score==1 or close_date(c.get('published_at',''),a.get('published_at',''))):
            options.append((score,a.get('_route','report_direct_index'),a['url']))
    options.sort(key=lambda x:-x[0]); unique=[]; seen=set()
    for score,route,u in options:
        if u not in seen: unique.append((score,route,u)); seen.add(u)
    return unique[:2], 'candidate_urls_found' if unique else 'no_publisher_article_match',url

def run(report,live=True):
    index=[]
    for row in report['rows']:
        for a in row.get('anchors',[])+row.get('candidates',[]):
            if allowed(a.get('url','')): index.append({**a,'_route':'report_direct_index'})
    feed_logs,feed_rows=feed_index() if live else ([],[])
    index.extend({**a,'_route':'publisher_rss'} for a in feed_rows)
    rows=[]; cache={}; tasks=[]
    for event in report['rows']:
        anchors={a['url'].split('?')[0] for a in event.get('anchors',[])}
        for c in event.get('candidates',[]):
            if c.get('origin')!='external': continue
            opts,status,dest=locate(c,index)
            r={'event_id':event['id'],'event_title':event['title'],'title':c['title'],'publisher':c['source'],'aggregator_url':c['url'],'status':status,'explicit_destination':dest,'attempts':[]}
            rows.append(r)
            for score,route,u in opts:
                key=(u,c['title']); tasks.append((r,key,score,route,u,anchors))
    # Finite request budget; all candidates recorded, only distinct article probes capped.
    unique=list(dict.fromkeys(k for _,k,_,_,_,_ in tasks)); selected=unique[:60]
    def probe(k):
        u,title=k; result=extract({'url':u,'title':title,'summary':''})
        return { 'status':result['status'],'chars':len(result.get('text','')) if result['status']=='article' else 0,'resolved_url':result.get('resolved_url',''),'method':result.get('method','')}
    if live:
        with ThreadPoolExecutor(max_workers=4) as ex: cache=dict(zip(selected,ex.map(probe,selected)))
    for r,k,score,route,u,anchors in tasks:
        result=cache.get(k,{'status':'not_probed_budget_or_offline','chars':0})
        final=result.get('resolved_url') or u
        r['attempts'].append({'route':route,'match_score':round(score,3),'url':u,**result,'already_anchor':final.split('?')[0] in anchors})
    counts=Counter(r['status'] for r in rows)
    return {'source_run_id':report.get('run_id'),'edition':report.get('edition'),'warning':'Locator only; article identity heuristic, no event validation or coverage gains claimed. No raw article bodies saved. RSS fetched after original edition.','external_candidates':len(rows),'located_candidates':sum(bool(r['attempts']) for r in rows),'article_candidates':sum(any(a['status']=='article' for a in r['attempts']) for r in rows),'potential_new_article_candidates':sum(any(a['status']=='article' and not a['already_anchor'] for a in r['attempts']) for r in rows),'unique_probes':len(cache),'locator_statuses':dict(counts),'feed_logs':feed_logs,'rows':rows}

class Tests(unittest.TestCase):
    def test_bing(self): self.assertEqual(bing_destination('http://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fwww.espn.com%2Fa'),'https://www.espn.com/a')
    def test_bad_host(self): self.assertEqual(bing_destination('https://evil.com/news/apiclick.aspx?url=https://bbc.com/a'),'')
    def test_alias(self): self.assertTrue(same_publisher('香港電台新聞網','香港電台'))
    def test_article_identity(self):
        c={'title':'Company announces new model','source':'BBC','url':'https://news.google.com/a'}
        self.assertEqual(len(locate(c,[{**c,'url':'https://bbc.com/a'}])[0]),1)
        self.assertFalse(locate(c,[{**c,'source':'CNA','url':'https://channelnewsasia.com/a'}])[0])
    def test_unsupported(self): self.assertEqual(locate({'url':'http://www.bing.com/news/apiclick.aspx?url=https://evil.com/a'},[])[1],'bing_destination_outside_allowlist')
    def test_numbers(self): self.assertLess(similarity('Company earnings rise 12 percent','Company earnings rise 25 percent'),.82)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--report'); p.add_argument('--offline',action='store_true'); p.add_argument('--self-test',action='store_true'); a=p.parse_args()
    if a.self_test: unittest.main(argv=['test_source_locator'],exit=True)
    result=run(json.loads(Path(a.report).read_text()),not a.offline)
    Path('source-locator-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print({k:v for k,v in result.items() if k not in ('rows','feed_logs')})
