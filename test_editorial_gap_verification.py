"""V57.6.1 reverse identity review and focused gap verification; no publication."""
import argparse, json, unittest
from pathlib import Path
from collections import Counter
from itertools import combinations
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_gap as gap
from test_editorial_efficiency import need,canonical,sha,rows,exact,txt,chunks

VERSION='57.6.1'
CACHE=Path('.v57_6_1_verify_cache')
REPORT=Path('editorial-gap-verification-report.json')
LIMIT=36
GAP_HASH='605b940914947fb71b5dbcf3c47f7719afb18afaec942fa7f34cf1ab8389b4c7'
PAIR=base.RULE+'''逐對比較原始標題，獨立判斷是否同一具體事件。不要因題材、人物或同一長期脈絡相近而認定相同；須有當事人、具體行動/結果及事件時間等相符的正面證據。不同報道角度、更新數字或相同事件的不同幣值不必拆成事件；若數字矛盾應保留不確定性，不自行調和。不同政策決定、不同個案、不同會議或獨立發展保留各自身份。只有標題證據足夠才用 same_event；若不足用 uncertain，不猜測正文。每個 id 一列，a_excerpt 和 b_excerpt 必須各自逐字摘錄其原始標題的具體依據，reason 說明身份判斷而非重要性。JSON {"reviews":[{"id":"P001","relation":"same_event/distinct_related/distinct_unrelated/uncertain","a_excerpt":"標題原文片段","b_excerpt":"標題原文片段","reason":"身份理由"}]}。'''
BLIND=gap.BLIND+'''如同一來源可能含多個事件或身份有疑問，請在 uncertainty 說明，不能為了獨立成文而發明細節或混合事件。不知道歷史評級，請勿為迎合遺漏研究而提高價值。'''
MATCH=base.RULE+'''對每個 focus 與完整 catalog 的原始來源標題獨立比較，不知道之前的匹配或價值決定。catalog key 可能是同一原事件的暫定分離部分；僅對有正面身份證據的部分匹配，不因同主題或共用人物就合併。same_event/partial_coverage/related_only/no_match/uncertain。matches 每組引用正確 A/B 來源 ID；同一 key 可多組不同證據。novelty 分別判斷 new_information/no_new_information/conflicting_information/uncertain/not_applicable。同一數值的幣值轉換或等義表達不算新資訊；不一致死亡數字、時間等不應說成完全相同資訊；未核實衝突用 conflicting_information 或 uncertain，不擅自選真值。若沒有具體匹配，用 not_applicable 或 uncertain。每個 id 恰好一次。JSON {"reviews":[{"id":"V001","status":"same_event","matches":[{"key":"E001.S01","a_source":1,"b_source":2}],"reason":"身份正面證據","novelty":"no_new_information","novelty_reason":"比較原始標題的具體理由"}]}。'''

def prepare(r,a,g):
    sources,cat,provenance,controls,negative,ledger=gap.prepare(r,a)
    need(sha(canonical(g))==GAP_HASH and g['complete'] is True and g['integration_sha256']==gap.INTEGRATION_HASH and g['audit_sha256']==gap.AUDIT_HASH and g['raw_sha256']==r['raw_sha256'],'Unexpected frozen gap report')
    need(g['input_sha256']==sha(canonical([gap.INTEGRATION_HASH,gap.AUDIT_HASH,gap.VERSION,sources,provenance])),'Gap input identity mismatch')
    gs=g['results']['groups'];tri=g['results']['triage']
    exact(tri,'id',[x['id'] for x in gs])
    gap.validate_group({'groups':gs},{'sources':sources})
    high={x['id'] for x in tri if x['candidate_source_ids'] and x['level'] in ('high','exceptional') and x['decision']=='standalone' and x['match_status']=='no_match'}
    matched={x['id'] for x in tri if x['match_status']!='no_match'}
    gm={x['id'] for x in gs if len(x['source_ids'])>1}
    em={x['key'] for x in cat if len(x['source_ids'])>1}
    selected=high|matched|gm
    need((len(high),len(matched),len(gm),len(em),len(selected))==(33,22,8,33,56),'Verification census mismatch')
    by={x['id']:x for x in sources}
    for e in cat:
        for s in e['sources']:
            need(s['id'] not in by or by[s['id']]==s,'Conflicting frozen anchor')
            by[s['id']]=s
    original={x['id']:sorted(x['source_ids']) for x in gs}
    original.update({x['key']:sorted(x['source_ids']) for x in cat})
    # Deduplicate identical source pairs across original groups; no historical labels passed to the pair reviewer.
    pairs=sorted({(i,j) for ids in original.values() for i,j in combinations(ids,2)})
    memberships={p:sorted(k for k,ids in original.items() if set(p)<=set(ids)) for p in pairs}
    focus=[{'id':'P'+str(n+1).zfill(3),'a':by[i],'b':by[j]} for n,(i,j) in enumerate(pairs)]
    need(sum(len(v) for v in memberships.values())==119,'Pair census mismatch')
    return gs,cat,tri,by,original,focus,memberships,selected,high,ledger,provenance

