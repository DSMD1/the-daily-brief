"""V57.6.2 focused A/B identity diagnostic. No plan or production edits."""
import argparse,json,unittest
from pathlib import Path
from collections import Counter
from itertools import combinations
from unittest.mock import patch
import edit_news_v2 as engine
import test_editorial_efficiency as base
import test_editorial_gap as gap
import test_editorial_gap_verification as verify
from test_editorial_efficiency import need,canonical,sha,rows,exact,txt,chunks

VERSION='57.6.2'
CACHE=Path('.v57_6_2_identity_cache')
REPORT=Path('editorial-identity-refinement-report.json')
LIMIT=24
VERIFY_HASH='dbc760e93ee1de58335996bbf5de6cd5e4cc8cff7489b741c5d60632754cc804'
CASE_GROUPS=('E023','E069','E022','E032','E059','E064','E014','G040','G033')
CONTROLS=('G021','G059','E002','E065','E070')
CROSS=((269,314),(142,205),(1,176),(18,176))
CONTEXT_GROUPS=('E023','E069','E014','E070')
RELATIONS=('same_event','distinct_related','distinct_unrelated','uncertain')
PERSPECTIVES=('same_focus','different_angle','independent_development','background_or_analysis','topic_only','uncertain')
INFO=('equivalent','complementary','conflicting','uncertain','not_comparable')
NUMERIC=('not_present','not_comparable','equivalent','different_scope','different_value','uncertain')
TREATMENT=base.RULE+'''分開判斷三個維度，不能互相推導。1 identity: same_event/distinct_related/distinct_unrelated/uncertain。核心事件是具體行動、結果或事件本身，不是主題。不同當事人、不同案件或不同決策可能獨立；同一事件受影響人物不同、報道角度不同或資訊衝突不等於不同事件。只有具體正面證據支持同一事件才確認；沒有證據證明相同也不等於證明不同，不確定用 uncertain。2 perspective: same_focus/different_angle/independent_development/background_or_analysis/topic_only/uncertain。採訪、分析、受影響人物、背景可能只是同一核心事件的不同報道角度，不等於獨立事件。3 information: equivalent/complementary/conflicting/uncertain/not_comparable。比較相同主張的對象、時間、單位、範圍。不同事件的相似數字不可當作同一主張；缺少細節不等於矛盾。兩個不同數字若可能是總數/子集或不同時間，保留不確定性；貨幣換算不自動視為新增資訊，未有匯率證據不要斷言精確等值。列出兩邊標題的重要數字及量詞逐字原文 (quantities_a/b)，scope 說明指甚麼；無數量用空陣列。numeric_relation: not_present/not_comparable/equivalent/different_scope/different_value/uncertain。a_excerpt/b_excerpt 必須各自逐字摘錄足以支撐身份判斷的標題內容，不能杜撰。三維各有具體理由，不能只寫「身份正面證據」等通用字句。每個 id 恰好一次。不估計事實真偽，不作成文決定。JSON {"reviews":[{"id":"R001","relation":"uncertain","a_excerpt":"原文","b_excerpt":"原文","reason":"具體身份理由","perspective":"different_angle","perspective_reason":"報道角度理由","information":"uncertain","information_reason":"資訊比較理由","quantities_a":[{"quote":"原文數量","scope":"數量所指"}],"quantities_b":[],"numeric_relation":"uncertain"}]}。'''
CONTEXT=base.RULE+'''只看這個來源組的全部原始標題，獨立辨識核心事件、報道角度與後續發展。不知道舊合併或配對結果。可以提出一個或多個暫定核心事件；不同角度、訪問、分析及更新可屬同一核心事件，只在證據充分時歸入，獨立行動保留獨立身份。身份不足的來源放入 unresolved，不因不確定而假定新事件或任意合併，列 possible_core_ids（可空）。每個來源恰好出現一次，或在某一 cluster 的 members，或 unresolved。core_id 是該 cluster 自己的一個來源 ID，對應 member role 必須為 core，其他 role 為 same_focus/different_angle/update/background_or_analysis；core 只是暫定身份錨點而非主文章。各 member 及 unresolved 引用自己標題的逐字片段和具體理由。不同資訊數字或聲稱可另記於 information_notes（有來源ID和具體理由），不擅自調和，不以資訊差異決定事件身份。每個 id 恰好一次。JSON {"reviews":[{"id":"C001","clusters":[{"core_id":1,"reason":"核心事件身份理由","members":[{"source_id":1,"role":"core","excerpt":"原文","reason":"身份依據"}]}],"unresolved":[{"source_id":2,"possible_core_ids":[1],"excerpt":"原文","reason":"未能確定原因"}],"information_notes":[{"source_ids":[1,2],"reason":"待核實資訊差異"}]}]}。'''

