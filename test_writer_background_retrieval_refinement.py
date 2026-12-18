"""V58.3.5f: frozen discovery replay and one scoped document probe."""
import argparse,json,re,unittest
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from urllib.error import HTTPError
import extract_article as ex
import test_writer_targeted_background as prior
import test_writer_fresh_acquisition as ac
import test_source_discovery as discovery
import test_source_locator as locator
import test_writer_multisource_reference as ref
import edit_news_v2 as engine
VERSION='58.3.5f'
PIN='0cb425b750a7c21985088b8ca011bc1d07d03415d6d7fdc0be7785188f7e93a7'
LIMIT=16
NEWS_LIMIT=2
DOC=prior.DIRECT[0]
need=ref.need
# GOV.UK design-system rich text markers; hypothesis until live probe.
MARKER=re.compile(r'(?:^|\s)(?:govspeak|gem-c-govspeak)(?:\s|$)')
def plan(d,end,old):
    seen=set();rows=[];eligible=[]
    attempted={r['discovered_url'] for r in d['rows']}
    attempted.update(r['attempted_url'] for r in d['rows'] if r['attempted_url'])
    for i,a in enumerate(d['discovered_metadata'],1):
        u=a['url'];dest=u if ex.allowed(u) else locator.bing_destination(u)
        row={'index':i,'article':a,'destination':dest,'status':'eligible'}
        date=discovery.date(a.get('published_at',''))
        if not date or not end-timedelta(days=730)<=date<=end:row['status']='outside_window'
        elif u in attempted or dest in attempted:row['status']='previously_probed'
        elif not dest:row['status']='unresolved_no_direct_destination'
        elif not ex.allowed(dest):row['status']='outside_allowlist'
        elif ac.overlap(a,dest,None,old):row['status']='original_overlap'
        elif discovery.key(dest) in seen:row['status']='duplicate_destination'
        else:
            seen.add(discovery.key(dest))
            row['score']=len(discovery.terms(a['title'])&{'tv','licence','license','television','iplayer','streaming','rules','fee'})
            eligible.append(row)
        rows.append(row)
    eligible.sort(key=lambda r:(-r['score'],r['index']))
    for r in eligible[NEWS_LIMIT:]:r['status']='eligible_budget_hold'
    for r in eligible[:NEWS_LIMIT]:r['status']='selected_for_probe'
    return rows,eligible[:NEWS_LIMIT]
class Budget(prior.Budget):
    def fetch(self,url,limit):
        need(self.calls<LIMIT,'Refinement fetch ceiling')
        return super().fetch(url,limit)
def document_parse(page):
    # A document-only parser excludes generic news body markers and requires
    # visible paragraphs actually descended from the GOV.UK rich-text marker.
    class DocumentParser(ex.ArticleParser):
        def handle_starttag(self,tag,attrs):
            before=len(self.stack)
            super().handle_starttag(tag,attrs)
            if len(self.stack)>before:
                t,hidden,_=self.stack[-1]
                a=dict(attrs)
                hidden=hidden or bool(re.search(r'(?i)(?:display\s*:\s*none|visibility\s*:\s*hidden)',a.get('style','') or '')) or bool(set((a.get('class') or '').split())&{'govuk-visually-hidden','visually-hidden','hidden'})
                marked=bool(MARKER.search(a.get('class','') or ''))
                self.stack[-1]=(t,hidden,marked)
                if tag=='p':
                    self.current=(3,[]) if any(x[2] for x in self.stack) and not any(x[1] for x in self.stack) else None
    p=DocumentParser(MARKER);p.feed(page);p.close()
    # Capture document metadata, never use hidden structured body text.
    dates=[]
    def nodes(x):
        if isinstance(x,list):
            for y in x:yield from nodes(y)
        elif isinstance(x,dict):
            yield x
            if '@graph' in x:yield from nodes(x['@graph'])
    allnodes=[n for j in p.jsonld for n in nodes(j)]
    for n in allnodes:
        if any(k in n for k in ('datePublished','dateModified')):
            dates.append({k:n[k] for k in ('name','headline','datePublished','dateModified') if k in n})
    meta={'document_dates':dates,'rich_text_characters':len(''.join(p.body_parts)),'visible_paragraph_count':sum(t==3 for t,_ in p.rows)}
    if p.blocked:return 'nosnippet','',meta
    if any(str(n.get('isAccessibleForFree','')).lower()=='false' for n in allnodes):return 'paywall_declared','',meta
    # Require actual visible heading/title identity, no metadata-only body.
    if not any(ex.matches(DOC['title'],t) for t in (p.title,p.headline) if t):return 'headline_mismatch','',meta
    # Only explicit rich-text container paragraphs, not main-only navigation.
    # ArticleParser tier 3 also covers existing news body markers; require
    # GOV.UK marker in the HTML, not just arbitrary article markup.
    if not re.search(r'class\s*=\s*["\'][^"\']*\b(?:govspeak|gem-c-govspeak)\b',page,re.I):return 'document_marker_missing','',meta
    paragraphs=list(dict.fromkeys(s for tier,s in p.rows if tier==3))
    if len(paragraphs)<2 or ex.size(paragraphs)<180:return 'insufficient_visible_body','',meta
    body='\n'.join(paragraphs)
    return 'document',body[:ex.MAX_ARTICLE_CHARS],{**meta,'truncated':len(body)>ex.MAX_ARTICLE_CHARS}
