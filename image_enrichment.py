"""Conservative, zero-Gemini-cost image preview enrichment.
Only preselected non-person subjects, exact Wikipedia page images, and Commons
files with explicitly recognized free-license metadata. Reference photos only.
This is a dry-run tool, not a rights clearance or fact-checking service.
"""
import argparse
from extract_article import extract as extract_publisher, allowed as publisher_allowed, read, robots, AGENT, ArticleParser
from urllib.parse import urljoin
import html
import json
import re
import time
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError

UA = 'TheDailyBriefImagePreview/1.0 (https://github.com/DSMD1/the-daily-brief)'
ENWIKI = 'https://en.wikipedia.org/w/api.php'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
# Explicit subject dictionary: conservative first-stage matching, not event photos.
# More-specific matches precede broader matches; no automatic portrait selection.
SUBJECTS = [
    (r"巴菲特|Warren Buffett", "Warren Buffett", "巴菲特"),
    (r"米高堅|Michael Caine", "Michael Caine", "米高堅"),
    (r"黃仁勳|Jensen Huang", "Jensen Huang", "黃仁勳"),
    (r"Maria Ressa|麗莎.*杜特蒂", "Maria Ressa", "Maria Ressa"),
    (r"Jose Chameleone", "Jose Chameleone", "Jose Chameleone"),
    (r"Paul McGuinness", "Paul McGuinness", "Paul McGuinness"),
    (r'香港科技大學|\bHKUST\b', 'Hong Kong University of Science and Technology', '香港科技大學'),
    (r'八達通|\bOctopus card\b', 'Octopus card', '八達通'),
    (r'\bPantone\b', 'Pantone', 'Pantone 色彩系統'),
    (r'\bApple Watch\b', 'Apple Watch', 'Apple Watch'),
    (r'\bMotional\b', 'Motional', 'Motional 自動駕駛技術'),
    (r'\bSpaceX\b', 'SpaceX', 'SpaceX'),
    (r'柔佛巴魯|柔佛巴路|兀蘭北站|\bRTS Link\b', 'Johor Bahru–Singapore Rapid Transit System', '柔佛－新加坡捷運'),
    (r'泰晤士水務|\bThames Water\b', 'Thames Water', '泰晤士水務'),
    (r'福特汽車|\bFord\b.*科隆', 'Ford-Werke', '福特德國業務'),
    (r'\bSpotify\b', 'Spotify', 'Spotify'),
    (r'\bOpenAI\b|\bChatGPT\b', 'OpenAI', 'OpenAI'),
    (r'\bAWS\b|亞馬遜雲端', 'Amazon Web Services', 'Amazon Web Services'),
    (r'\bAnthropic\b|\bClaude\b', 'Anthropic', 'Anthropic'),
    (r'\bInstagram\b|\bFacebook\b|\bMeta\b', 'Meta Platforms', 'Meta'),
    (r'\bJio\b', 'Jio', 'Jio'),
    (r'\bCharacter\.AI\b', 'Character.AI', 'Character.AI'),
    (r'輝達|英偉達|\bNvidia\b', 'Nvidia', '輝達'),
    (r'永明金融|\bSun Life\b', 'Sun Life Financial', '永明金融'),
    (r'國際刑警|\bInterpol\b', 'Interpol', '國際刑警組織'),
    (r'國際刑事法院|\bICC\b', 'International Criminal Court', '國際刑事法院'),
    (r'北約|\bNATO\b', 'NATO', '北約'),
    (r'美國最高法院|\bUS Supreme Court\b', 'Supreme Court of the United States', '美國最高法院'),
    (r'美國眾議院|美國參議院|美國國會', 'United States Capitol', '美國國會大廈'),
    (r'食環署', 'Food and Environmental Hygiene Department', '香港食環署'),
    (r'虛擬資產.*條例|立法會', 'Legislative Council Complex', '香港立法會綜合大樓'),
    (r'邦瀚斯|\bBonhams\b', 'Bonhams', '邦瀚斯'),
    (r'橙縣.*機場|約翰韋恩.*機場', 'John Wayne Airport', '橙縣機場'),
    (r'國資委|中國國務院', 'State Council of the People’s Republic of China', '中國國務院'),
    (r'巴西', 'Brazil', '巴西'),
    (r'新加坡', 'Singapore', '新加坡'),
    (r'印尼.*鎳礦|鎳礦', 'Nickel mining in Indonesia', '印尼鎳礦產業'),
    (r'南沙', 'Nansha District', '廣州南沙'),
    (r'香港仔', 'Aberdeen, Hong Kong', '香港仔'),
    (r'香港', 'Hong Kong', '香港'),
    (r'泰國', 'Thailand', '泰國'),
    (r'柬埔寨', 'Cambodia', '柬埔寨'),
    (r'菲律賓', 'Philippines', '菲律賓'),
    (r'印尼|印度尼西亞', 'Indonesia', '印尼'),
    (r'越南', 'Vietnam', '越南'),
    (r'馬來西亞', 'Malaysia', '馬來西亞'),
    (r'寮國|老撾', 'Laos', '寮國'),
]
IMAGE_FIELDS = ('image_url','image_approved','image_kind','image_subject','image_credit','image_license','image_license_url','image_source_url','image_file_title')
LAST_CALL=0.0
REJECTIONS=Counter()