# Recovery only: preserve the original prompt/cache keys for all completed batches.
FORMAT_RECOVERY_IDS={'R003','R022'}
FORMAT_RECOVERY_SUFFIX='''\n輸出格式修復：必須只回傳一個 JSON object，唯一根層鍵為 "reviews"，其值為陣列，每個輸入 id 對應一個完整物件。不得回傳根層陣列、個別物件、額外包裝、Markdown 或說明文字。完整保留原有三維判斷與欄位要求；不改變語義標準。'''

def recovery_prompt(arm,prompt,batch):
    if arm=='treatment' and {u['id'] for u in batch}==FORMAT_RECOVERY_IDS and len(batch)==2:
        return prompt+FORMAT_RECOVERY_SUFFIX
    return prompt

def prepare(r,a,g,v):
    gs,cat,tri,by,original,pairs,memberships,selected,high,ledger,provenance=verify.prepare(r,a,g)
    need(sha(canonical(v))==VERIFY_HASH and v['complete'] is True and v['integration_sha256']==gap.INTEGRATION_HASH and v['audit_sha256']==gap.AUDIT_HASH and v['gap_sha256']==verify.GAP_HASH and v['raw_sha256']==r['raw_sha256'],'Unexpected verification input')
    prev=v['results'];old={x['id']:x for x in prev['pair_reviews']}
    exact(prev['pair_reviews'],'id',[x['id'] for x in pairs])
    old_pair={tuple(sorted(x['source_ids'])):old[x['id']] for x in prev['pair_scope']}
    need(len(old_pair)==116,'Previous pair census')
    selected_pairs={tuple(p['source_ids']) for p in prev['pair_scope'] if set(p['original_groups']) & set(CASE_GROUPS+CONTROLS)}
    need(len(selected_pairs)==48,'Historical panel mismatch')
    all_pairs=sorted(selected_pairs|set(CROSS))
    need(len(all_pairs)==52,'Panel census mismatch')
    panel=[];scope={}
    for n,(i,j) in enumerate(all_pairs):
        key='R'+str(n+1).zfill(3);panel.append({'id':key,'a':by[i],'b':by[j]})
        scope[key]={'source_ids':[i,j],'groups':memberships.get((i,j),[]),'cross_match':(i,j) in CROSS,'historical_relation':old_pair[(i,j)]['relation'] if (i,j) in old_pair else None}
    # Cross pairs independently specified from concrete V57.6.1 mismatches; source 314 etc exist in catalog.
    contexts=[];context_scope={}
    for n,k in enumerate(CONTEXT_GROUPS):
        i='C'+str(n+1).zfill(3);contexts.append({'id':i,'sources':[by[j] for j in original[k]]});context_scope[i]=k
    return panel,scope,contexts,context_scope

