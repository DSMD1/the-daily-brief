"""V57.6.3 bounded regression test; existing daily workflow untouched."""
import argparse,json,unittest
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_gap as gap
import test_event_consolidation as existing
import event_relationship as model
from test_editorial_efficiency import canonical,sha,need,exact,chunks

VERSION='57.6.3'
CACHE=Path('.v57_6_3_relationship_cache')
REPORT=Path('editorial-relationship-regression-report.json')
LIMIT=8
# Predeclared headline-level expectations, not externally verified facts.
# Some cases intentionally permit uncertainty; narrow acceptance does not measure general accuracy.
CASES=[
 ('passport_overlap',60,346,('same_event','uncertain'),('equivalent','complementary','uncertain','not_comparable')),
 ('researcher_angle',96,377,('same_event','uncertain'),('equivalent','complementary','uncertain','not_comparable')),
 ('passport_breach_angle',60,411,('same_event','uncertain'),('equivalent','complementary','uncertain','not_comparable')),
 ('election_duplicate',428,432,('same_event',),('equivalent','complementary','uncertain')),
 ('election_inauguration',258,432,('related_event','different_event'),('not_comparable',)),
 ('party_support_election',432,460,('related_event','different_event'),('not_comparable',)),
 ('candidate_debate_election',432,510,('related_event','different_event'),('not_comparable',)),
 ('pay_testimony',321,767,('related_event','different_event'),('not_comparable',)),
 ('pay_analysis',767,802,('same_event','uncertain'),('equivalent','complementary','uncertain','not_comparable')),
 ('childcare_duplicate',330,375,('same_event',),('equivalent','complementary','uncertain')),
 ('two_leaders',160,463,('related_event','different_event'),('not_comparable',)),
 ('two_investigations',269,314,('related_event','different_event'),('not_comparable',)),
 ('budget_currency',142,205,('same_event','uncertain'),('equivalent','uncertain','not_comparable')),
 ('bus_scope',18,176,('same_event','uncertain'),('possible_conflict','uncertain','not_comparable')),
]
def fixture_proposal(i,title,kind='event'):
    return {'id':i,'source_ids':[i],'original_sources':[{'id':i,'title':title}],'title':title,'section':'fixture','tier':'recommended','kind':kind}

def prepare(r):
    need(sha(canonical(r))==gap.INTEGRATION_HASH,'Frozen report mismatch')
    need(r['complete'] is True,'Incomplete report')
    pool={x['id']:x for x in r['baseline']['candidates']}
    def p(i):
        s=pool[i];return {'id':i,'source_ids':[i],'original_sources':[{'id':i,'title':s['title'],'publisher':s['publisher'],'date':s['published_at']}],'title':s['title'],'kind':'event','section':'fixture','tier':'recommended'}
    data=[];expected={}
    for label,a,b,ident,info in CASES:
        k=f'{a}:{b}';data.append({'pair_id':k,'a':p(a),'b':p(b)})
        expected[k]={'case':label,'identity':list(ident),'information':list(info)}
    need(len(data)==14 and len(expected)==14,'Regression panel mismatch')
    return data,expected

def assess(row,item,expected):
    resolved=model.resolve(row,item['a'],item['b'])
    legacy=resolved['legacy']; a=item['a'];b=item['b']
    groups,blocked=existing.consolidate([a,b],{legacy['pair_id']:legacy})
    merged=len(groups)==1
    exp=expected[row['pair_id']]
    identity_ok=resolved['identity'] in exp['identity']
    info_ok=resolved['information'] in exp['information']
    return {'pair_id':row['pair_id'],'case':exp['case'],'expected':exp,'resolved':resolved,'identity_ok':identity_ok,'information_ok':info_ok,'merged':merged,'passed':identity_ok and info_ok,'source_ids_after':sorted({i for g in groups for i in g['source_ids']})}

def adapt_row(row,item,_):
    # Existing resumable row-level validation; only wrapper differs.
    return {'id':row['id'],'decision':model.validate_row(row['decision'],item['pair'])}