def reject(reason):
    REJECTIONS[reason]+=1
    return None

class Plain(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]
    def handle_data(self,data): self.parts.append(data)

def plain(value):
    if not isinstance(value,str): return ''
    parser=Plain(); parser.feed(value); return ' '.join(html.unescape(''.join(parser.parts)).split())

def trusted(url,host,prefix='/'):
    try:
        p=urlsplit(url)
        return p.scheme=='https' and p.hostname==host and p.port in (None,443) and not p.username and not p.password and unquote(p.path).startswith(prefix)
    except (ValueError,TypeError): return False

def api(endpoint,params):
    global LAST_CALL
    query=urlencode({'format':'json','formatversion':2,**params})
    for attempt in range(2):
        time.sleep(max(0,0.65-(time.monotonic()-LAST_CALL)))
        LAST_CALL=time.monotonic()
        req=Request(endpoint+'?'+query,headers={'User-Agent':UA,'Accept':'application/json'})
        try:
            with urlopen(req,timeout=8) as r:
                # Reject unexpected redirects and oversized responses.
                if not trusted(r.geturl(),urlsplit(endpoint).hostname,'/w/api.php'): raise ValueError('unexpected API URL')
                raw=r.read(1_500_001)
                if len(raw)>1_500_000: raise ValueError('oversized response')
                data=json.loads(raw)
            if 'error' in data: raise ValueError('API returned error')
            return data
        except HTTPError as exc:
            if exc.code not in (429,503) or attempt: raise
            try: delay=int(exc.headers.get('Retry-After','3'))
            except (TypeError,ValueError): delay=3
            if delay>15: raise
            time.sleep(max(2,delay))
    return {}

def value(meta,k):
    row=meta.get(k,{})
    return row.get('value','') if isinstance(row,dict) else ''

def approved_license(meta):
    short=plain(value(meta,'LicenseShortName'))
    url=plain(value(meta,'LicenseUrl'))
    # Match the actual CC deed path, not merely a free-text label.
    try: p=urlsplit(url)
    except ValueError: return None
    if p.scheme not in ('http','https') or p.hostname!='creativecommons.org' or p.username or p.password or p.port not in (None,80,443): return None
    path=p.path.rstrip('/')
    m=re.fullmatch(r'/licenses/(by|by-sa)/(2\.0|2\.5|3\.0|4\.0)',path)
    if m:
        expected='CC '+m.group(1).upper()+' '+m.group(2)
        if short.casefold()!=expected.casefold(): return None
        return expected,'https://creativecommons.org'+path+'/'
    if path=='/publicdomain/zero/1.0' and short.casefold() in ('cc0','cc0 1.0'):
        return 'CC0 1.0','https://creativecommons.org/publicdomain/zero/1.0/'
    if path=='/publicdomain/mark/1.0' and short.casefold() in ('public domain','public domain mark') and plain(value(meta,'Copyrighted')).casefold()=='false':
        return 'Public domain','https://creativecommons.org/publicdomain/mark/1.0/'
    return None