def treatment_row(r,u,d):
    checked=verify.pair_row(r,u,d)
    need(r.get('perspective') in PERSPECTIVES and r.get('information') in INFO and r.get('numeric_relation') in NUMERIC,'Invalid independent axis')
    need(txt(r.get('perspective_reason')) and txt(r.get('information_reason')),'Missing independent reasons')
    for side in ('a','b'):
        qq=rows(r,'quantities_'+side)
        need(all(txt(q.get('quote')) and q['quote'] in u[side]['title'] and txt(q.get('scope')) for q in qq),'Wrong quantity anchor')
        need(len({q['quote'] for q in qq})==len(qq),'Duplicate quantity')
    na=r['quantities_a'];nb=r['quantities_b'];nr=r['numeric_relation']
    need(nr!='not_present' or not (na or nb),'Quantity present but marked absent')
    need(nr not in ('equivalent','different_scope','different_value') or bool(na and nb),'Comparison needs both source quantities')
    # A conflict does NOT force distinct identity. Semantic correctness remains for review.
    return {**checked,**{k:r[k] for k in ('perspective','perspective_reason','information','information_reason','quantities_a','quantities_b','numeric_relation')}}

def context_row(r,u,d):
    anchors={x['id']:x['title'] for x in u['sources']};seen=set();clusters=rows(r,'clusters');unresolved=rows(r,'unresolved')
    core_ids=[c.get('core_id') for c in clusters]
    need(all(type(i) is int and i in anchors for i in core_ids) and len(set(core_ids))==len(core_ids),'Invalid core IDs')
    def member(m):
        i=m.get('source_id')
        need(type(i) is int and i in anchors and i not in seen,'Missing/duplicate/wrong source ownership')
        need(txt(m.get('excerpt')) and m['excerpt'] in anchors[i] and txt(m.get('reason')),'Invalid contextual evidence')
        seen.add(i)
    for c in clusters:
        need(txt(c.get('reason')),'Missing cluster identity reason')
        mm=rows(c,'members')
        for m in mm:
            member(m);need(m.get('role') in ('core','same_focus','different_angle','update','background_or_analysis'),'Invalid member role')
            need((m['role']=='core')==(m['source_id']==c['core_id']),'Core role mismatch')
        need(any(m['source_id']==c['core_id'] for m in mm),'Core not member')
    for m in unresolved:
        member(m);ids=m.get('possible_core_ids')
        need(isinstance(ids,list) and all(type(i) is int and i in core_ids for i in ids) and len(set(ids))==len(ids),'Unknown or duplicate possible core')
    need(seen==set(anchors),'Context review lost sources')
    for n in rows(r,'information_notes'):
        ids=n.get('source_ids')
        need(isinstance(ids,list) and len(ids)>=2 and all(type(i) is int and i in anchors for i in ids) and len(set(ids))==len(ids) and txt(n.get('reason')),'Invalid information note')
    return {k:r[k] for k in ('id','clusters','unresolved','information_notes')}

