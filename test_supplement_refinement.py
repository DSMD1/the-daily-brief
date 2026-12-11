"""V57.4.3.4 targeted composition review. Headline-only, not publication authorization."""
import argparse, copy, hashlib, json, os, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_placement as prior
engine=prior.engine; base=prior.base
VERSION='57.4.3.4'; STATE='source-private-supplement-refinement.json'; REPORT=Path('supplement-refinement-report.json'); LIMIT=20
RULES=prior.RULES+'''只使用原始來源標題作為暫時證據。先前 AI 理由不是證據。不要因同一分類、產業、科技、人物、storyline 或共同來源而認定互補。不改事件身份。若來源不足以確定關係，不要猜測，標記 uncertain。'''
PAIR=RULES+'''逐一獨立審查整篇文章的每個 supplement。以主事件原有標題為閱讀承諾。Removal Test: 移除後失去哪項對理解主事件真正有用的資訊？Headline Test: 加入後原標題是否仍準確代表文章？須有具體直接細節、更新、回應、結果或解釋主事件的資訊；泛泛的領域例子或共通主題不算。不要只因發布時間或報道形式不同而拆分。整體文章也不能變成同題材新聞合集。keep 只在兩邊原始標題支持具體關係且不犧牲獨立價值時使用；detach 若明顯不互補；uncertain 若證據不足，暫時拆開，交正文再審。每個補充恰好一次。keep 必須提供兩邊各一段原始標題中的逐字引文(至少4字，不可翻譯)與來源 ID。reason 及 removal_test、headline_test 必須具體；keep 不可僅引用共同關鍵詞。JSON {"reviews":[{"primary":"E001","key":"E002","decision":"keep","reason":"直接關係","removal_test":"失去的具體資訊","headline_test":"為何仍聚焦","primary_source":1,"primary_quote":"原文","supplement_source":2,"supplement_quote":"原文"}]}。detach/uncertain 不強制引文。'''
GROUP=RULES+'''以下主事件原先只有 supplement 資格，現在有自己的補充資訊。判斷整組是否足以成為一篇有獨立閱讀價值且聚焦的文章。standalone: 整組足以成文；uncertain: 保留整組待正文；dissolve: 整組不具備充分獨立價值或失焦，拆開並交下一步逐件評估。不可因有 supplement 就自動成文。每個 primary 恰好一次。JSON {"decisions":[{"key":"E001","decision":"standalone","reason":"整組具體閱讀價值"}]}'''
ORPHAN=RULES+'''這些事件因補充關係被解除或整組拆分，需重新評估獨立閱讀價值。standalone 若有具體獨立閱讀收益；uncertain 若有資訊價值但目前無法確定獨立成文或缺正文，保留待研究；hold 僅當確實沒有足夠獨立閱讀價值且沒有經核准的主事件，記錄具體理由，不能宣稱已被其他新聞涵蓋。不因首頁名額或同題材而 hold。每個 key 恰好一次。JSON {"decisions":[{"key":"E001","decision":"uncertain","reason":"具體理由"}]}'''

def require(ok,msg):prior.require(ok,msg)
def load(path):
    raw=Path(path).read_bytes();d=json.loads(raw)
    require(d.get('version')=='57.4.3.3' and d.get('complete') is True,'Need completed V57.4.3.3 report')
    events=d['event_key_map']; eligible=set(d['final_eligible_keys']); plan=d['reviewed_composition'];prior.compose(plan,eligible,events)
    prior.exact([a['primary_key'] for a in d['selected_articles']],[a['primary'] for a in plan['articles']])
    ledger={a['key']:a for a in d['publication_ledger']};prior.exact(list(ledger),events)
    units={u['unit_id']:u for u in d['units']};lookup={}
    for k,e in events.items():
        sources={s['id']:s for u in e['unit_ids'] for s in units[u]['original_sources']}
        require(set(sources)==set(e['source_ids']),'Source mismatch '+k)
        lookup[k]={'key':k,'title':e['event_title'],'sources':list(sources.values())}
    return raw,d,lookup,ledger

def quote_ok(row,prefix,k,lookup):
    sid=row.get(prefix+'_source');q=row.get(prefix+'_quote')
    return type(sid) is int and isinstance(q,str) and len(q.strip())>=4 and any(s['id']==sid and q in s['title'] for s in lookup[k]['sources'])