# Render one unambiguous output schema for the resumable harness.
_RUBRIC,_EXAMPLE=model.PROMPT.split('每個 pair_id 一列，僅輸出 JSON object，唯一根層鍵 relationships，值為陣列。例 ',1)
_EXAMPLE_ROW=json.JSONDecoder().raw_decode(_EXAMPLE)[0]['relationships'][0]
PROMPT=_RUBRIC+'本實驗輸入為 focus 陣列，每個元素有 id 和 pair。每個 id 恰好一次，decision 的 pair_id 等於 pair.pair_id。只輸出 JSON object，唯一根層鍵 reviews，值為陣列。範例：'+json.dumps({'reviews':[{'id':'1:2','decision':_EXAMPLE_ROW}]},ensure_ascii=False)

class Regression(gap.Gap):
    def __init__(self,path,fake=None):
        self.r=json.loads(Path(path).read_text());self.data,self.expected=prepare(self.r)
        self.digest=sha(canonical([VERSION,gap.INTEGRATION_HASH,self.data,self.expected]))
        self.path=CACHE/'regression.json';self.fake=fake;self.stop='interrupted';self.out={}
        need(self.path.exists() or not any(CACHE.glob('*.json')),'Wrong checkpoint')
        self.s=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':self.digest,'tasks':{},'diagnostics':[]}
        need(self.s['version']==VERSION and self.s['input_sha256']==self.digest,'Checkpoint mismatch')
        self.save()
    def write(self):
        engine.atomic_json(REPORT,{'version':VERSION,'complete':self.stop=='complete','stop_reason':self.stop,'integration_sha256':gap.INTEGRATION_HASH,'input_sha256':self.digest,'request_ceiling':LIMIT,'api_attempts':dict(engine.ATTEMPTS),'diagnostics':self.s['diagnostics'],'results':self.out,'limitations':['14 selected headline regression fixtures with predeclared acceptable outcomes, not factual verification or general accuracy.','Production-compatible legacy adapter tested in isolation; not yet wired into integration.','No additional daily AI layer or new database.','All raw identity judgments and safety normalization flags retained.']})
    def run(self):
        engine.load_budget();orig=engine.request_model
        # This model hit its free daily limit during V57.6.2; avoid retrying it in this small experiment.
        engine.BLOCKED.add('gemini-3.8-flash')
        try:
            with patch.object(engine,'request_model',lambda m,p,k,s:self.log(orig,m,p,k,s)):
                focus=[{'id':p['pair_id'],'pair':p} for p in self.data]
                self.out['reviews']=[]
                for n,b in enumerate(chunks(focus,7)):
                    self.out['reviews']+=self.batch('regression_'+str(n),PROMPT,b,adapt_row);self.write()
                exact(self.out['reviews'],'id',self.expected)
                by={p['pair_id']:p for p in self.data}
                self.out['checks']=[assess(x['decision'],by[x['id']],self.expected) for x in self.out['reviews']]
                self.out['summary']={'passed':sum(x['passed'] for x in self.out['checks']),'total':len(self.data),'raw_identity_counts':dict(Counter(x['decision']['identity'] for x in self.out['reviews'])),'flags':dict(Counter(f for x in self.out['checks'] for f in x['resolved']['flags'])),'all_sources_preserved':all(x['source_ids_after']==sorted([by[x['pair_id']]['a']['id'],by[x['pair_id']]['b']['id']]) for x in self.out['checks'])}
                need(self.out['summary']['all_sources_preserved'],'Lost sources')
                # Editorial mismatches remain visible; workflow success is not editorial acceptance.
            self.stop='complete'
        except Exception as e:self.stop=type(e).__name__;raise
        finally:self.write()