class Refine(gap.Gap):
    def __init__(self,paths,fake=None):
        self.r,self.a,self.g,self.v=[json.loads(Path(p).read_text()) for p in paths]
        self.panel,self.scope,self.contexts,self.context_scope=prepare(self.r,self.a,self.g,self.v)
        self.digest=sha(canonical([VERSION,VERIFY_HASH,self.panel,self.contexts]))
        self.path=CACHE/'refine.json';self.fake=fake;self.out={};self.stop='interrupted'
        need(self.path.exists() or not any(CACHE.glob('*.json')),'Wrong or incomplete refinement cache')
        self.s=json.loads(self.path.read_text()) if self.path.exists() else {'version':VERSION,'input_sha256':self.digest,'tasks':{},'diagnostics':[]}
        need(self.s['version']==VERSION and self.s['input_sha256']==self.digest,'Checkpoint mismatch')
        self.save()
    def write(self):
        engine.atomic_json(REPORT,{'version':VERSION,'complete':self.stop=='complete','stop_reason':self.stop,'input_sha256':self.digest,'verification_sha256':VERIFY_HASH,'integration_sha256':gap.INTEGRATION_HASH,'audit_sha256':gap.AUDIT_HASH,'gap_sha256':verify.GAP_HASH,'raw_sha256':self.r['raw_sha256'],'request_ceiling':LIMIT,'api_attempts':dict(engine.ATTEMPTS),'tasks_saved':len(self.s['tasks']),'diagnostics':self.s['diagnostics'],'format_recovery':{'ids':sorted(FORMAT_RECOVERY_IDS),'scope':'Only previously incomplete treatment batch; root JSON format clarification, same semantic rubric; prior cache keys unchanged.'},'panel_scope':self.scope,'context_scope':self.context_scope,'results':self.out,'limitations':['Selected failure cases and positive controls, not population accuracy.','Paired same raw inputs; prompts and output schema differ. Alternating arm order reduces systematic order bias; model fallback and stochastic variation may confound comparison.','Context review separately uses full group titles without earlier decisions; not the same comparison as pair A/B.','Title-level only: no factual verification, no automatic merging, splitting, deletion or publication.','Exact quotes are structural evidence, not proof of semantic correctness. Unresolved sources are not new confirmed events.']})
    def run(self):
        engine.load_budget();orig=engine.request_model
        try:
            with patch.object(engine,'request_model',lambda m,p,k,s:self.log(orig,m,p,k,s)):
                ordered=sorted(self.panel,key=lambda x:sha(canonical([self.digest,'pair-order',x['id']])))
                self.out['baseline_reviews']=[];self.out['treatment_reviews']=[]
                for n,b in enumerate(chunks(ordered,10)):
                    arms=[('baseline',verify.PAIR,verify.pair_row),('treatment',TREATMENT,treatment_row)]
                    if n%2:arms.reverse()
                    for arm,prompt,validator in arms:
                        rr=self.batch(arm+'_'+str(n),recovery_prompt(arm,prompt,b),b,validator)
                        self.out[arm+'_reviews']+=rr;self.write()
                for arm in ('baseline','treatment'):exact(self.out[arm+'_reviews'],'id',[p['id'] for p in self.panel])
                bv={x['id']:x for x in self.out['baseline_reviews']};tv={x['id']:x for x in self.out['treatment_reviews']}
                self.out['paired_comparison']=[{'id':i,'historical_relation':self.scope[i]['historical_relation'],'baseline_relation':bv[i]['relation'],'treatment_relation':tv[i]['relation'],'perspective':tv[i]['perspective'],'information':tv[i]['information'],'numeric_relation':tv[i]['numeric_relation']} for i in sorted(bv)]
                self.write()
                self.out['context_reviews']=self.batch('context',CONTEXT,self.contexts,context_row);self.write()
                exact(self.out['context_reviews'],'id',[x['id'] for x in self.contexts])
            self.stop='complete'
        except Exception as e:self.stop=type(e).__name__;raise
        finally:self.write()