def probe_document(budget):
    row={'candidate_id':'D01-refinement','url':DOC['url'],'retrieved_at':datetime.now(timezone.utc).isoformat(),'status':'not_attempted','text':'','characters':0,'text_sha256':None,'metadata':{},'source_evidence_authorized':False,'publication_authorized':False,'as_of_status':'pending_manual_temporal_review'}
    try:
        # Exact one document URL only, no alternate hosts or redirect targets.
        with patch.object(ex,'allowed',lambda u:u==DOC['url']):
            page,final=ex.read_page(DOC['url'])
        need(final==DOC['url'],'Document URL changed')
        status,body,meta=document_parse(page)
        row.update(status=status,text=body,characters=len(body),text_sha256=ref.sha(body.encode()) if body else None,metadata={**budget.pages.get(final,{}),**meta},resolved_url=final)
    except HTTPError as e:row['status']='http_'+str(e.code)
    except ValueError as e:row['status']=str(e) if str(e) in ('robots_disallowed','nosnippet','redirect_outside_allowlist','redirect_limit','response_too_large','Refinement fetch ceiling') else 'parse_error'
    except Exception as e:row['status']='unavailable_'+type(e).__name__
    return row
def run(a):
    q,c,end,old=prior.load(a);d=ref.load(a.previous,PIN)
    need(d['version']==prior.VERSION and d['cutoff']==end.isoformat() and d['question']==q and d['metrics']['complete'] and d['metrics']['body_available']==0,'Previous identity')
    need(len(d['discovered_metadata'])==54 and len(d['rows'])==7,'Frozen census')
    ledger,selected=plan(d,end,old)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False);budget=Budget();rows=[]
    def save(complete):
        m={'version':VERSION,'complete':complete,'frozen_metadata_rows':len(ledger),'screening_counts':dict(Counter(r['status'] for r in ledger)),'probe_statuses':dict(Counter(r['status'] for r in rows)),'probe_count':len(rows),'http_fetch_calls':budget.calls,'http_fetch_ceiling':LIMIT,'rss_searches':0,'gemini_api_requests':0,'body_available':sum(r['status'] in ('article','document') for r in rows),'new_background_verified':False,'publication_authorized':False}
        engine.atomic_json(out/'background-retrieval-refinement-review.json',{'version':VERSION,'previous_sha256':PIN,'cutoff':end.isoformat(),'question':q,'screening':ledger,'rows':rows,'metrics':m})
        engine.atomic_json(Path('writer-background-retrieval-refinement-report.json'),m)
    save(False);ex.robots.cache_clear();ex.resolve_google.cache_clear()
    with patch.object(ex,'fetch_once',budget.fetch):
        rows.append(probe_document(budget));save(False)
        for i,r in enumerate(selected,1):
            a={**r['article'],'url':r['destination'],'candidate_id':f'R{i:02d}','summary':''}
            result=prior.probe(a,'rss',old,budget)
            result.update(frozen_discovered_url=r['article']['url'],discovery_route='frozen_explicit_destination',source_evidence_authorized=False)
            rows.append(result);save(False)
    save(True)
