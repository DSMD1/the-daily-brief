"""Synthetic offline source preparation tests. No real prose or network."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import test_newsroom_source_preparation as p

NOW=dt.datetime(2026,12,26,12,tzinfo=p.UTC)
DATE='2026-12-23T11:00:00+00:00'
def spec(ch='row_latest',sid='R1',pos=1):
    url='https://restofworld.org/2026/test/' if ch=='row_latest' else 'https://www.ipsnews.net/2026/12/test-'+str(pos)+'/'
    return dict(id=sid,channel=ch,position=pos,family=ch,topic_hint='fixture',link=url,target=url,date=DATE)

def doc(s,*,genre='NewsArticle',extra='',body=None,date=DATE,canonical=None,section=''):
    entity={'@type':genre,'url':s['target'],'datePublished':date,'headline':'SYNTHETIC_TITLE',
            'author':{'@type':'Person','name':'SYNTHETIC_AUTHOR'},'articleSection':section,
            'articleBody':'JSONLD_BODY_MUST_NOT_BE_USED'}
    if body is None:
        body='<article><div class="entry-content"><p>FIRST_TEST_PARAGRAPH '+('x'*130)+'</p><p>SECOND_TEST_PARAGRAPH '+('y'*130)+' <a href="https://external.test/data">data</a></p></div></article>'
    return ('<html><head><link rel="canonical" href="'+(canonical or s['target'])+'">'
            '<script type="application/ld+json">'+json.dumps({'@graph':[entity]})+'</script>'+extra+
            '</head><body><h1>SYNTHETIC_TITLE</h1>'+body+'</body></html>').encode()

class Prep(unittest.TestCase):
    def test_frozen_url_and_tracking(self):
        url=spec()['target']
        self.assertEqual(p.target_url(url+'?utm_source=rss&utm_medium=rss&utm_campaign=feeds','row_latest'),url)
        for x in (url+'?arbitrary=1',url+'#x',url.replace('restofworld.org','other.test'),url.replace('https','http')):
            with self.subTest(x=x),self.assertRaises(p.FeedError):p.target_url(x,'row_latest')
    def test_parent_hash_and_selection(self):
        leads=[]
        for sid,ch,pos,_ in p.SELECTION:
            s=spec(ch,sid,pos)
            leads.append(dict(channel=ch,position=pos,family=ch,link=s['link'],declared_date_utc=DATE,
                              age_bucket='over_36h_within_7d_declared_only',scope='publisher_feed_link_only',original_text_ready=False))
        leads+= [{'channel':'unused','position':n} for n in range(17)]
        raw=json.dumps(dict(version='59.6.1h',run_id=p.PARENT_RUN,head_sha=p.PARENT_HEAD,leads=leads)).encode()
        with self.assertRaises(p.FeedError):p.freeze(raw)
        with patch.object(p,'PARENT_HASH',hashlib.sha256(raw).hexdigest()):
            self.assertEqual([s['id'] for s in p.freeze(raw)],['R1','I3','I7'])
    def test_robots_rule_precedence(self):
        target=spec()['target']
        self.assertFalse(p.robot_rules(b'User-agent: *\nDisallow: /2026/*\n',target))
        self.assertTrue(p.robot_rules(b'User-agent: *\nDisallow: /\nAllow: /2026/test/$\n',target))
        self.assertTrue(p.robot_rules(b'User-agent: *\nDisallow: /\nUser-agent: TheDailyBrief-SourceReadinessPilot\nAllow: /\n',target))
        self.assertTrue(p.robot_rules(b'',target))
        with self.assertRaises(p.FeedError):p.robot_rules(b'<html>bad</html>',target)
    def test_readable_article_scoped_signals(self):
        r=p.assess(spec(),doc(spec()),{})
        self.assertEqual(r['status'],'readable_identity_date_matched')
        self.assertEqual(r['declared_genre_signal'],'declared_news_type_only')
        self.assertEqual(r['paragraphs'],2)
        self.assertEqual(r['external_link_host_count'],1)
        self.assertTrue(r['byline_signal_present'])
        self.assertTrue(r['preparation_candidate'])
        self.assertFalse(r['original_packet_ready'])
        self.assertNotIn('SYNTHETIC',json.dumps(r))
        self.assertNotIn('FIRST_TEST',json.dumps(r))
    def test_opinion_not_reporting(self):
        self.assertEqual(p.assess(spec(),doc(spec(),genre='OpinionNewsArticle'),{})['declared_genre_signal'],'declared_opinion_or_commentary')
        self.assertEqual(p.assess(spec(),doc(spec(),genre='NewsArticle',section='Opinion'),{})['declared_genre_signal'],'declared_opinion_or_commentary')
        self.assertEqual(p.assess(spec(),doc(spec(),genre='Article'),{})['declared_genre_signal'],'genre_unconfirmed')
    def test_identity_or_date_conflict(self):
        for raw in (doc(spec(),canonical='https://restofworld.org/2026/other/'),
                    doc(spec(),date='2026-12-20T00:00:00Z'),
                    doc(spec(),extra='<meta property="article:published_time" content="2026-12-21">')):
            with self.assertRaises(p.FeedError):p.assess(spec(),raw,{})
    def test_no_whole_page_or_jsonld_body_fallback(self):
        for body in ('<main><p>'+('x'*500)+'</p></main>','<article><aside><p>'+('x'*500)+'</p></aside></article>',
                     '<article><p>'+('x'*500)+'</p></article>'):
            with self.assertRaises(p.FeedError):p.assess(spec(),doc(spec(),body=body),{})
    def test_ambiguous_scopes(self):
        body=''.join('<article><div class="entry-content"><p>'+('x'*200)+'</p><p>'+('y'*200)+'</p></div></article>' for _ in range(2))
        with self.assertRaises(p.FeedError):p.assess(spec(),doc(spec(),body=body),{})
    def test_header_meta_directive(self):
        with self.assertRaises(p.FeedError):p.assess(spec(),doc(spec()),{'X-Robots-Tag':'noarchive'})
        with self.assertRaises(p.FeedError):p.assess(spec(),doc(spec(),extra='<meta name="robots" content="noai">'),{})
    def test_fixed_observation_and_archive(self):
        specs=[spec(ch,sid,pos) for sid,ch,pos,_ in p.SELECTION];calls=[]
        def fetch(url):
            calls.append(url)
            if url==p.ROBOTS['row_latest']:return b'User-agent: *\nDisallow: /',{}
            if url==p.ROBOTS['ips_general']:return b'User-agent: *\nAllow: /',{}
            if url==specs[1]['target']:raise urllib.error.HTTPError(url,301,'redirect',{},None)
            if url==specs[2]['target']:return doc(specs[2]),{}
            self.fail('unexpected URL '+url)
        a,b=p.observe(specs,fetch,lambda:NOW,'123','a'*40)
        self.assertEqual(calls,[*p.ROBOTS.values(),specs[1]['target'],specs[2]['target']])
        self.assertEqual(a['requests_attempted'],4)
        self.assertEqual([x['status'] for x in a['cases']],['held','http_error','readable_identity_date_matched'])
        self.assertEqual(a['preparation_candidates'],1)
        self.assertEqual(a['source_ready_packets'],0)
        self.assertEqual(a['model_calls'],0)
        self.assertFalse(a['publication_authorized'])
        for x in b['cases']:
            self.assertFalse(set(x)&{'link','date','position'})
        self.assertNotIn('SYNTHETIC',json.dumps(a))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'out'
            p.write_outputs(path,a,b,version=p.VERSION)
            m=json.loads((path/'manifest.json').read_bytes())
            self.assertEqual(m['version'],p.VERSION)
            for name,record in m['files'].items():
                raw=(path/name).read_bytes()
                self.assertEqual(record,{'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    def test_robots_unavailable_does_not_fetch_sources(self):
        calls=[]
        def get(url):
            calls.append(url);raise TimeoutError()
        a,b=p.observe([spec(ch,sid,pos) for sid,ch,pos,_ in p.SELECTION],get,lambda:NOW,'123','a'*40)
        self.assertEqual(calls,list(p.ROBOTS.values()))
        self.assertEqual(a['source_requests_attempted'],0)
        self.assertEqual(a['preparation_candidates'],0)

if __name__=='__main__':unittest.main()
