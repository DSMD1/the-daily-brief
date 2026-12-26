"""V59.6.1k: validate/project a manually reviewed frozen evidence reference.

Research-only. This is a contract replay, not automated fact checking,
a Writer input, content acquisition or publication authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import unittest
from copy import deepcopy

VERSION='59.6.1k'
PARENT_HASH='f234543b49be571d54efedb682c52438979660ba0bb8a1b63f0e1b8c18cab300'
EXPECTED_IDS=('R1','U1','I7')
ROLES={
    'R1':('context','contributor_analysis','readable_previous','context_or_labeled_recommended_candidate',True),
    'U1':('primary_statement','official_joint_statement','readable_previous','attributed_standalone_candidate',True),
    'I7':('feature_reporting','publisher_feature','held_robots_unconfirmed','manual_reference_only_automation_hold',False),
}
EXPECTED_ANCHORS={
    'R1':{'A1':('corroborated_attributed','attributed_context_only'),
          'A2':('unavailable','exclude'),'A3':('not_reviewed','exclude'),
          'A4':('attributed_opinion','attributed_viewpoint_only')},
    'U1':{'U1-A':('primary_attributed','attributed_statement_only'),
          'U1-B':('primary_attributed','attributed_statement_only'),
          'U1-C':('primary_attributed','attributed_statement_only')},
    'I7':{},
}
FACT_USES={'attributed_context_only','attributed_statement_only'}

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def project(d):
    require(d.get('version')==VERSION,'version')
    require(d.get('raw_article_text_stored') is False and d.get('publication_authorized') is False,'nonpublication_contract')
    require(d.get('external_writer_calls')==0 and d.get('source_ready_packets')==0,'writer_not_authorized')
    require(d.get('reviewed_routes')==3 and d.get('accessed_routes')==2,'route_census')
    cases=d.get('cases')
    require(isinstance(cases,list) and tuple(c.get('id') for c in cases)==EXPECTED_IDS,'exact_cases')
    refs=[]
    for c in cases:
        cid=c['id']
        require(tuple(c.get(k) for k in ('role','genre','automated_access','placement','reference_ready'))==ROLES[cid],'frozen_editorial_role')
        require(c.get('writer_ready') is False,'case_writer_not_authorized')
        require(isinstance(c.get('limitations'),list) and c['limitations'],'limitations_missing')
        anchors=c.get('anchors')
        require(isinstance(anchors,list),'anchors_missing')
        require(len(anchors)==len(EXPECTED_ANCHORS[cid]),'anchor_count')
        require({a.get('id') for a in anchors}==set(EXPECTED_ANCHORS[cid]),'anchor_identity')
        selected=[]
        for a in anchors:
            status,use=EXPECTED_ANCHORS[cid][a['id']]
            require((a.get('status'),a.get('use'))==(status,use),'anchor_disposition_changed')
            require(isinstance(a.get('qualifier'),str) and a['qualifier'].strip(),'qualifier_missing')
            if use in FACT_USES:
                require(c['reference_ready'] is True and c['automated_access']!='held_robots_unconfirmed','held_case_fact')
                require(isinstance(a.get('fact'),str) and a['fact'].strip(),'fact_missing')
                source=a.get('source_url') or c.get('source_url')
                require(isinstance(source,str) and source.startswith('https://'),'source_missing')
                selected.append(dict(id=a['id'],fact=a['fact'],qualifier=a['qualifier'],source_url=source,use=use))
            else:
                require('fact' not in a,'excluded_or_opinion_as_fact')
        refs.append(dict(id=cid,role=c['role'],genre=c['genre'],automated_access=c['automated_access'],
                         placement=c['placement'],reference_ready=c['reference_ready'],
                         writer_ready=False,facts=selected,limitations=list(c['limitations'])))
    return dict(version=VERSION,review_type='manual_reference_contract_only',
                cases=refs,reference_ready_cases=sum(c['reference_ready'] for c in refs),
                admitted_fact_anchors=sum(len(c['facts']) for c in refs),
                source_ready_packets=0,model_calls=0,publication_authorized=False)

def load_exact(raw):
    require(hashlib.sha256(raw).hexdigest()==PARENT_HASH,'frozen_reference_hash')
    return project(json.loads(raw))

def summary(reference):
    return {**{k:v for k,v in reference.items() if k!='cases'},
            'cases':[{k:v for k,v in c.items() if k not in ('facts','limitations')}|
                     {'admitted_fact_anchors':len(c['facts'])} for c in reference['cases']]}

def fixture():
    cases=[]
    for cid in EXPECTED_IDS:
        role,genre,access,placement,ready=ROLES[cid]
        anchors=[]
        for aid,(st,use) in EXPECTED_ANCHORS[cid].items():
            a=dict(id=aid,status=st,use=use,qualifier='SYNTHETIC_LIMIT')
            if use in FACT_USES:a['fact']='SYNTHETIC_FACT'
            anchors.append(a)
        cases.append(dict(id=cid,role=role,genre=genre,automated_access=access,placement=placement,
                          reference_ready=ready,writer_ready=False,anchors=anchors,
                          source_url='https://example.test/fixture',limitations=['SYNTHETIC_LIMIT']))
    return dict(version=VERSION,raw_article_text_stored=False,publication_authorized=False,
                external_writer_calls=0,source_ready_packets=0,reviewed_routes=3,accessed_routes=2,cases=cases)

class ContractTests(unittest.TestCase):
    def test_reference_projection(self):
        r=project(fixture()); self.assertEqual(r['admitted_fact_anchors'],4)
        self.assertEqual(r['reference_ready_cases'],2)
        self.assertEqual([len(x['facts']) for x in r['cases']],[1,3,0])
        self.assertEqual(r['source_ready_packets'],0)
    def test_context_cannot_be_promoted(self):
        d=fixture();d['cases'][0]['placement']='attributed_standalone_candidate'
        with self.assertRaises(ValueError):project(d)
    def test_opinion_not_fact(self):
        d=fixture();d['cases'][0]['anchors'][3]['fact']='unsupported'
        with self.assertRaises(ValueError):project(d)
    def test_unavailable_reference_not_fact(self):
        d=fixture();d['cases'][0]['anchors'][1]['status']='corroborated_attributed'
        with self.assertRaises(ValueError):project(d)
    def test_required_qualifier(self):
        d=fixture();d['cases'][1]['anchors'][1]['qualifier']=''
        with self.assertRaises(ValueError):project(d)
    def test_hold_not_auto_released(self):
        d=fixture();d['cases'][2]['automated_access']='readable_previous'
        with self.assertRaises(ValueError):project(d)
    def test_writer_not_authorized(self):
        d=fixture();d['cases'][1]['writer_ready']=True
        with self.assertRaises(ValueError):project(d)
    def test_publication_not_authorized(self):
        d=fixture();d['publication_authorized']=True
        with self.assertRaises(ValueError):project(d)
    def test_no_case_replacement(self):
        d=fixture();d['cases'][2]['id']='other'
        with self.assertRaises(ValueError):project(d)
    def test_no_raw_or_unauthorized_source(self):
        d=fixture();d['raw_article_text_stored']=True
        with self.assertRaises(ValueError):project(d)
        d=fixture();d['cases'][1]['source_url']='http://example.test'
        with self.assertRaises(ValueError):project(d)
    def test_hash_rejects_unpinned_input(self):
        with self.assertRaises(ValueError):load_exact(json.dumps(fixture()).encode())
    def test_public_summary_no_facts(self):
        s=json.dumps(summary(project(fixture())))
        self.assertNotIn('SYNTHETIC',s)
        self.assertNotIn('example.test',s)
        self.assertNotIn('"facts"',s)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test',action='store_true')
    ap.add_argument('--input',type=Path)
    a=ap.parse_args()
    if a.self_test:
        if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ContractTests)).wasSuccessful():raise SystemExit(1)
    elif a.input:
        print(json.dumps(summary(load_exact(a.input.read_bytes())),indent=2))
    else:ap.error('specify --self-test or --input')