def validate_file(page,subject):
    if page.get('missing') or not page.get('imageinfo'): return reject('missing_imageinfo')
    title=page.get('title','')
    if re.search(r'\b(?:logo|icon|flag|seal|coat of arms|wordmark|symbol|map|diagram|screenshot|banner|collage)\b',title,re.I): return reject('non_photo_title')
    info=page['imageinfo'][0]
    if info.get('mime') not in ('image/jpeg','image/png','image/webp') or info.get('width',0)<500 or info.get('height',0)<280: return reject('mime_or_size')
    # Commons API may return protocol-relative URLs or alternate description paths.
    # Use the authoritative namespace-6 page title to construct the canonical file link.
    if not title.startswith('File:') or page.get('ns',6)!=6: return reject('invalid_file_title')
    source='https://commons.wikimedia.org/wiki/'+quote(title.replace(' ','_'),safe=':')
    def normalize_url(u):
        if not isinstance(u,str): return ''
        if u.startswith('//'): return 'https:'+u
        if u.startswith('http://upload.wikimedia.org/'): return 'https://'+u[7:]
        return u
    thumb=''
    for candidate in (info.get('thumburl'),info.get('url')):
        candidate=normalize_url(candidate)
        if trusted(candidate,'upload.wikimedia.org','/wikipedia/commons/'):
            thumb=candidate; break
    if not thumb:
        reject('image_or_source_url')
        if REJECTIONS['image_or_source_url']<=5:
            print('Rejected URL sample:',repr(str(info.get('thumburl',''))[:250]),repr(str(info.get('url',''))[:250]),flush=True)
        return None
    meta=info.get('extmetadata',{})
    if plain(value(meta,'Restrictions')): return reject('restrictions')
    license=approved_license(meta)
    if not license: return reject('license_metadata')
    artist=plain(value(meta,'Artist')); attribution=plain(value(meta,'Attribution')); credit=plain(value(meta,'Credit'))
    # Require usable attribution even for CC0/PD: missing metadata is not approved.
    if not artist and not attribution: return reject('missing_artist')
    credit_text=attribution or ' · '.join(dict.fromkeys(x for x in (artist,credit) if x))
    if not credit_text or len(credit_text)>500 or credit_text.casefold() in ('unknown','unknown author','不詳'): return reject('invalid_credit')
    return {'image_url':thumb,'image_approved':True,'image_kind':'reference','image_subject':subject,'image_credit':credit_text,'image_license':license[0],'image_license_url':license[1],'image_source_url':source,'image_file_title':title}

@lru_cache(maxsize=100)
def lookup(wiki_title,subject):
    data=api(ENWIKI,{'action':'query','titles':wiki_title,'redirects':1,'prop':'pageimages|pageprops','piprop':'name','pilicense':'free'})
    pages=data.get('query',{}).get('pages',[])
    lead=pages[0].get('pageimage') if len(pages)==1 and not pages[0].get('missing') and 'disambiguation' not in pages[0].get('pageprops',{}) else None
    props={'prop':'imageinfo','iiprop':'url|size|mime|extmetadata','iiurlwidth':500,'iiextmetadatafilter':'LicenseShortName|LicenseUrl|Artist|Credit|Attribution|Restrictions|Copyrighted'}
    if lead:
        data=api(COMMONS,{'action':'query','titles':'File:'+lead,**props})
        for page in data.get('query',{}).get('pages',[]):
            image=validate_file(page,subject)
            if image: return image
    else: reject('no_wikipedia_lead')
    # Search filenames for the exact subject phrase, not unrelated generic photos.
    data=api(COMMONS,{'action':'query','generator':'search','gsrnamespace':6,'gsrlimit':12,'gsrsearch':'intitle:"'+wiki_title.replace('"','')+'"',**props})
    pages=data.get('query',{}).get('pages',[])
    if not pages: reject('no_commons_search_results')
    def normalize(text): return ' '.join(re.findall(r'\w+',text.casefold()))
    phrase=normalize(wiki_title)
    for page in sorted(pages,key=lambda p:p.get('index',999)):
        if phrase not in normalize(page.get('title','')):
            reject('subject_filename_mismatch'); continue
        image=validate_file(page,subject)
        if image: return image
    return None

def match_subject(story):
    title=story.get('title','')
    if not isinstance(title,str): return None,'no_subject_match'
    for pattern,wiki,subject in SUBJECTS:
        if re.search(pattern,title,re.I): return (wiki,subject),'matched'
    return None,'no_subject_match'