def validate_pairs(v,groups,lookup):
    expected={s['key']:a['primary'] for a in groups for s in a['supplements']};r=prior.rows(v,'reviews');prior.exact([a.get('key') for a in r],expected)
    for a in r:
        k=a['key'];p=expected[k];require(a.get('primary')==p,'Wrong parent '+k)
        require(a.get('decision') in ('keep','detach','uncertain') and all(prior.text(a.get(f)) for f in ('reason','removal_test','headline_test')),'Invalid pair '+k)
        if a['decision']=='keep':require(quote_ok(a,'primary',p,lookup) and quote_ok(a,'supplement',k,lookup),'Invalid title anchors '+k)
    return r

def decisions(v,keys,allowed):
    r=prior.rows(v,'decisions');prior.exact([a.get('key') for a in r],keys)
    for a in r:require(a.get('decision') in allowed and prior.text(a.get('reason')),'Invalid resolution')
    return r

def split_pairs(plan,reviews):
    d={a['key']:a for a in reviews};out=[];detached=set()
    for a in plan['articles']:
        kept=[]
        for s in a['supplements']:
            if d[s['key']]['decision']=='keep':kept.append(copy.deepcopy(s))
            else:detached.add(s['key'])
        out.append({'primary':a['primary'],'supplements':kept})
    out.extend({'primary':k,'supplements':[]} for k in sorted(detached));return {'articles':out},detached

def group_targets(plan,ledger):
    return [a for a in plan['articles'] if a['supplements'] and ledger[a['primary']]['worth']['decision']=='supplement']
def dissolve(plan,group_decisions):
    out=[];released=set()
    for a in plan['articles']:
        if group_decisions.get(a['primary'],{}).get('decision')=='dissolve':
            released.update([a['primary']]+[s['key'] for s in a['supplements']])
            out.extend({'primary':k,'supplements':[]} for k in [a['primary']]+[s['key'] for s in a['supplements']])
        else:out.append(a)
    return {'articles':out},released

def orphan_targets(plan,ledger,detached,released):
    return sorted(a['primary'] for a in plan['articles'] if not a['supplements'] and (a['primary'] in detached|released or ledger[a['primary']]['worth']['decision']=='supplement' and not ledger[a['primary']].get('orphan_resolution')))

def finalize(d,plan,group_res,orphan_res,pair_res):
    events=d['event_key_map'];eligible=set(d['final_eligible_keys']);dropped={k for k,v in orphan_res.items() if v['decision']=='hold'}
    final={'articles':[a for a in plan['articles'] if a['primary'] not in dropped]};prior.compose(final,eligible-dropped,events)
    old={a['primary_key']:a for a in d['selected_articles']};oldplan={a['primary']:a for a in d['reviewed_composition']['articles']};newplan={a['primary']:a for a in final['articles']}
    selected=[];changed=[];new=[]
    for k in list(old)+sorted(set(newplan)-set(old)):
        if k not in newplan:continue
        a=newplan[k];r=copy.deepcopy(old[k]) if k in old else {'article_id':'R-'+k,'rank':None,'priority_band':'category_standard','order_basis':'stable_key_not_editorial_rank','tier':'category_only','primary_key':k,'primary':events[k],'selection_reason':orphan_res.get(k,{}).get('reason','Detached candidate'),'requires_evidence_review':True}
        if k not in old:new.append(k)
        if k not in old or a!=oldplan[k] or k in group_res or k in orphan_res:
            changed.append(k);r['requires_evidence_review']=True;r['placement_requires_review']=True
        r['supplements']=[dict(events[s['key']],event_key=s['key'],editorial_reason=s['reason'],planned_information=s['information'],source_references=[s['primary_source'],s['supplement_source']],refinement_review=pair_res[s['key']]) for s in a['supplements']]
        if k in group_res or k in orphan_res:r['refinement_resolution']=orphan_res.get(k,group_res.get(k));r['selection_reason']=r['refinement_resolution']['reason']
        r['display_order']=len(selected)+1;selected.append(r)
    # Do not silently replace or re-rank homepage articles in a targeted test.
    ledger=copy.deepcopy(d['publication_ledger']);owner={k:a['primary'] for a in final['articles'] for k in [a['primary']]+[s['key'] for s in a['supplements']]}
    for row in ledger:
        k=row['key'];row['refinement_owner']=owner.get(k);row['refinement_resolution']=orphan_res.get(k,group_res.get(k,pair_res.get(k)))
        if k in dropped:row['status']='held_after_refinement'
    out=copy.deepcopy(d);out.update(version=VERSION,baseline_version=d['version'],reviewed_composition=final,selected_articles=selected,publication_ledger=ledger,final_eligible_keys=sorted(eligible-dropped),ranking=copy.deepcopy(d['ranking']))
    for tier in ('essential','recommended','worth_knowing','category_priority'):out['ranking'][tier]=[k for k in out['ranking'][tier] if k in newplan]
    out['ranking']['notes']+=' | Previous placement retained for targeted test; changed/new articles require later placement review.'
    out['refinement_comparison']={'baseline_articles':len(old),'new_articles':len(selected),'detached_new_articles':new,'changed_primary_keys':changed,'held_keys':sorted(dropped),'retained_event_keys':sorted(eligible-dropped),'removed_homepage_keys':[k for k in old if k not in newplan and old[k]['tier']!='category_only']}
    out['comparison']=None;return out

