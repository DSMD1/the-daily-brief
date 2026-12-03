"""Public publisher article extraction, with bounded requests and diagnostics."""
import json, re, html, base64
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
from functools import lru_cache
from collections import Counter

AGENT='DailyBriefReader/2.3'
MAX_ARTICLE_CHARS=12000
DOMAINS=('bbc.co.uk','bbc.com','rthk.hk','theverge.com','techcrunch.com','channelnewsasia.com','thestar.com.my','inquirer.net','bangkokpost.com','vnexpress.net','thejakartapost.com','espn.com','apnews.com','pbs.org','reuters.com','npr.org','theguardian.com','abc.net.au','straitstimes.com','rappler.com','cnbc.com','scmp.com','hk01.com','news.gov.hk','info.gov.hk','antaranews.com')
VOID=set('area base br col embed hr img input link meta param source track wbr'.split())
EXCLUDE=re.compile(r'(^|[\s_-])(nav|footer|aside|sidebar|related|recommendations?|comments?|advert(?:isement)?|newsletter|breadcrumb|social|share|paywall|subscription|cookie|caption|byline|promo)([\s_-]|$)',re.I)
BODY=re.compile(r'article[-_ ]?(body|content|text)|story[-_ ]?(body|content|text)|news[-_ ]?(body|content|text)|itemprop:articlebody|\b(articlebody|storycontent|newscontent|itemFullText|article-content|article__body|entry-content|post-content|ckeditor)\b',re.I)
NOISE=re.compile(r'^(read more|related (articles|stories)|sign up|subscribe|follow us|advertisement|copyright|all rights reserved|延伸閱讀|相關新聞|訂閱|廣告|更多新聞|返回頁首)(?:\b|[：: ])',re.I)

def allowed(url):
    try:
        p=urlsplit(url); host=p.hostname or ''
        return p.scheme=='https' and not p.username and not p.password and p.port in (None,443) and any(host==d or host.endswith('.'+d) for d in DOMAINS)
    except ValueError: return False

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=build_opener(NoRedirect())

def fetch_once(url,limit):
    with OPENER.open(Request(url,headers={'User-Agent':AGENT,'Accept':'text/html,text/plain,application/xhtml+xml'}),timeout=8) as response:
        data=response.read(limit+1)
        if len(data)>limit: raise ValueError('response_too_large')
        return data.decode(response.headers.get_content_charset() or 'utf-8',errors='replace'),dict(response.headers.items())

@lru_cache(maxsize=64)
def robots(origin):
    rp=RobotFileParser(); rp.set_url(origin+'/robots.txt')
    try:
        text,_=fetch_once(origin+'/robots.txt',200000); rp.parse(text.splitlines())
    except HTTPError as e:
        if e.code in (404,410): rp.parse([])
        else: raise
    return rp

def read_page(url):
    for _ in range(4):
        if not allowed(url): raise ValueError('redirect_outside_allowlist')
        p=urlsplit(url); origin=f'{p.scheme}://{p.netloc}'
        if not robots(origin).can_fetch(AGENT,url): raise ValueError('robots_disallowed')
        try:
            text,headers=fetch_once(url,2_000_000)
            if 'nosnippet' in next((v for k,v in headers.items() if k.lower()=='x-robots-tag'),'').lower(): raise ValueError('nosnippet')
            return text,url
        except HTTPError as e:
            if e.code not in (301,302,303,307,308) or not e.headers.get('Location'): raise
            url=urljoin(url,e.headers['Location'])
    raise ValueError('redirect_limit')

def clean(s): return ' '.join(html.unescape(str(s or '')).split())
def usable(s): return len(s)>=18 and not NOISE.search(s)
def size(rows): return sum(len(x) for x in rows)

