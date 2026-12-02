"""Best-effort extraction for public publisher pages; never publish raw text."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.robotparser import RobotFileParser
from functools import lru_cache

AGENT = 'DailyBriefReader/2.2'
MAX_ARTICLE_CHARS = 12000
# Only known direct publisher domains; Google News redirect links are not decoded.
DOMAINS = ('bbc.co.uk','bbc.com','rthk.hk','theverge.com','techcrunch.com',
           'channelnewsasia.com','thestar.com.my','inquirer.net','bangkokpost.com',
           'vnexpress.net','thejakartapost.com')
def allowed(url):
    p=urlsplit(url); host=p.hostname or ''
    return p.scheme=='https' and not p.username and not p.password and p.port in (None,443) and any(host==d or host.endswith('.'+d) for d in DOMAINS)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

OPENER=build_opener(NoRedirect())
def read(url, limit=2_000_000):
    if not allowed(url): raise ValueError('unsupported publisher URL')
    with OPENER.open(Request(url,headers={'User-Agent':AGENT}),timeout=8) as response:
        return response.read(limit).decode(response.headers.get_content_charset() or 'utf-8',errors='replace')

@lru_cache(maxsize=40)
def robots(origin):
    rp=RobotFileParser(); rp.parse(read(origin+'/robots.txt',200_000).splitlines()); return rp

class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.stack=[]; self.paragraphs=[]; self.current=None; self.image=''; self.blocked=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta':
            if a.get('property')=='og:image': self.image=a.get('content','')
            if a.get('name')=='robots' and 'nosnippet' in a.get('content','').lower(): self.blocked=True
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):
            self.stack.append(tag)
        if tag=='p' and any(x in self.stack for x in ('article','main')) and not any(x in self.stack for x in ('nav','aside','footer','script','style','header')):
            self.current=[]
    def handle_data(self,data):
        if self.current is not None and not any(x in self.stack for x in ('script','style')): self.current.append(data)
    def handle_endtag(self,tag):
        if tag=='p' and self.current is not None:
            text=' '.join(''.join(self.current).split()); self.current=None
            if len(text)>=20: self.paragraphs.append(text)
        if tag in self.stack:
            i=len(self.stack)-1-self.stack[::-1].index(tag); del self.stack[i:]

def extract(article):
    """Return evidence and image candidate for internal processing only."""
    fallback={'text':article.get('summary',''),'image_candidate':'','status':'rss_only'}
    url=article.get('url','')
    try:
        if not allowed(url): return {**fallback,'status':'unsupported_or_redirect_link'}
        p=urlsplit(url); origin=f'{p.scheme}://{p.netloc}'
        if not robots(origin).can_fetch(AGENT,url): return {**fallback,'status':'robots_disallowed'}
        parser=ArticleParser(); parser.feed(read(url))
        if parser.blocked: return {**fallback,'status':'nosnippet'}
        text='\n'.join(dict.fromkeys(parser.paragraphs))
        if len(text)>MAX_ARTICLE_CHARS:
            boundary=text.rfind('\n', 0, MAX_ARTICLE_CHARS)
            text=text[:boundary if boundary>MAX_ARTICLE_CHARS//2 else MAX_ARTICLE_CHARS]
        image=urljoin(url,parser.image) if parser.image else ''
        if urlsplit(image).scheme!='https': image=''
        return {'text':text or fallback['text'],'image_candidate':image,'status':'article' if text else 'rss_only'}
    except Exception as exc:
        return {**fallback,'status':'unavailable_'+type(exc).__name__}

if __name__=='__main__':
    import json
    from pathlib import Path
    from collections import Counter
    articles=json.loads(Path('raw_news.json').read_text(encoding='utf-8'))['articles']
    sample=[]; domains=Counter()
    for a in articles:
        host=urlsplit(a['url']).hostname
        if allowed(a['url']) and domains[host]<2:
            sample.append(a); domains[host]+=1
        if len(sample)>=10: break
    results=[]
    for a in sample:
        r=extract(a); results.append(r)
        print(f"{a['source']}: {r['status']}; text_chars={len(r['text'])}; image_candidate={bool(r['image_candidate'])}")
    print('Extraction test:',dict(Counter(r['status'] for r in results)))
    print('Image candidates:',sum(bool(r['image_candidate']) for r in results),'/',len(results))
