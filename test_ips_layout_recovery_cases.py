"""Offline IPS layout fixtures; no real publisher prose."""
import hashlib
import json
import unittest
from unittest.mock import patch
import urllib.error

import test_ips_layout_recovery as j
from test_newsroom_source_preparation import assess,FeedError
from test_newsroom_source_preparation_cases import spec,doc,NOW

ROOT='entry post-999 post type-post status-publish format-standard hentry articletype-feature'
def ips_body(root=ROOT,*,id='post-999',include_title=True):
    return ('<div id="'+id+'" class="'+root+'">'+('<h1 class="entry_title">SYNTHETIC_TITLE</h1>' if include_title else '')+
            '<div class="featimg"><p>CAPTION '+('z'*400)+'</p></div>'
            '<p>FIRST '+('x'*130)+' <a href="https://evidence.test/a">link</a></p>'
            '<div id="related_articles"><p>RELATED '+('z'*400)+' <a href="https://related.test/a">link</a></p></div>'
            '<p>SECOND '+('y'*130)+'</p>'
            '<div class="wp-caption"><p>CAPTION '+('z'*400)+'</p></div></div>'
            '<aside><p>SIDEBAR '+('z'*500)+'</p></aside>')
def ips_spec(sid='I3',pos=3):
    return spec('ips_general',sid,pos)

class IPSRecovery(unittest.TestCase):
    def test_observed_root_and_direct_paragraphs(self):
        s=ips_spec();r=assess(s,doc(s,body=ips_body()),{},ips_layout=True)
        self.assertEqual(r['body_scope'],'ips_direct_post_paragraphs')
        self.assertEqual(r['paragraphs'],2)
        self.assertLess(r['characters'],300)
        self.assertEqual(r['external_link_host_count'],1)
        self.assertEqual(r['declared_genre_signal'],'declared_feature')
        self.assertTrue(r['preparation_candidate'])
        self.assertFalse(r['original_packet_ready'])
    def test_no_generic_or_wrong_root_fallback(self):
        s=ips_spec()
        for body in (ips_body(root='entry post'),ips_body(id='sidebar'),ips_body(include_title=False),
                     '<article><p>'+('x'*500)+'</p><p>'+('y'*500)+'</p></article>'):
            with self.subTest(body=body[:40]),self.assertRaises(FeedError):
                assess(s,doc(s,body=body),{},ips_layout=True)
    def test_optional_paragraph_end_tag(self):
        s=ips_spec()
        body=ips_body().replace('</p><div id="related_articles">','<div id="related_articles">',1)
        result=assess(s,doc(s,body=body),{},ips_layout=True)
        self.assertEqual(result['paragraphs'],2)
        self.assertEqual(result['external_link_host_count'],1)
    def test_multiple_post_roots_held(self):
        s=ips_spec()
        with self.assertRaises(FeedError):
            assess(s,doc(s,body=ips_body()+ips_body(id='post-1000')),{},ips_layout=True)
    def test_prior_generic_remains_unchanged(self):
        s=ips_spec()
        with self.assertRaises(FeedError):
            assess(s,doc(s,body=ips_body()),{})
    def test_opinion_precedes_feature(self):
        s=ips_spec()
        r=assess(s,doc(s,body=ips_body(),genre='OpinionNewsArticle'),{},ips_layout=True)
        self.assertEqual(r['declared_genre_signal'],'declared_opinion_or_commentary')
    def test_parent_freeze_and_exact_failure(self):
        cases=[]
        for sid,pos in j.IDS:
            s=ips_spec(sid,pos)
            cases.append(dict(s,status='held',reason='scoped_article_body_missing',original_packet_ready=False))
        cases.append({'id':'R1'})
        raw=json.dumps(dict(version='59.6.1i',run_id=j.PARENT_RUN,head_sha=j.PARENT_HEAD,cases=cases)).encode()
        with self.assertRaises(FeedError):j.freeze(raw)
        with patch.object(j,'PARENT_HASH',hashlib.sha256(raw).hexdigest()):
            self.assertEqual([x['id'] for x in j.freeze(raw)],['I3','I7'])
    def test_bounded_observation(self):
        specs=[ips_spec(sid,pos) for sid,pos in j.IDS];calls=[]
        def get(url):
            calls.append(url)
            if url==j.ROBOTS['ips_general']:return b'User-agent: *\nAllow: /',{}
            if url==specs[0]['target']:raise urllib.error.HTTPError(url,301,'redirect',{},None)
            if url==specs[1]['target']:return doc(specs[1],body=ips_body()),{}
            self.fail('unexpected URL')
        a,b=j.observe(specs,get,lambda:NOW,'1','a'*40)
        self.assertEqual(calls,[j.ROBOTS['ips_general'],*(s['target'] for s in specs)])
        self.assertEqual(a['requests_attempted'],3)
        self.assertEqual(a['preparation_candidates'],1)
        self.assertEqual(a['source_ready_packets'],0)
        self.assertEqual(a['model_calls'],0)
        self.assertNotIn('SYNTHETIC',json.dumps(a))
        self.assertNotIn('link',b['cases'][1])
    def test_robots_unavailable_held(self):
        calls=[]
        def get(url):calls.append(url);raise TimeoutError()
        a,b=j.observe([ips_spec(sid,pos) for sid,pos in j.IDS],get,lambda:NOW,'1','a'*40)
        self.assertEqual(calls,[j.ROBOTS['ips_general']])
        self.assertEqual(a['source_requests_attempted'],0)

if __name__=='__main__':unittest.main()