class ArticleParser(HTMLParser):
    def __init__(self, publisher_body=None):
        self.publisher_body=publisher_body
        super().__init__(convert_charrefs=True); self.stack=[]; self.rows=[]; self.current=None; self.image=''; self.title=''; self.headline=''; self.capture=None; self.jsonld=[]; self.script=None; self.blocked=False; self.body_parts=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); marker=' '.join([a.get('class','') or '',a.get('id','') or '', 'itemprop:'+str(a.get('itemprop','')),str(a.get('data-component','')),str(a.get('data-testid',''))])
        if tag=='meta':
            key=(a.get('property') or a.get('name') or '').lower(); val=a.get('content','') or ''
            if key=='og:image': self.image=val
            if key=='og:title': self.title=val
            if key in ('robots','googlebot') and 'nosnippet' in val.lower(): self.blocked=True
        if tag=='script' and a.get('type')=='application/ld+json': self.script=[]
        if tag not in VOID:
            self.stack.append((tag,tag in ('nav','aside','footer','header','script','style','noscript','form','figure') or bool(EXCLUDE.search(marker)) or 'hidden' in a or a.get('aria-hidden')=='true',bool(BODY.search(marker) or (self.publisher_body and self.publisher_body.search(marker)))))
        if tag in ('h1','title') and self.capture is None: self.capture=(tag,[])
        if tag=='p' and not any(x[1] for x in self.stack):
            tier=3 if any(x[2] for x in self.stack) else 2 if any(x[0]=='article' for x in self.stack) else 1 if any(x[0]=='main' for x in self.stack) else 0
            self.current=(tier,[])
        if tag=='br' and self.current: self.current[1].append(' ')
        if tag in ('br','div','p') and any(x[2] for x in self.stack) and not any(x[1] for x in self.stack): self.body_parts.append('\n')
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_data(self,data):
        if self.script is not None: self.script.append(data)
        if self.capture: self.capture[1].append(data)
        if self.current and not any(x[1] for x in self.stack): self.current[1].append(data)
        if any(x[2] for x in self.stack) and not any(x[1] for x in self.stack): self.body_parts.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.script is not None:
            try: self.jsonld.append(json.loads(''.join(self.script)))
            except (ValueError,RecursionError): pass
            self.script=None
        if self.capture and tag==self.capture[0]:
            value=clean(''.join(self.capture[1])); self.capture=None
            if tag=='h1' and not self.headline: self.headline=value
            elif tag=='title' and not self.title: self.title=value
        if tag=='p' and self.current:
            tier,parts=self.current; self.current=None; text=clean(''.join(parts))
            if usable(text): self.rows.append((tier,text))
        if tag in ('div','p') and any(x[2] for x in self.stack) and not any(x[1] for x in self.stack): self.body_parts.append('\n')
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag: del self.stack[i:]; break

def article_nodes(obj):
    if isinstance(obj,list):
        for x in obj: yield from article_nodes(x)
    elif isinstance(obj,dict):
        types=obj.get('@type',[]); types=[types] if isinstance(types,str) else types
        if isinstance(types,list) and any(str(t).split('/')[-1] in ('NewsArticle','Article','ReportageNewsArticle','BlogPosting','AnalysisNewsArticle') for t in types): yield obj
        if '@graph' in obj: yield from article_nodes(obj['@graph'])

def tokens(s):
    s=clean(s).casefold(); words=set(re.findall(r'[a-z0-9]{2,}',s)); han=re.findall(r'[\u3400-\u9fff]+',s)
    words.update(w[i:i+2] for w in han for i in range(len(w)-1)); return words

def matches(expected,actual):
    a,b=tokens(expected),tokens(actual)
    return bool(a and b and len(a&b)>=min(3,len(a)) and len(a&b)/len(a)>=.45)

def parse_page(page,article,url):
    host=urlsplit(url).hostname or ''
    marker=re.compile(r'\b(?:fck_detail|content_detail)\b',re.I) if host=='vnexpress.net' or host.endswith('.vnexpress.net') else None
    p=ArticleParser(marker); p.feed(page); p.close()
    if p.blocked: return '', '', 'nosnippet', ''
    nodes=list(article_nodes(p.jsonld)); expected=article.get('title','')
    titles=[p.title,p.headline]+[str(n.get('headline','')) for n in nodes]
    if not any(matches(expected,t) for t in titles if t): return '', '', 'headline_mismatch', ''
    if any(str(n.get('isAccessibleForFree','')).lower()=='false' for n in nodes): return '', '', 'paywall_declared', ''
    image=urljoin(url,p.image) if p.image else ''
    if urlsplit(image).scheme!='https': image=''
    # Prefer visible, explicitly marked article content; never recover hidden/paywalled body from JSON-LD.
    # Main-only pages need a matching structured article node to avoid listing pages.
    body_rows=list(dict.fromkeys(t for x in ''.join(p.body_parts).splitlines() if usable(t:=clean(x))))
    if len(body_rows)>=2 and size(body_rows)>=180:
        return '\n'.join(body_rows)[:MAX_ARTICLE_CHARS],image,'article','body_marker'
    for threshold,method in [(3,'body_marker'),(2,'article_tag'),(1,'main_tag')]:
        if threshold==1 and not nodes: continue
        rows=list(dict.fromkeys(t for tier,t in p.rows if tier>=threshold))
        if len(rows)>=2 and size(rows)>=180:
            return '\n'.join(rows)[:MAX_ARTICLE_CHARS],image,'article',method
    # Short visible news briefs can be useful, but do not inflate full article coverage.
    return '',image,'insufficient_visible_body',''

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.urls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='link' and 'canonical' in (a.get('rel') or '').lower().split(): self.urls.append(a.get('href',''))
        if tag=='meta' and (a.get('http-equiv') or '').lower()=='refresh':
            m=re.search(r'url\s*=\s*(.+)',a.get('content',''),re.I)
            if m: self.urls.append(m.group(1).strip(" \"'"))

