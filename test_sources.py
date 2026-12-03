"""Independent, no-AI publisher feed and public Google redirect diagnostic."""
import json, re, time, sys, html
from collections import Counter
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
import extract_article as ex

FEEDS = [
 ('Singapore','CNA','https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=10416'),
 ('Regional Asia','CNA','https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6511'),
 ('Malaysia','The Star','https://www.thestar.com.my/rss/News/Nation'),
 ('Vietnam','VnExpress','https://e.vnexpress.net/rss/news.rss'),
 ('Indonesia','ANTARA','https://en.antaranews.com/rss/latest-news.xml'),
 ('Philippines','Rappler','https://www.rappler.com/philippines/feed/'),
 ('Philippines','Inquirer','https://www.inquirer.net/fullfeed'),
]
# Local test-only allowlist extension; no change to production extractor.
ex.DOMAINS += ('antaranews.com',)

def parse_feed(xml, now):
    root=ET.fromstring(xml); result=[]; seen=set()
    for item in root.findall('.//item'):
        title=ex.clean(html.unescape(re.sub(r'<[^>]+>',' ',item.findtext('title') or '')))
        url=(item.findtext('link') or '').strip()
        try:
            d=parsedate_to_datetime(item.findtext('pubDate'))
            if d.tzinfo is None: d=d.replace(tzinfo=timezone.utc)
        except (ValueError,TypeError,OverflowError): continue
        if not now-timedelta(hours=36)<=d<=now+timedelta(hours=1) or not title or not ex.allowed(url) or url in seen: continue
        seen.add(url); result.append(dict(title=title,url=url,published_at=d.isoformat(),summary=''))
    return sorted(result,key=lambda a:a['published_at'],reverse=True)

def run():
    now=datetime.now(timezone.utc); start=time.monotonic(); report={'timestamp':now.isoformat(),'feeds':[],'google':[]}
    for region,name,url in FEEDS:
        t=time.monotonic(); row=dict(region=region,publisher=name,feed=url,results=[])
        try:
            # Respect publisher robots instructions, including the feed itself.
            p=urlsplit(url)
            if not ex.robots(f'{p.scheme}://{p.netloc}').can_fetch(ex.AGENT,url): raise ValueError('robots_disallowed')
            with urlopen(Request(url,headers={'User-Agent':ex.AGENT}),timeout=12) as response:
                xml=response.read(2000001)
            if len(xml)>2000000: raise ValueError('feed_too_large')
            items=parse_feed(xml,now); row['recent_items']=len(items)
            for a in items[:5]:
                r=ex.extract(a); row['results'].append(dict(url=a['url'],status=r['status'],method=r.get('method',''),chars=len(r['text']) if r['status']=='article' else 0))
            row['status']='ok'
        except HTTPError as e: row['status']=f'http_{e.code}'
        except Exception as e: row['status']=str(e) if isinstance(e,ValueError) else type(e).__name__
        row['seconds']=round(time.monotonic()-t,1); report['feeds'].append(row)
        print('DIRECT',region,name,row['status'],'recent',row.get('recent_items',0),'sample',len(row['results']),dict(Counter(r['status'] for r in row['results'])),'seconds',row['seconds'],flush=True)
    if len(sys.argv)>1:
        raw=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))['articles']
        candidates=[a for a in raw if ex.google_url(a.get('url',''))]; sea=[a for a in candidates if '東南亞' in a.get('candidate_tags',[a.get('category')])]; other=[a for a in candidates if a not in sea]
        for a in sea[:12]+other[:8]:
            t=time.monotonic(); r=ex.extract(a); row=dict(publisher=a['source'],region=a['category'],status=r['status'],resolved_url=r.get('resolved_url',''),seconds=round(time.monotonic()-t,1)); report['google'].append(row)
            print('GOOGLE',row,flush=True)
    results=[r for f in report['feeds'] for r in f['results']]; report['totals']=dict(direct_sample=len(results),direct_article=sum(r['status']=='article' for r in results),google_sample=len(report['google']),google_article=sum(r['status']=='article' for r in report['google']),seconds=round(time.monotonic()-start,1))
    print('SOURCE TEST TOTALS:',report['totals'],flush=True)
    Path('source_diagnostics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__': run()