class Tests(unittest.TestCase):
    def fixture(self):
        a=fixture_proposal(1,'incident X, 20 people');b=fixture_proposal(2,'incident X, 25 people')
        p={'pair_id':'1:2','a':a,'b':b}
        row={'pair_id':'1:2','identity':'same_event','perspective':'different_angle','information':'possible_conflict','mixed_a':False,'mixed_b':False,'reason':'same incident','information_reason':'different reports','evidence_a':{'source_id':1,'quote':'incident X'},'evidence_b':{'source_id':2,'quote':'incident X'}}
        return p,row
    def test_evidence_and_exact_pair_coverage(self):
        p,r=self.fixture();self.assertEqual(model.validate({'relationships':[r]},[p]),{'relationships':[r]})
        for v in ([],[r,r],[dict(r,evidence_a={'source_id':2,'quote':'incident X'})],[dict(r,evidence_a={'source_id':1,'quote':'invented'})]):
            self.assertRaises(ValueError,model.validate,{'relationships':v},[p])
    def test_conflict_not_identity_split(self):
        p,r=self.fixture();x=model.resolve(r,p['a'],p['b'])
        self.assertEqual(x['identity'],'same_event');self.assertIn('source_information_review',x['flags'])
        groups,_=existing.consolidate([p['a'],p['b']],{'1:2':x['legacy']});self.assertEqual(len(groups),1);self.assertEqual(groups[0]['source_ids'],[1,2])
    def test_distinct_events_not_conflict(self):
        p,r=self.fixture();x=model.resolve(dict(r,identity='related_event'),p['a'],p['b'])
        self.assertEqual(x['information'],'not_comparable');self.assertEqual(x['raw']['information'],'possible_conflict')
        groups,_=existing.consolidate([p['a'],p['b']],{'1:2':x['legacy']});self.assertEqual(len(groups),2)
    def test_independent_development_guard(self):
        p,r=self.fixture();x=model.resolve(dict(r,perspective='independent_development'),p['a'],p['b'])
        self.assertEqual(x['identity'],'uncertain');self.assertEqual(x['information'],'uncertain')
    def test_uncertainty_retains_relation(self):
        p,r=self.fixture();x=model.resolve(dict(r,identity='uncertain',information='equivalent'),p['a'],p['b'])
        self.assertEqual(x['information'],'uncertain');self.assertIn('identity_review_required',x['flags'])
        groups,_=existing.consolidate([p['a'],p['b']],{'1:2':x['legacy']});self.assertEqual(len(groups),2)
    def test_analysis_and_mixed_stay_separate(self):
        p,r=self.fixture()
        for a,row in [(dict(p['a'],kind='analysis_candidate'),r),(p['a'],dict(r,mixed_b=True))]:
            x=model.resolve(row,a,p['b']);self.assertEqual(x['identity'],'uncertain')
            groups,_=existing.consolidate([a,p['b']],{'1:2':x['legacy']});self.assertEqual(len(groups),2)
    def test_no_transitive_merge(self):
        p,r=self.fixture();third=fixture_proposal(3,'other report')
        def edge(k,rel):return {'pair_id':k,'relationship':rel,'reason':'fixture','mixed_a':False,'mixed_b':False}
        groups,blocked=existing.consolidate([p['a'],p['b'],third],{'1:2':edge('1:2','same_event'),'2:3':edge('2:3','same_event'),'1:3':edge('1:3','different_event')})
        self.assertEqual(len(groups),2);self.assertTrue(blocked);self.assertEqual(sorted(i for g in groups for i in g['source_ids']),[1,2,3])
    def test_multisource_exact_quote(self):
        p,r=self.fixture();p['a']['original_sources'].append({'id':3,'title':'other angle'});p['a']['source_ids'].append(3)
        self.assertEqual(model.validate_row(dict(r,evidence_a={'source_id':3,'quote':'other angle'}),p)['evidence_a']['source_id'],3)
    def test_no_silent_false_pass(self):
        p,r=self.fixture();x=assess(r,p,{r['pair_id']:{'case':'fixture','identity':['different_event'],'information':['not_comparable']}})
        self.assertFalse(x['passed']);self.assertTrue(x['merged'])
    def test_resume(self):
        g=Regression.__new__(Regression);g.s={'tasks':{},'diagnostics':[]};g.out={};g.save=lambda:None;g.write=lambda:None
        data=[{'id':'A'},{'id':'B'}]
        g.fake=lambda n,d:{'reviews':[{'id':'A'}]} if len(d['focus'])==2 else {'reviews':[]}
        self.assertRaises(ValueError,g.batch,'fixture','prompt',data,lambda r,u,d:r)
        self.assertEqual(len(g.s['tasks']),1)
        def resume(n,d):
            self.assertEqual([x['id'] for x in d['focus']],['B']);return {'reviews':[{'id':'B'}]}
        g.fake=resume;self.assertEqual(g.batch('fixture','prompt',data,lambda r,u,d:r),[{'id':'A'},{'id':'B'}])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--self-test',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE;base.LIMIT=LIMIT
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    elif a.prepare_only:
        data,expected=prepare(json.loads(Path(a.input).read_text()));print(json.dumps({'pairs':len(data),'cases':list(expected.values())},ensure_ascii=False))
    else:Regression(a.input).run()