def google_url(url):
    try:
        p=urlsplit(url)
        return p.scheme=='https' and p.hostname=='news.google.com' and not p.username and not p.password and p.port in (None,443) and bool(re.fullmatch(r'/(?:rss/)?(?:articles|read)/[A-Za-z0-9_-]+',p.path))
    except ValueError: return False

def legacy_google_url(url):
    if not google_url(url): return ''
    try:
        token=urlsplit(url).path.rsplit('/',1)[1]
        if len(token)>8192: return ''
        data=base64.urlsafe_b64decode(token+'='*(-len(token)%4)); pos=0; found=[]
        def varint():
            nonlocal pos
            value=0
            for shift in range(0,70,7):
                b=data[pos]; pos+=1; value|=(b&127)<<shift
                if not b&128: return value
            raise ValueError('varint')
        while pos<len(data):
            tag=varint(); field,wire=tag>>3,tag&7
            if not field: return ''
            if wire==0: varint()
            elif wire==2:
                n=varint()
                if n>len(data)-pos: return ''
                value=data[pos:pos+n]; pos+=n
                if field==4:
                    target=value.decode('utf-8')
                    if allowed(target): found.append(target)
            elif wire in (1,5):
                pos+=8 if wire==1 else 4
                if pos>len(data): return ''
            else: return ''
        return found[0] if len(set(found))==1 else ''
    except (ValueError,IndexError,UnicodeError): return ''

@lru_cache(maxsize=256)
def resolve_google(url):
    # Legacy embedded public URL, then public redirects/canonical; no internal RPC.
    legacy=legacy_google_url(url)
    if legacy: return legacy
    for _ in range(3):
        if not google_url(url): return ''
        if not robots('https://news.google.com').can_fetch(AGENT,url): return ''
        try:
            page,_=fetch_once(url,500000)
        except HTTPError as e:
            if e.code not in (301,302,303,307,308) or not e.headers.get('Location'): return ''
            target=urljoin(url,e.headers['Location'])
            if allowed(target): return target
            url=target; continue
        p=LinkParser(); p.feed(page)
        targets=list(dict.fromkeys(urljoin(url,x) for x in p.urls if x and allowed(urljoin(url,x))))
        return targets[0] if len(targets)==1 else ''
    return ''

def extract(article):
    fallback={'text':article.get('summary',''),'image_candidate':'','status':'rss_only','method':''}
    url=article.get('url','')
    if google_url(url):
        try: resolved=resolve_google(url)
        except Exception: resolved=''
        if not resolved: return {**fallback,'status':'google_news_unresolved'}
        url=resolved
    if not allowed(url): return {**fallback,'status':'google_news_unresolved' if urlsplit(url).hostname=='news.google.com' else 'unsupported_publisher'}
    try:
        page,final=read_page(url); text,image,status,method=parse_page(page,article,final)
        return {**fallback,'text':text or fallback['text'],'image_candidate':image,'status':status,'method':method,'resolved_url':final if status=='article' else ''}
    except HTTPError as e: return {**fallback,'status':f'http_{e.code}'}
    except ValueError as e: return {**fallback,'status':str(e) if str(e) in ('redirect_outside_allowlist','robots_disallowed','nosnippet','redirect_limit','response_too_large') else 'parse_error'}
    except Exception as e: return {**fallback,'status':'unavailable_'+type(e).__name__}

if __name__=='__main__':
    from pathlib import Path
    articles=json.loads(Path('raw_news.json').read_text(encoding='utf-8'))['articles']; counts=Counter()
    for a in articles[:10]:
        r=extract(a); counts[r['status']]+=1; print(a['source'],r['status'],len(r['text']),r['method'])
    print('Extraction test:',dict(counts))