def pair_row(r,u,d):
    need(r.get('relation') in ('same_event','distinct_related','distinct_unrelated','uncertain') and txt(r.get('reason')),'Invalid pair relation')
    for field,side in (('a_excerpt','a'),('b_excerpt','b')):
        need(txt(r.get(field)) and r[field] in u[side]['title'],'Excerpt not in source title')
    return {k:r[k] for k in ('id','relation','a_excerpt','b_excerpt','reason')}

def partition(ids,relations):
    """Only merge complete same-event cliques; preserve all sources and report inconsistent chains."""
    ids=sorted(ids); need(len(ids)==len(set(ids)),'Duplicate original sources')
    need(all((i,j) in relations for i,j in combinations(ids,2)),'Incomplete pair review')
    pending=set(ids); parts=[]; conflicts=[]
    while pending:
        component={min(pending)}
        while True:
            grown=component|{j for j in pending if any(relations[tuple(sorted((i,j)))]=='same_event' for i in component if i!=j)}
            if grown==component:break
            component=grown
        c=sorted(component);pending-=component
        if any(relations[(i,j)]!='same_event' for i,j in combinations(c,2)):
            conflicts.append(c);parts.extend([[i] for i in c])
        else:parts.append(c)
    need(sorted(i for p in parts for i in p)==ids,'Partition lost sources')
    uncertain=[list(p) for p in combinations(ids,2) if relations[p]=='uncertain']
    return {'parts':sorted(parts),'inconsistent_components':conflicts,'uncertain_pairs':uncertain}

def match_row(r,u,d):
    original=r.get('novelty')
    checked=gap.validate_match_row(dict(r,novelty='uncertain') if original=='conflicting_information' else r,u,d)
    need(original!='conflicting_information' or bool(checked['matches']),'Conflict needs matched evidence')
    checked['novelty']=original
    return checked