class Tests(unittest.TestCase):
    def fixture(self):
        return {'title':'TV licence rules','source':'BBC','url':'https://bbc.co.uk/news/a','published_at':'2026-12-01T00:00:00+00:00'}
    def plan(self,articles,attempted=(),old=()):
        return plan({'discovered_metadata':articles,'rows':[{'discovered_url':u,'attempted_url':u} for u in attempted]},datetime.fromisoformat('2026-12-16T09:09:25+00:00'),old)
    def test_eligible(self):
        a=self.fixture();b={**a,'url':'https://example.invalid/a','title':'TV television licence streaming fee rules'}
        ledger,selected=self.plan([b,a]);self.assertEqual(ledger[0]['status'],'unresolved_no_direct_destination');self.assertEqual(selected[0]['destination'],a['url'])
    def test_bing(self):
        a={**self.fixture(),'url':'http://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fbbc.co.uk%2Fnews%2Fa'}
        self.assertEqual(self.plan([a])[1][0]['destination'],'https://bbc.co.uk/news/a')
    def test_no_retry(self):
        a=self.fixture();self.assertEqual(self.plan([a],[a['url']])[0][0]['status'],'previously_probed')
    def test_after_cutoff(self):
        a={**self.fixture(),'published_at':'2026-12-17T00:00:00+00:00'};self.assertFalse(self.plan([a])[1])
    def test_duplicate(self):
        a=self.fixture();self.assertEqual(len(self.plan([a,a])[1]),1)
    def test_original(self):
        a=self.fixture();self.assertFalse(self.plan([a],old=[{'event':'T04','url':a['url'],'title':a['title'],'body_sha256':''}])[1])
    def html(self,extra='',marker='govspeak'):
        return f'<html><head><title>{DOC["title"]}</title>{extra}</head><body><main><div class="{marker}"><p>{"Visible policy explanation with qualifying details. "*4}</p><p>{"Another visible paragraph about historical arrangements. "*4}</p><p hidden>Hidden content must not be retrieved.</p></div><nav><p>Navigation content must not be retrieved.</p></nav></main></body></html>'
    def test_document(self):
        status,body,_=document_parse(self.html());self.assertEqual(status,'document');self.assertNotIn('Hidden content',body);self.assertNotIn('Navigation content',body)
    def test_missing_marker(self):self.assertEqual(document_parse(self.html(marker='ordinary'))[0],'document_marker_missing')
    def test_unrelated_news_marker(self):
        page=self.html(marker='ordinary')+'<div class="govspeak"></div><div class="article-body"><p>'+('Unrelated content. '*30)+'</p><p>'+('Another unrelated paragraph. '*30)+'</p></div>'
        self.assertEqual(document_parse(page)[0],'insufficient_visible_body')
    def test_inline_hidden(self):
        page=self.html().replace('</div><nav>','<p style="display:none">Secret hidden text.</p></div><nav>')
        self.assertNotIn('Secret hidden text',document_parse(page)[1])
    def test_nosnippet(self):self.assertEqual(document_parse(self.html('<meta name="robots" content="nosnippet">'))[0],'nosnippet')
    def test_paywall(self):self.assertEqual(document_parse(self.html('<script type="application/ld+json">{"isAccessibleForFree":false}</script>'))[0],'paywall_declared')
    def test_budget(self):
        b=Budget();b.calls=LIMIT
        with self.assertRaises(ValueError):b.fetch(DOC['url'],1)
    def test_refusal(self):
        with patch.object(ex,'read_page',side_effect=HTTPError(DOC['url'],403,'fixture',{},None)) as m:
            r=probe_document(Budget());self.assertEqual(r['status'],'http_403');self.assertEqual(m.call_count,1)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    for k in ('inputs','reference','original','previous','output'):p.add_argument('--'+k)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Background retrieval refinement failed:',type(e).__name__);raise SystemExit(1)