class ArticleImages(ArticleParser):
    def __init__(self):
        super().__init__(); self.candidates=[]
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs); a=dict(attrs)
        if tag=='meta' and a.get('name') in ('twitter:image','twitter:image:src'):
            self.candidates.append(a.get('content',''))
        if tag=='img' and 'article' in self.stack and not any(x in self.stack for x in ('aside','nav','footer','header')):
            self.candidates.append(a.get('data-src') or a.get('src') or '')

def extra_images(url):
    p=urlsplit(url); origin=f'{p.scheme}://{p.netloc}'
    if not robots(origin).can_fetch(AGENT,url): return []
    parser=ArticleImages(); parser.feed(read(url))
    if parser.blocked: return []
    return [urljoin(url,x) for x in parser.candidates if x]

def publisher_image(story, extractor=extract_publisher, used=None):
    for source in story.get('sources', []):
        url=source.get('url','')
        try:
            if not publisher_allowed(url): continue
            result=extractor(source)
            candidates=[result.get('image_candidate','')]
            def eligible(image):
                u=urlsplit(image)
                return (u.scheme=='https' and u.hostname and not u.username and not u.password and u.port in (None,443)
                    and image not in (used or set()) and not re.search(r'(?:default[-_]?image|placeholder|favicon|logo|avatar|social[-_]?default|tracking|pixel)',u.path,re.I))
            if not any(eligible(i) for i in candidates):
                candidates.extend(extra_images(url))
            for image in candidates:
                if not eligible(image): continue
                return {'image_url':image,'image_approved':False,'image_kind':'publisher_preview','image_subject':story.get('title',''),'image_credit':source.get('name') or urlsplit(url).hostname,'image_source_url':url,'image_license':'Unverified — local preview only'}
        except Exception as exc:
            reject('publisher_'+type(exc).__name__)
    return None

# Prefer concrete subjects; generic headquarters/country photos are not useful.
PRODUCT_FALLBACK={'Octopus card','Apple Watch','Motional','Johor Bahru–Singapore Rapid Transit System','John Wayne Airport','Warren Buffett','Michael Caine','Jensen Huang','Maria Ressa','Jose Chameleone','Paul McGuinness','Hong Kong University of Science and Technology','Pantone','International Criminal Court'}
def enrich(edition, resolver=lookup, publisher=publisher_image):
    if edition.get('schema_version')!=2 or not isinstance(edition.get('stories'),list): raise ValueError('Expected V2 edition')
    counts=Counter(); used=set(); errors=0; REJECTIONS.clear(); lookup.cache_clear()
    for s in edition['stories']:
        for k in IMAGE_FIELDS: s.pop(k,None)
        s.pop('supporting_images',None)
        match,_=match_subject(s)
        image=None
        try: image=publisher(s,used=used)
        except Exception as exc: reject('publisher_'+type(exc).__name__)
        if not image and match and match[0] in PRODUCT_FALLBACK and errors<5:
            try: image=resolver(*match)
            except Exception as exc:
                errors+=1; reject('lookup_'+type(exc).__name__)
        if image and image['image_url'] not in used:
            used.add(image['image_url']); s.update(image); counts[image['image_kind']]+=1
        else:
            s.update(image_url=None,image_kind='illustration',image_approved=True,image_subject=s.get('title',''),image_credit='The Daily Brief',image_license='Original editorial illustration')
            counts['illustration']+=1
        print(f"Image {s['id']}: {s['image_kind']}",flush=True)
    print('Image rejection details:',dict(REJECTIONS),flush=True)
    print('Image preview:',dict(counts),flush=True)
    print('Photo coverage:',counts['publisher_preview']+counts['reference'],'/',len(edition['stories']),flush=True)
    print('Visual coverage (including illustrations):',sum(counts.values()),'/',len(edition['stories']),flush=True)
    edition['image_preview']={'policy':'publisher_first_v5','counts':dict(counts),'rejections':dict(REJECTIONS),'rights_screening':'publisher URLs unverified; local preview only; Commons automated screening; original illustrations'}
    return edition

def main():
    p=argparse.ArgumentParser(); p.add_argument('input',nargs='?',default='v2_preview.json'); p.add_argument('output',nargs='?',default='v2_preview_images.json'); a=p.parse_args()
    edition=json.loads(Path(a.input).read_text(encoding='utf-8'))
    result=enrich(edition)
    Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Dry-run image preview written:',a.output,flush=True)

if __name__=='__main__': main()