class Verify(gap.Gap):
    def __init__(self,input_path,audit_path,gap_path,fake=None):
        self.r=json.loads(Path(input_path).read_text());self.audit=json.loads(Path(audit_path).read_text());self.g=json.loads(Path(gap_path).read_text())
        (self.gs,self.cat,self.tri,self.by,self.original,self.pairs,self.memberships,self.selected,self.high,self.led,self.provenance)=prepare(self.r,self.audit,self.g)
        self.digest=sha(canonical([VERSION,gap.INTEGRATION_HASH,gap.AUDIT_HASH,GAP_HASH,self.pairs,sorted(self.selected)]))
        self.path=CACHE/'verify.json';self.fake=fake;self.out={};self.stop='interrupted'
        need(self.path.exists() or not any(CACHE.glob('*.json')),'Wrong or incomplete verification checkpoint')
        self.s=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':self.digest,'tasks':{},'diagnostics':[]}
        need(self.s['version']==VERSION and self.s['input_sha256']==self.digest,'Verification checkpoint mismatch')
        self.save()
    def write(self):
        engine.atomic_json(REPORT,{'version':VERSION,'complete':self.stop=='complete','stop_reason':self.stop,'input_sha256':self.digest,'integration_sha256':gap.INTEGRATION_HASH,'audit_sha256':gap.AUDIT_HASH,'gap_sha256':GAP_HASH,'raw_sha256':self.r['raw_sha256'],'request_ceiling':LIMIT,'api_attempts':dict(engine.ATTEMPTS),'tasks_saved':len(self.s['tasks']),'diagnostics':self.s['diagnostics'],'multi_source_group_count':41,'pair_memberships':119,'unique_pair_count':len(self.pairs),'selected_gap_group_ids':sorted(self.selected),'original_high_unmatched_ids':sorted(self.high),'results':self.out,'limitations':['Title-level second opinion; not factual verification or calibrated ground truth.','Pair excerpts verify ownership/text only; semantic judgments may still be wrong.','All original groups and identities are retained; tentative splits do not change publication. No cross-group merging.','Mixed single-source titles cannot be separated using headlines alone.','Candidate verification selected by prior results; no general recall estimate.','The report contains counts and source anchors, not proof of the precise stage at which a Scout proposal was lost.']})
    def run(self):
        engine.load_budget();orig=engine.request_model
        try:
            with patch.object(engine,'request_model',lambda m,p,k,s:self.log(orig,m,p,k,s)):
                self.out['pair_reviews']=[]
                ordered=sorted(self.pairs,key=lambda x:sha(canonical([self.digest,x['id']])))
                for n,b in enumerate(chunks(ordered,12)):
                    self.out['pair_reviews']+=self.batch('separate_'+str(n),PAIR,b,pair_row);self.write()
                exact(self.out['pair_reviews'],'id',[p['id'] for p in self.pairs])
                pv={x['id']:x for x in self.out['pair_reviews']}
                rel={(x['a']['id'],x['b']['id']):pv[x['id']]['relation'] for x in self.pairs}
                partitions={k:partition(ids,rel) for k,ids in self.original.items()}
                self.out['partitions']=partitions
                self.out['pair_scope']=[{'id':x['id'],'source_ids':[x['a']['id'],x['b']['id']],'original_groups':self.memberships[(x['a']['id'],x['b']['id'])]} for x in self.pairs];self.write()
                # Tentative catalog partitions preserve every original event and every source.
                catalog=[];catalog_origin={}
                for e in self.cat:
                    for n,part in enumerate(partitions[e['key']]['parts']):
                        k=e['key']+'.S'+str(n+1).zfill(2)
                        catalog.append({'key':k,'source_ids':part,'sources':[self.by[i] for i in part]});catalog_origin[k]=e['key']
                focus=[];focus_origin={}
                for k in sorted(self.selected):
                    for part in partitions[k]['parts']:
                        i='V'+str(len(focus)+1).zfill(3)
                        focus.append({'id':i,'sources':[self.by[x] for x in part]});focus_origin[i]=k
                self.out['catalog_parts']=[{'key':x['key'],'original_key':catalog_origin[x['key']],'source_ids':x['source_ids']} for x in catalog]
                self.out['candidate_parts']=[{'id':x['id'],'original_id':focus_origin[x['id']],'source_ids':[s['id'] for s in x['sources']]} for x in focus];self.write()
                focus=sorted(focus,key=lambda x:sha(canonical([self.digest,'blind',x['id']])))
                self.out['blind_reviews']=[]
                for n,b in enumerate(chunks(focus,12)):
                    self.out['blind_reviews']+=self.batch('blind_'+str(n),BLIND,b,gap.validate_blind_row);self.write()
                exact(self.out['blind_reviews'],'id',[x['id'] for x in focus])
                self.out['match_reviews']=[]
                for n,b in enumerate(chunks(focus,12)):
                    self.out['match_reviews']+=self.batch('match_'+str(n),MATCH,b,match_row,catalog);self.write()
                exact(self.out['match_reviews'],'id',[x['id'] for x in focus])
                bv={x['id']:x for x in self.out['blind_reviews']};mv={x['id']:x for x in self.out['match_reviews']}
                original_tri={x['id']:x for x in self.tri}
                unit_ids={i for e in self.cat for i in e['source_ids']}
                out=[]
                for x in self.out['candidate_parts']:
                    i=x['id'];old=x['original_id'];ids=x['source_ids'];b=bv[i];m=mv[i]
                    keys=sorted({catalog_origin[y['key']] for y in m['matches']})
                    candidate_ids=[j for j in ids if self.provenance[j]['old_ids'] or self.provenance[j]['scout']]
                    candidate=bool(candidate_ids)
                    priority=candidate and b['level'] in ('high','exceptional') and b['decision']=='standalone' and m['status']=='no_match'
                    flags=gap.flags({'kind':'mixed_or_uncertain' if any(g['id']==old and g['kind']!='single_event' for g in self.gs) else 'single_event'},dict(m,matches=[dict(y,key=catalog_origin[y['key']]) for y in m['matches']]),self.led)
                    if m['novelty']=='conflicting_information':flags.append('possible_information_conflict')
                    if len({y['key'] for y in m['matches']})>1:flags.append('multiple_catalog_parts_review')
                    if partitions[old]['inconsistent_components'] or partitions[old]['uncertain_pairs']:flags.append('identity_uncertainty')
                    out.append(dict(x,candidate_source_ids=candidate_ids,old_level=original_tri[old]['level'],old_decision=original_tri[old]['decision'],old_match_status=original_tri[old]['match_status'],level=b['level'],decision=b['decision'],match_status=m['status'],novelty=m['novelty'],matched_original_keys=keys,matched_parts=sorted({y['key'] for y in m['matches']}),priority_unmatched_candidate=priority,source_ids_in_original_units=[j for j in ids if j in unit_ids],flags=flags))
                self.out['triage']=out
            self.stop='complete'
        except Exception as e:self.stop=type(e).__name__;raise
        finally:self.write()

