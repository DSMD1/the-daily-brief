"""V59.6.1i: frozen contextual newsroom original-source preparation pilot."""
import argparse
from collections import Counter,defaultdict
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse

from test_gdelt_discovery_pilot import UTC, FeedError, check_dispatch, json_bytes
from test_source_readiness_pilot import fetch, AGENT, VOID, failure
from test_source_portfolio_pilot import write_outputs

VERSION='59.6.1i'
PARENT_HASH='099e430cc0b8eabe546e85b9e18ea518660b76ef200ce745d2749685a2eb0454'
PARENT_RUN='51827736504'
PARENT_HEAD='04f3cb7642bb1ce61deaded275a42dd914bb2706'
SELECTION=(('R1','row_latest',1,'work_technology'),('I3','ips_general',3,'poverty'),
           ('I7','ips_general',7,'fisheries_conservation'))
HOSTS={'row_latest':('restofworld.org','www.restofworld.org'),
       'ips_general':('www.ipsnews.net','ipsnews.net')}
ROBOTS={'row_latest':'https://restofworld.org/robots.txt',
        'ips_general':'https://www.ipsnews.net/robots.txt'}
DIRECTIVE=re.compile(r'\b(?:noarchive|nosnippet|noai|noimageai|no-store)\b',re.I)
BODY_MARKERS={'entry-content','article-body','article-content','story-body',
              'post-content','article__body','post__content','story-content','articleBody'}
HIDDEN_MARKERS=re.compile(r'(^|[-_\s])(related|share|social|newsletter|advertisement|advertising|cookie|promo|comments|sidebar|caption|byline)([-_\s]|$)',re.I)
ARTICLE_TYPES={'Article','NewsArticle','ReportageNewsArticle','OpinionNewsArticle',
               'AnalysisNewsArticle','BackgroundNewsArticle','ReviewNewsArticle',
               'BlogPosting','Report','ScholarlyArticle'}

def target_url(link,ch):
    try:
        u=urllib.parse.urlsplit(link)
        if u.scheme!='https' or u.hostname not in HOSTS[ch] or u.username or u.password or u.port not in (None,443) or u.fragment:
            raise ValueError()
        expected=r'/\d{4}/[a-z0-9-]+/' if ch=='row_latest' else r'/\d{4}/\d{2}/[a-z0-9-]+/'
        if not re.fullmatch(expected,u.path): raise ValueError()
        if u.query:
            if ch!='row_latest' or sorted(urllib.parse.parse_qsl(u.query,strict_parsing=True))!=[
                ('utm_campaign','feeds'),('utm_medium','rss'),('utm_source','rss')]:
                raise ValueError()
        # Remove only exact RSS attribution parameters, not arbitrary query state.
        return urllib.parse.urlunsplit(('https',u.hostname,u.path,'',''))
    except (ValueError,KeyError,TypeError):
        raise FeedError('bad_frozen_url')