def run(path,ask_override=None):
    raw,d,lookup,ledger=load(path);engine.load_budget();sp=engine.CACHE/STATE;ident={'version':VERSION,'input_sha256':hashlib.sha256(raw).hexdigest()}
    state=json.loads(sp.read_text()) if sp.exists() else {**ident,'pairs':{},'groups':{},'orphans':{},'diagnostics':[]}
    require(all(state.get(k)==v for k,v in ident.items()),'Checkpoint mismatch')
    def save():engine.atomic_json(sp,state)
    original=engine.request_model
    def logged(model,body,key,stage):
        if sum(engine.ATTEMPTS.values())>=LIMIT:raise engine.CycleTimeLimit('Refinement budget')
        before=engine.ATTEMPTS[model];r={'model':model,'stage':stage,'payload_bytes':len(body),'payload_sha256':hashlib.sha256(body).hexdigest()}
        try:v=original(model,body,key,stage);r['outcome']='response';return v
        except HTTPError as e:r.update(outcome='http',status=e.code);raise
        except Exception as e:r['outcome']=type(e).__name__;raise
        finally:
            if engine.ATTEMPTS[model]>before:state['diagnostics'].append(r);save()
    def ask(stage,prompt,payload,validator):
        if ask_override:return validator(ask_override(stage,payload))
        def checked(v,p):
            try:return validator(v)
            except (ValueError,TypeError,KeyError,AttributeError) as e:state['diagnostics'].append({'stage':stage,'outcome':'validator_rejected','reason':str(e)});save();raise ValueError(str(e))
        return engine.ask_once(prompt,payload,12000,validator=checked,task_stage=stage)
    def payload(a):return {'primary':lookup[a['primary']],'supplements':[{'event':lookup[s['key']],'previous_proposal':s} for s in a['supplements']]}
    plan=d['reviewed_composition'];groups=[a for a in plan['articles'] if a['supplements']];result=None;stop='interrupted';save()
    try:
        with patch.object(engine,'request_model',logged):
            for i in range(0,len(groups),3):
                batch=groups[i:i+3];keys=[s['key'] for a in batch for s in a['supplements']]
                if all(k in state['pairs'] for k in keys):continue
                v=ask('refine_pairs_'+str(i),PAIR,{'groups':[payload(a) for a in batch]},lambda v:validate_pairs(v,batch,lookup));state['pairs'].update({a['key']:a for a in v});save()
            prior.exact(list(state['pairs']),[s['key'] for a in groups for s in a['supplements']]);validate_pairs({'reviews':list(state['pairs'].values())},groups,lookup)
            plan,detached=split_pairs(plan,list(state['pairs'].values()));targets=group_targets(plan,ledger);keys=[a['primary'] for a in targets]
            if keys and not all(k in state['groups'] for k in keys):
                v=ask('refine_group_value',GROUP,{'groups':[payload(a) for a in targets]},lambda v:decisions(v,keys,('standalone','uncertain','dissolve')));state['groups'].update({a['key']:a for a in v});save()
            decisions({'decisions':list(state['groups'].values())},keys,('standalone','uncertain','dissolve'))
            plan,released=dissolve(plan,state['groups']);keys=orphan_targets(plan,ledger,detached,released)
            for i in range(0,len(keys),12):
                batch=keys[i:i+12];pending=[k for k in batch if k not in state['orphans']]
                if not pending:continue
                v=ask('refine_orphan_'+str(i),ORPHAN,{'events':[dict(lookup[k],previous_worth=ledger[k]['worth'],pair_review=state['pairs'].get(k)) for k in pending]},lambda v:decisions(v,pending,('standalone','hold','uncertain')));state['orphans'].update({a['key']:a for a in v});save()
            decisions({'decisions':list(state['orphans'].values())},keys,('standalone','hold','uncertain'))
            result=finalize(d,plan,state['groups'],state['orphans'],state['pairs']);stop='complete'
    except engine.CycleTimeLimit:stop='resource_budget';raise
    except engine.ModelsUnavailable:stop='models_unavailable';raise
    except engine.ResponseFormatError:stop='format_failure';raise
    finally:
        report=result if result is not None else copy.deepcopy(d)
        report.update(version=VERSION,complete=stop=='complete',stop_reason=stop,baseline_report_sha256=ident['input_sha256'],refinement_pair_reviews=state['pairs'],refinement_group_resolutions=state['groups'],refinement_orphan_resolutions=state['orphans'],api_attempts=dict(engine.ATTEMPTS),request_diagnostics=state['diagnostics'],refinement_limits=['Headline-only; all changed articles require evidence review.','Previous placement preserved; new detached articles category_only pending placement review.','Incomplete reports retain baseline plan, not a refined plan.','No new attachments or identity changes in this targeted test.'])
        engine.atomic_json(REPORT,report)