class Tests(unittest.TestCase):
    def test_pair_evidence(self):
        u={'id':'P1','a':{'title':'ABC meeting'},'b':{'title':'ABC met'}}
        r={'id':'P1','relation':'same_event','a_excerpt':'ABC','b_excerpt':'ABC','reason':'same meeting'}
        self.assertEqual(pair_row(r,u,{}),r)
        self.assertRaises(ValueError,pair_row,dict(r,a_excerpt='invented'),u,{})
        self.assertRaises(ValueError,pair_row,dict(r,relation='same_topic'),u,{})
    def test_clique(self):
        self.assertEqual(partition([1,2,3],{(1,2):'same_event',(1,3):'same_event',(2,3):'same_event'})['parts'],[[1,2,3]])
    def test_conflicting_chain(self):
        p=partition([1,2,3],{(1,2):'same_event',(1,3):'distinct_related',(2,3):'same_event'})
        self.assertEqual(p['parts'],[[1],[2],[3]]);self.assertEqual(p['inconsistent_components'],[[1,2,3]])
    def test_uncertain_and_distinct(self):
        p=partition([1,2,3],{(1,2):'same_event',(1,3):'uncertain',(2,3):'distinct_related'})
        self.assertEqual(p['parts'],[[1,2],[3]]);self.assertEqual(p['uncertain_pairs'],[[1,3]])
        self.assertRaises(ValueError,partition,[1,2],{})
    def test_single(self):
        self.assertEqual(partition([1],{})['parts'],[[1]])
    def test_conflict_requires_evidence(self):
        u={'id':'V1','sources':[{'id':1}]};d={'catalog':[{'key':'E1.S01','source_ids':[2]}]}
        r={'id':'V1','status':'same_event','matches':[{'key':'E1.S01','a_source':1,'b_source':2}],'reason':'x','novelty':'conflicting_information','novelty_reason':'different counts'}
        self.assertEqual(match_row(r,u,d),r)
        self.assertRaises(ValueError,match_row,dict(r,status='no_match',matches=[]),u,d)
        self.assertRaises(ValueError,match_row,dict(r,matches=[dict(r['matches'][0],b_source=3)]),u,d)
    def test_replay(self):
        g=Verify.__new__(Verify);g.s={'tasks':{},'diagnostics':[]};g.out={};g.save=lambda:None;g.write=lambda:None
        focus=[{'id':'P1'},{'id':'P2'}]
        g.fake=lambda name,d:{'reviews':[{'id':d['focus'][0]['id']}]} if len(d['focus'])==2 else {'reviews':[]}
        self.assertRaises(ValueError,g.batch,'fixture','prompt',focus,lambda r,u,d:r)
        self.assertEqual(len(g.s['tasks']),1)
        def resume(name,d):
            self.assertEqual([x['id'] for x in d['focus']],['P2']);return {'reviews':[{'id':'P2'}]}
        g.fake=resume
        self.assertEqual(g.batch('fixture','prompt',focus,lambda r,u,d:r),[{'id':'P1'},{'id':'P2'}])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--audit');p.add_argument('--gap');p.add_argument('--self-test',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE;base.LIMIT=LIMIT
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    elif a.prepare_only:
        data=prepare(*(json.loads(Path(x).read_text()) for x in (a.input,a.audit,a.gap)))
        print(json.dumps({'multi_groups':41,'pair_memberships':119,'unique_pairs':len(data[5]),'verification_groups':len(data[7]),'high_unmatched':len(data[8])}))
    else:Verify(a.input,a.audit,a.gap).run()