def freeze(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_HASH: raise FeedError('parent_hash_mismatch')
    d=json.loads(raw)
    if d['version']!='59.6.1h' or d['run_id']!=PARENT_RUN or d['head_sha']!=PARENT_HEAD or len(d['leads'])!=20:
        raise FeedError('parent_identity_mismatch')
    result=[]
    for sid,ch,pos,hint in SELECTION:
        rows=[x for x in d['leads'] if x['channel']==ch and x['position']==pos]
        if len(rows)!=1: raise FeedError('frozen_case_missing')
        row=rows[0]
        if row['age_bucket']!='over_36h_within_7d_declared_only' or row['scope']!='publisher_feed_link_only' or row['original_text_ready']:
            raise FeedError('parent_scope_mismatch')
        target=target_url(row['link'],ch)
        if urllib.parse.urlsplit(target).hostname!=urllib.parse.urlsplit(ROBOTS[ch]).hostname:
            raise FeedError('robots_host_mismatch')
        result.append(dict(id=sid,channel=ch,position=pos,family=row['family'],
                           topic_hint=hint,link=row['link'],target=target,date=row['declared_date_utc']))
    return result

def robot_rules(raw,target,agent=AGENT):
    """Conservative matching for uncomplicated ASCII paths; longest rule wins."""
    text=raw.decode('utf-8-sig')
    if '<html' in text.lower() or '<!doctype' in text.lower() or (text.strip() and not re.search(r'^\s*user-agent\s*:',text,re.I|re.M)):
        raise FeedError('robots_format_unconfirmed')
    groups=[]; names=[]; rules=[]; has_rule=False
    for line in text.splitlines():
        line=line.split('#',1)[0].strip()
        if ':' not in line: continue
        key,val=(x.strip() for x in line.split(':',1));key=key.lower()
        if key=='user-agent':
            if has_rule:
                groups.append((names,rules));names=[];rules=[];has_rule=False
            names.append(val.lower())
        elif key in ('allow','disallow') and names:
            has_rule=True
            if val: rules.append((key,val))
    if names: groups.append((names,rules))
    token=agent.split('/',1)[0].lower()
    matched=[(max((len(n) if n!='*' else 0 for n in names if n=='*' or n in token),default=-1),rules) for names,rules in groups]
    best=max((n for n,_ in matched),default=-1)
    if best<0: return True
    path=urllib.parse.urlsplit(target).path
    hits=[]
    for score,rules in matched:
        if score!=best: continue
        for kind,pattern in rules:
            # Standard wildcard and end-anchor handling. Frozen paths are ASCII.
            end=pattern.endswith('$')
            literal=pattern[:-1] if end else pattern
            if '%' in literal:
                literal=urllib.parse.unquote(literal)
            regex='^'+'.*'.join(re.escape(v) for v in literal.split('*'))+('$' if end else '')
            if re.search(regex,path):
                hits.append((len(literal.replace('*','')),kind=='allow'))
    return max(hits,default=(0,True))[1]

class ArticleHTML(HTMLParser):
    def __init__(self, *, ips_layout=False):
        super().__init__(convert_charrefs=True)
        self.ips_layout=ips_layout; self.ips_roots={}; self.ips_headings=set(); self.ips_features=set()
        self.stack=[]; self.zones={}; self.next_zone=0
        self.pars=defaultdict(list); self.links=defaultdict(set)
        self.h1=[]; self.meta=defaultdict(list); self.canonical=[]; self.ld=[]
        self.json_parts=None; self.par=None; self.directive=False; self.rel_author=False
    def handle_starttag(self,tag,attrs):
        # WordPress templates may omit optional paragraph end tags. Match the
        # observed direct-child semantics for IPS without changing generic mode.
        if self.ips_layout and tag in ('p','div','section','article','ul','ol','h1','h2','h3','h4','blockquote','figure','table','hr') and any(x[0]=='p' for x in self.stack):
            self.handle_endtag('p')
        a=dict(attrs)
        outer=self.stack[-1] if self.stack else ('',False,None,False)
        marker=((a.get('id') or '')+' '+(a.get('class') or '')).strip()
        hidden=outer[1] or tag in ('script','style','noscript','nav','footer','aside','header','figure','button','form') or a.get('aria-hidden')=='true' or 'hidden' in a or bool(HIDDEN_MARKERS.search(marker))
        z=outer[2]
        explicit=bool(set(marker.split())&BODY_MARKERS) or a.get('itemprop')=='articleBody'
        classes=set((a.get('class') or '').split())
        # IPS observed layout: direct paragraphs in a single WordPress post root,
        # not an arbitrary "entry" class elsewhere or the entire page.
        if self.ips_layout:
            if (not hidden and tag=='div' and re.fullmatch(r'post-\d+',a.get('id') or '')
                    and {'entry','post','type-post','status-publish','hentry'}<=classes):
                self.next_zone+=1;z=self.next_zone;self.zones[z]=3
                self.ips_roots[z]=len(self.stack)+1
                if 'articletype-feature' in classes:self.ips_features.add(z)
            if (not hidden and tag=='h1' and 'entry_title' in classes and z in self.ips_roots
                    and len(self.stack)==self.ips_roots[z]):
                self.ips_headings.add(z)
        elif not hidden and (explicit or tag=='article'):
            priority=2 if explicit else 1
            if z is None or self.zones[z]<priority:
                self.next_zone+=1;z=self.next_zone;self.zones[z]=priority
        if tag=='meta':
            key=(a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            val=a.get('content') or ''
            if key in ('robots','googlebot') and DIRECTIVE.search(val): self.directive=True
            if key in ('og:url','og:title','article:published_time','article:section','author','datepublished','headline'):
                self.meta[key].append(val)
        if tag=='link' and 'canonical' in (a.get('rel') or '').lower().split():
            self.canonical.append(a.get('href') or '')
        if tag=='script' and (a.get('type') or '').lower()=='application/ld+json':
            self.json_parts=[]
        if tag=='time' and a.get('itemprop')=='datePublished':
            self.meta['datepublished'].append(a.get('datetime') or '')
        if tag=='a' and 'author' in (a.get('rel') or '').lower().split(): self.rel_author=True
        if tag=='a' and not hidden and z is not None and (not self.ips_layout or (self.par and self.par[0]==z)):
            try:
                u=urllib.parse.urlsplit(a.get('href') or '')
                if u.scheme in ('http','https') and u.hostname:
                    self.links[z].add(u.hostname.lower())
            except ValueError: pass
        heading=outer[3] or tag=='h1'
        if tag=='p' and not hidden and z is not None and (not self.ips_layout or self.ips_roots.get(z)==len(self.stack)):
            self.flush_par();self.par=(z,[])
        if tag not in VOID: self.stack.append((tag,hidden,z,heading))
    def handle_endtag(self,tag):
        if tag=='script' and self.json_parts is not None:
            try: self.ld.append(json.loads(''.join(self.json_parts)))
            except (ValueError,RecursionError): pass
            self.json_parts=None
        if tag=='p': self.flush_par()
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_data(self,data):
        if self.json_parts is not None:
            self.json_parts.append(data)
        outer=self.stack[-1] if self.stack else ('',False,None,False)
        if outer[1]: return
        if outer[3]: self.h1.append(data)
        if self.par and outer[2]==self.par[0]: self.par[1].append(data)
    def flush_par(self):
        if self.par:
            z,parts=self.par
            val=' '.join(''.join(parts).split())
            if len(val)>=30: self.pars[z].append(val)
            self.par=None
    def close(self):
        super().close();self.flush_par()

def articles(values):
    pending=list(values);result=[]
    while pending:
        node=pending.pop()
        if isinstance(node,list): pending.extend(node)
        elif isinstance(node,dict):
            ty=node.get('@type',[])
            ty=[ty] if isinstance(ty,str) else ty if isinstance(ty,list) else []
            if any(isinstance(x,str) and x in ARTICLE_TYPES for x in ty): result.append(node)
            if '@graph' in node: pending.append(node['@graph'])
    return result

def same_page(value,target,ch):
    if not isinstance(value,str) or not value.strip(): return False
    try:
        u=urllib.parse.urlsplit(urllib.parse.urljoin(target,value))
        t=urllib.parse.urlsplit(target)
        return (u.scheme=='https' and u.hostname in HOSTS[ch] and not u.username and not u.password
                and u.port in (None,443) and u.path.rstrip('/')==t.path.rstrip('/'))
    except ValueError: return False

def published_match(value,date):
    if not isinstance(value,str) or not value.strip(): return False
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
            return dt.date.fromisoformat(value)==dt.datetime.fromisoformat(date).date()
        v=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        if v.tzinfo is None: return v.date()==dt.datetime.fromisoformat(date).date()
        return v.astimezone(UTC).date()==dt.datetime.fromisoformat(date).date()
    except ValueError: return False

def assess(spec,raw,headers,*,ips_layout=False):
    if any(DIRECTIVE.search(v) for k,v in headers.items() if k.lower()=='x-robots-tag'):
        raise FeedError('header_directive')
    try: text=raw.decode('utf-8-sig')
    except UnicodeError as e: raise FeedError('encoding') from e
    p=ArticleHTML(ips_layout=ips_layout)
    try: p.feed(text);p.close()
    except (ValueError,RecursionError) as e: raise FeedError('html_parse_failure') from e
    if p.directive: raise FeedError('meta_directive')
    ch=spec['channel'];target=spec['target']
    ids=p.canonical+p.meta['og:url']
    if not ids or not all(same_page(v,target,ch) for v in ids):
        raise FeedError('canonical_missing_or_conflicting')
    candidates=articles(p.ld)
    # Keep matching article entities; only use a single unscoped entity if no
    # competing article entity exists. No JSON-LD article body used.
    matched=[]
    for a in candidates:
        identity=a.get('url') or a.get('mainEntityOfPage') or a.get('@id')
        if isinstance(identity,dict): identity=identity.get('@id') or identity.get('url')
        if same_page(identity,target,ch): matched.append(a)
    if not matched and len(candidates)==1:
        a=candidates[0];identity=a.get('url') or a.get('mainEntityOfPage') or a.get('@id')
        if not identity: matched=[a]
    dates=p.meta['article:published_time']+p.meta['datepublished']+[a.get('datePublished') for a in matched]
    dates=[v for v in dates if v]
    if not dates or not all(published_match(v,spec['date']) for v in dates):
        raise FeedError('published_date_missing_or_conflicting')
    title=bool(''.join(p.h1).strip() or any(p.meta['og:title']) or any(a.get('headline') for a in matched))
    if not title: raise FeedError('headline_missing')
    if ips_layout and (ch!='ips_general' or len(p.ips_roots)!=1 or set(p.ips_roots)!=p.ips_headings):
        raise FeedError('ips_exact_post_root_or_headline_unconfirmed')
    zones=[z for z,rows in p.pars.items() if rows]
    if not zones: raise FeedError('scoped_article_body_missing')
    priority=max(p.zones[z] for z in zones)
    zones=[z for z in zones if p.zones[z]==priority]
    if len(zones)!=1: raise FeedError('ambiguous_article_body')
    z=zones[0];rows=p.pars[z];n=sum(map(len,rows))
    if len(rows)<2 or n<200: raise FeedError('insufficient_scoped_prose')
    types=set()
    for a in matched:
        ty=a.get('@type',[])
        types.update(x for x in ([ty] if isinstance(ty,str) else ty if isinstance(ty,list) else []) if isinstance(x,str) and x in ARTICLE_TYPES)
    labels=[str(v).strip().casefold() for v in p.meta['article:section']]
    for a in matched:
        val=a.get('articleSection')
        labels.extend(str(v).strip().casefold() for v in (val if isinstance(val,list) else [val]) if isinstance(v,str))
    if 'OpinionNewsArticle' in types or any(v in ('opinion','commentary','editorial','op-eds','op-ed') for v in labels):
        genre='declared_opinion_or_commentary'
    elif 'AnalysisNewsArticle' in types or any(v=='analysis' for v in labels):
        genre='declared_analysis'
    elif ips_layout and z in p.ips_features:
        genre='declared_feature'
    elif types & {'NewsArticle','ReportageNewsArticle'}:
        genre='declared_news_type_only'
    else: genre='genre_unconfirmed'
    author=bool(p.rel_author or any(v.strip() for v in p.meta['author']) or any(a.get('author') for a in matched))
    external=len(p.links[z]-set(HOSTS[ch]))
    return dict(status='readable_identity_date_matched',headline_present=True,
                canonical_identity_matched=True,declared_publication_day_matched=True,
                byline_signal_present=author,declared_genre_signal=genre,
                article_schema_types=sorted(types),body_scope='ips_direct_post_paragraphs' if priority==3 else 'explicit_body' if priority==2 else 'article_element',
                paragraphs=len(rows),characters=n,external_link_host_count=external,
                preparation_candidate=True,original_packet_ready=False,
                semantic_review_pending=True,retained_body_scope='not_established',
                model_transfer_scope='not_established')

def observe(specs,get,now,run,head):
    start=now();rules={};statuses={};attempts=0
    for ch,url in ROBOTS.items():
        attempts+=1
        try:
            raw,_=get(url)
            # Validate syntax before any source request; test each target below.
            robot_rules(raw,url)
            rules[ch]=raw;statuses[ch]='parsed'
        except urllib.error.HTTPError as e:
            if e.code==404: rules[ch]=b'';statuses[ch]='not_found'
            else: statuses[ch]='http_error'
        except (FeedError,UnicodeError,TimeoutError,OSError,urllib.error.URLError):
            statuses[ch]='unavailable_or_unconfirmed'
    cases=[]
    for spec in specs:
        report={k:spec[k] for k in ('id','channel','position','family','topic_hint','link','date')}
        report.update(original_packet_ready=False,preparation_candidate=False,attempted=False)
        ch=spec['channel']
        if ch not in rules or not robot_rules(rules[ch],spec['target']):
            report.update(status='held',reason='robots_unavailable_or_disallowed')
        else:
            attempts+=1;report['attempted']=True
            try:
                raw,headers=get(spec['target'])
                report['response_bytes']=len(raw)
                report.update(assess(spec,raw,headers))
            except (FeedError,TimeoutError,OSError,urllib.error.URLError) as e:
                report.update(failure(e))
        cases.append(report)
    private=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT_RUN,parent_sha256=PARENT_HASH,
                 observed_at=start.isoformat(),finished_at=now().isoformat(),requests_attempted=attempts,
                 source_requests_attempted=sum(x['attempted'] for x in cases),robots_status=statuses,
                 selected=len(cases),model_calls=0,source_ready_packets=0,publication_authorized=False,
                 preparation_candidates=sum(x['preparation_candidate'] for x in cases),
                 cases=cases,counts=dict(Counter(x['status'] for x in cases)))
    summary={k:v for k,v in private.items() if k!='cases'}
    summary['cases']=[{k:v for k,v in x.items() if k not in ('link','date','position')} for x in cases]
    assert attempts<=5 and len(cases)==3
    return private,summary

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test',action='store_true');ap.add_argument('--input',type=Path)
    ap.add_argument('--output',type=Path);ap.add_argument('--reservation',type=Path)
    a=ap.parse_args()
    if a.self_test:
        import unittest
        suite=unittest.defaultTestLoader.loadTestsFromName('test_newsroom_source_preparation_cases')
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
        return
    if not all((a.input,a.output,a.reservation)):ap.error('missing arguments')
    run,head=check_dispatch(os.environ,a.reservation.read_text())
    specs=freeze(a.input.read_bytes())
    if a.output.exists():raise SystemExit('existing output')
    os.umask(0o077)
    private,summary=observe(specs,fetch,lambda:dt.datetime.now(UTC),run,head)
    write_outputs(a.output,private,summary,version=VERSION)
    print(json_bytes(summary).decode(),end='')

if __name__=='__main__':main()
