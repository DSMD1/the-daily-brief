"""V59.6.1f: read-only original-source access diagnostic on frozen official leads."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import signal
from html.parser import HTMLParser
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from urllib.robotparser import RobotFileParser

from test_gdelt_discovery_pilot import UTC, NoRedirect, FeedError, timeout_handler, check_dispatch, json_bytes

VERSION='59.6.1f'
PARENT_HASH='33727f44f0c324274a1c3a70e531e34950f03372625d26d50579b22ed8e198c5'
PARENT_RUN='51821916172'
PARENT_HEAD='030812a5785b9a57c15f6b6e56653c188d0e3dbf'
SELECTION=(('H1','hk_isd_zh',1,'public_service'),('H2','hk_isd_zh',14,'policy'),('U1','uk_press',2,'international_statement'))
AGENT='TheDailyBrief-SourceReadinessPilot/1.0'
ROBOTS='https://www.info.gov.hk/robots.txt'
MAX_BYTES=3_000_000
TIMEOUT=20
VOID=set('area base br col embed hr img input link meta param source track wbr'.split())
EXCEPTION=re.compile(r'third.party copyright|not covered by the open government licen[cs]e|all rights reserved|版權所有|未經許可|不得轉載',re.I)

def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())

def freeze(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_HASH:
        raise FeedError('parent_hash_mismatch')
    d=json.loads(raw)
    if d['run_id']!=PARENT_RUN or d['head_sha']!=PARENT_HEAD or len(d['leads'])!=32:
        raise FeedError('parent_identity_mismatch')
    selected=[]
    for sid,ch,pos,role in SELECTION:
        rows=[x for x in d['leads'] if x['channel']==ch and x['position']==pos]
        if len(rows)!=1 or not rows[0].get('title'):
            raise FeedError('frozen_case_missing')
        row=rows[0]
        u=urllib.parse.urlsplit(row['link'])
        if u.scheme!='https' or u.username or u.password or u.port not in (None,443) or u.query or u.fragment:
            raise FeedError('bad_frozen_url')
        if ch=='hk_isd_zh':
            if u.hostname!='www.info.gov.hk' or not re.fullmatch(r'/gia/general/\d{6}/\d{2}/P\d{13}\.htm',u.path):
                raise FeedError('bad_hk_url')
            target=row['link']
        else:
            if u.hostname!='www.gov.uk' or not re.fullmatch(r'/government/news/[a-z0-9-]+',u.path):
                raise FeedError('bad_uk_url')
            target='https://www.gov.uk/api/content'+u.path
        selected.append(dict(id=sid,role=role,family=row['family'],position=pos,channel=ch,
                             link=row['link'],target=target,title=row['title'],date=row['declared_date_utc'][:10]))
    return selected

def fetch(url):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
    req=urllib.request.Request(url,headers={'User-Agent':AGENT,'Accept-Encoding':'identity',
        'Accept':'text/html, application/json, text/plain'})
    old=signal.signal(signal.SIGALRM,timeout_handler)
    signal.setitimer(signal.ITIMER_REAL,TIMEOUT)
    try:
        with opener.open(req,timeout=TIMEOUT) as r:
            if r.geturl()!=url or r.status!=200 or r.headers.get('Content-Encoding','identity').strip().lower()!='identity':
                raise FeedError('unexpected_response')
            raw=r.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise FeedError('response_limit')
            return raw,dict(r.headers.items())
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,old)

class ScopedHTML(HTMLParser):
    """Only explicit HK body container or UK API body; no whole-page fallback."""
    def __init__(self,hk):
        super().__init__(convert_charrefs=True)
        self.hk=hk
        self.stack=[]
        self.parts=[]
        self.title=[]
        self.visible=[]
        self.directive=False
        self.body_hits=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        marker=(a.get('id') or '').lower()
        if tag=='meta' and (a.get('name') or '').lower() in ('robots','googlebot'):
            self.directive |= bool(re.search(r'noarchive|nosnippet|noai',a.get('content') or '',re.I))
        outer=self.stack[-1] if self.stack else ('',False,False,False)
        body=outer[1] or (self.hk and marker in ('contentbody','content_body','pressreleasebody')) or not self.hk
        hidden=outer[2] or tag in ('script','style','noscript','nav','footer','aside') or bool(a.get('aria-hidden')=='true')
        title=outer[3] or tag in ('title','h1') or marker in ('pressrelease','pressreleasetitle','contenttitle')
        if self.hk and marker in ('contentbody','content_body','pressreleasebody'):
            self.body_hits+=1
        if tag in ('p','br','div','li') and body and not hidden:
            self.parts.append('\n')
        if tag not in VOID:
            self.stack.append((tag,body,hidden,title))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                if self.stack[i][1] and tag in ('p','div','li'):
                    self.parts.append('\n')
                del self.stack[i:]
                break
    def handle_data(self,data):
        state=self.stack[-1] if self.stack else ('',not self.hk,False,False)
        if state[2]: return
        self.visible.append(data)
        if state[3]: self.title.append(data)
        if state[1]: self.parts.append(data)
    def rows(self):
        return [' '.join(x.split()) for x in ''.join(self.parts).splitlines() if x.strip()]

def assess(spec,raw,headers):
    try:
        text=raw.decode('utf-8-sig')
    except UnicodeError as e:
        raise FeedError('encoding') from e
    if any(re.search(r'noarchive|nosnippet|noai',v,re.I) for k,v in headers.items() if k.lower()=='x-robots-tag'):
        raise FeedError('header_directive')
    hk=spec['channel']=='hk_isd_zh'
    if hk:
        p=ScopedHTML(True);p.feed(text);p.close()
        title_match=norm(spec['title']) in norm(' '.join(p.title))
        y,m,d=spec['date'].split('-')
        visible=' '.join(p.visible)
        date_match=bool(re.search(fr'{y}\s*年\s*0?{int(m)}\s*月\s*0?{int(d)}\s*日|{spec["date"]}',visible))
        rows=p.rows()
        if p.body_hits!=1: raise FeedError('hk_body_container_unconfirmed')
    else:
        try: doc=json.loads(text)
        except ValueError as e: raise FeedError('invalid_uk_json') from e
        if not isinstance(doc,dict) or doc.get('base_path')!=urllib.parse.urlsplit(spec['link']).path:
            raise FeedError('uk_path_mismatch')
        title_match=norm(str(doc.get('title','')))==norm(spec['title'])
        date_match=str(doc.get('first_published_at',''))[:10]==spec['date']
        body=(doc.get('details') or {}).get('body')
        if not isinstance(body,str) or not body.strip(): raise FeedError('uk_body_missing')
        p=ScopedHTML(False);p.feed(body);p.close()
        rows=p.rows()
    if p.directive: raise FeedError('meta_directive')
    if not title_match or not date_match: raise FeedError('title_or_date_mismatch')
    if EXCEPTION.search(' '.join(rows)):
        raise FeedError('explicit_reuse_exception')
    rows=[x for x in rows if len(x)>=15 and not re.match(r'^(完|Ends|發稿時間|Issued at|新聞公報|Back to top)',x,re.I)]
    n=sum(map(len,rows))
    if n<60: raise FeedError('insufficient_scoped_prose')
    # Original text is read transiently. No prose, quotes, attachments or raw HTML saved.
    # This is a technical readiness observation, not an accepted source packet.
    return dict(status='readable_identity_matched',paragraphs=len(rows),characters=n,
        text_sha256=hashlib.sha256('\n'.join(rows).encode()).hexdigest(),
        title_match=True,date_match=True,
        retention_scope='hk_linked_body_scope_unconfirmed' if hk else 'uk_ogl_route_joint_statement_review_pending',
        original_packet_ready=False,semantic_identity_review_pending=True)

def failure(e):
    if isinstance(e,urllib.error.HTTPError): return dict(status='http_error',http_status=e.code)
    if isinstance(e,FeedError): return dict(status='held',reason=str(e))
    return dict(status='network_failure',error_type=type(e).__name__)

def observe(specs,get,now,run,head):
    start=now(); attempts=0
    robots=None; rstatus='unavailable'
    try:
        attempts+=1
        raw,_=get(ROBOTS)
        rules=raw.decode('utf-8-sig')
        if '<html' in rules.lower() or '<!doctype' in rules.lower() or (rules.strip() and not re.search(r'^\s*user-agent\s*:',rules,re.I|re.M)):
            raise FeedError('robots_format_unconfirmed')
        robots=RobotFileParser(); robots.parse(rules.splitlines())
        rstatus='parsed'
    except urllib.error.HTTPError as e:
        if e.code==404:
            robots=RobotFileParser();robots.parse([]);rstatus='not_found'
        else: rstatus='http_error'
    except (FeedError,TimeoutError,OSError,UnicodeError,urllib.error.URLError): pass
    rows=[]
    for spec in specs:
        report={k:spec[k] for k in ('id','role','family','position','channel','link','date')}
        report['original_packet_ready']=False
        if spec['channel']=='hk_isd_zh' and (robots is None or not robots.can_fetch(AGENT,spec['link'])):
            report.update(status='held',reason='robots_unavailable_or_disallowed',attempted=False)
        else:
            attempts+=1;report['attempted']=True
            try:
                raw,headers=get(spec['target'])
                report['response_bytes']=len(raw)
                report.update(assess(spec,raw,headers))
            except (FeedError,TimeoutError,OSError,urllib.error.URLError) as e:
                report.update(failure(e))
        rows.append(report)
    private=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT_RUN,parent_sha256=PARENT_HASH,
        observed_at=start.isoformat(),finished_at=now().isoformat(),requests_attempted=attempts,
        source_requests_attempted=sum(x['attempted'] for x in rows),robots_status=rstatus,
        selected=len(rows),model_calls=0,source_ready_packets=0,publication_authorized=False,
        cases=rows,counts=dict(Counter(x['status'] for x in rows)))
    summary={k:v for k,v in private.items() if k!='cases'}
    summary['cases']=[{k:v for k,v in x.items() if k not in ('link','date','position','text_sha256')} for x in rows]
    assert attempts<=4
    return private,summary

def write_outputs(out,private,summary):
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    files={k:json_bytes(v) for k,v in [('readiness-private.json',private),('readiness-summary.json',summary)]}
    manifest=dict(version=VERSION,run_id=private['run_id'],head_sha=private['head_sha'],
        files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()},publication_authorized=False)
    files['manifest.json']=json_bytes(manifest)
    for n,b in files.items():
        with (out/n).open('xb') as f:f.write(b)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test',action='store_true');ap.add_argument('--input',type=Path)
    ap.add_argument('--output',type=Path);ap.add_argument('--reservation',type=Path)
    args=ap.parse_args()
    if args.self_test:
        import unittest
        if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromName('test_source_readiness_pilot_cases')).wasSuccessful():raise SystemExit(1)
        return
    if not all((args.input,args.output,args.reservation)):ap.error('missing arguments')
    run,head=check_dispatch(os.environ,args.reservation.read_text())
    specs=freeze(args.input.read_bytes())
    if args.output.exists():raise SystemExit('existing output')
    os.umask(0o077)
    a,b=observe(specs,fetch,lambda:dt.datetime.now(UTC),run,head)
    write_outputs(args.output,a,b)
    print(json_bytes(b).decode(),end='')
if __name__=='__main__':main()