class Tests(unittest.TestCase):
    def setUp(self):
        self.lookup={'E001':{'sources':[{'id':1,'title':'Primary event title'}]},'E002':{'sources':[{'id':2,'title':'Supplement event title'}]}}
        self.plan={'articles':[{'primary':'E001','supplements':[{'key':'E002'}]}]};self.r={'primary':'E001','key':'E002','decision':'keep','reason':'fixture','removal_test':'fixture','headline_test':'fixture','primary_source':1,'primary_quote':'Primary event','supplement_source':2,'supplement_quote':'Supplement event'}
        self.ledger={k:{'worth':{'decision':'supplement'}} for k in self.lookup}
    def test_keep(self):self.assertEqual(validate_pairs({'reviews':[self.r]},self.plan['articles'],self.lookup),[self.r])
    def test_wrong_anchor(self):self.assertRaises(ValueError,validate_pairs,{'reviews':[dict(self.r,primary_quote='invented')]},self.plan['articles'],self.lookup)
    def test_wrong_parent(self):self.assertRaises(ValueError,validate_pairs,{'reviews':[dict(self.r,primary='E002')]},self.plan['articles'],self.lookup)
    def test_missing(self):self.assertRaises(ValueError,validate_pairs,{'reviews':[]},self.plan['articles'],self.lookup)
    def test_uncertain_detach(self):p,d=split_pairs(self.plan,[dict(self.r,decision='uncertain')]);self.assertEqual(d,{'E002'});self.assertEqual(len(p['articles']),2)
    def test_group_target(self):self.assertEqual(group_targets(self.plan,self.ledger),self.plan['articles'])
    def test_dissolve(self):p,r=dissolve(self.plan,{'E001':{'decision':'dissolve'}});self.assertEqual(r,set(self.lookup));self.assertEqual(orphan_targets(p,self.ledger,set(),r),sorted(self.lookup))
    def test_invalid_decision(self):self.assertRaises(ValueError,decisions,{'decisions':[{'key':'E001','decision':'keep','reason':'x'}]},['E001'],('standalone','hold','uncertain'))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input',default='.refinement-input/editorial-placement-report.json');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:base.checkpoint('seal',a.seal)
    elif a.restore:base.checkpoint('restore',a.restore)
    else:run(a.input)