class Tests(unittest.TestCase):
    def fixture(self):
        u={'id':'R1','a':{'title':'20 people affected in incident X'},'b':{'title':'25 people affected in incident X'}}
        r={'id':'R1','relation':'same_event','a_excerpt':'incident X','b_excerpt':'incident X','reason':'same reported incident','perspective':'same_focus','perspective_reason':'same focus','information':'conflicting','information_reason':'different reported counts','quantities_a':[{'quote':'20 people','scope':'affected'}],'quantities_b':[{'quote':'25 people','scope':'affected'}],'numeric_relation':'different_value'}
        return u,r
    def test_independent_identity_information(self):
        u,r=self.fixture();self.assertEqual(treatment_row(r,u,{}),r)
        self.assertEqual(treatment_row(dict(r,relation='uncertain'),u,{})['information'],'conflicting')
    def test_exact_quotes_and_quantity_ownership(self):
        u,r=self.fixture()
        for bad in (dict(r,a_excerpt='fake'),dict(r,quantities_a=[{'quote':'25 people','scope':'affected'}]),dict(r,quantities_b=[]),dict(r,numeric_relation='not_present')):
            self.assertRaises(ValueError,treatment_row,bad,u,{})
    def test_distinct_axes(self):
        u,r=self.fixture()
        self.assertRaises(ValueError,treatment_row,dict(r,perspective='same_event'),u,{})
        self.assertRaises(ValueError,treatment_row,dict(r,information_reason=''),u,{})
    def context_fixture(self):
        u={'id':'C1','sources':[{'id':1,'title':'Incident X reported'},{'id':2,'title':'Interview about incident X'},{'id':3,'title':'Another report'}]}
        r={'id':'C1','clusters':[{'core_id':1,'reason':'incident X','members':[{'source_id':1,'role':'core','excerpt':'Incident X','reason':'core'},{'source_id':2,'role':'different_angle','excerpt':'Interview','reason':'same incident angle'}]}],'unresolved':[{'source_id':3,'possible_core_ids':[1],'excerpt':'Another report','reason':'insufficient evidence'}],'information_notes':[]}
        return u,r
    def test_context_uncertainty_preserved(self):
        u,r=self.context_fixture();self.assertEqual(context_row(r,u,{}),r)
        self.assertEqual(len(context_row(r,u,{})['clusters']),1)
    def test_context_coverage_and_reference(self):
        u,r=self.context_fixture()
        self.assertRaises(ValueError,context_row,dict(r,unresolved=[]),u,{})
        self.assertRaises(ValueError,context_row,dict(r,unresolved=[dict(r['unresolved'][0],possible_core_ids=[9])]),u,{})
        self.assertRaises(ValueError,context_row,dict(r,unresolved=[dict(r['unresolved'][0],source_id=2,excerpt='Interview')]),u,{})
    def test_all_uncertain_allowed(self):
        u={'id':'C1','sources':[{'id':1,'title':'Ambiguous headline'}]}
        r={'id':'C1','clusters':[],'unresolved':[{'source_id':1,'possible_core_ids':[],'excerpt':'Ambiguous','reason':'uncertain'}],'information_notes':[]}
        self.assertEqual(context_row(r,u,{}),r)
    def test_format_recovery_scope(self):
        pending=[{'id':'R003'},{'id':'R022'}]
        self.assertEqual(recovery_prompt('baseline',verify.PAIR,pending),verify.PAIR)
        self.assertEqual(recovery_prompt('treatment',TREATMENT,[{'id':'R003'}]),TREATMENT)
        self.assertEqual(recovery_prompt('treatment',TREATMENT,[{'id':'R003'},{'id':'R021'}]),TREATMENT)
        self.assertEqual(recovery_prompt('treatment',TREATMENT,pending),TREATMENT+FORMAT_RECOVERY_SUFFIX)
    def test_recovery_reuses_valid_rows(self):
        g=Refine.__new__(Refine);g.s={'tasks':{},'diagnostics':[]};g.out={};g.save=lambda:None;g.write=lambda:None
        focus=[{'id':'R1'},{'id':'R2'}]
        g.fake=lambda name,d:{'reviews':[{'id':'R1'}]} if len(d['focus'])==2 else {'reviews':[]}
        self.assertRaises(ValueError,g.batch,'fixture','prompt',focus,lambda r,u,d:r)
        self.assertEqual(len(g.s['tasks']),1)
        def resume(name,d):
            self.assertEqual([x['id'] for x in d['focus']],['R2']);return {'reviews':[{'id':'R2'}]}
        g.fake=resume;self.assertEqual(g.batch('fixture','prompt',focus,lambda r,u,d:r),[{'id':'R1'},{'id':'R2'}])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--audit');p.add_argument('--gap');p.add_argument('--verification');p.add_argument('--self-test',action='store_true');p.add_argument('--prepare-only',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    engine.CACHE=base.CACHE=CACHE;base.LIMIT=LIMIT
    paths=(a.input,a.audit,a.gap,a.verification)
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    elif a.prepare_only:
        panel,scope,contexts,context_scope=prepare(*(json.loads(Path(x).read_text()) for x in paths))
        print(json.dumps({'pairs':len(panel),'historical_pairs':sum(v['historical_relation'] is not None for v in scope.values()),'cross_pairs':sum(v['cross_match'] for v in scope.values()),'context_groups':len(contexts)}))
    else:Refine(paths).run()
