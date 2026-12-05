"""V56.4 offline diagnostic: sufficiency triage and evidence manifest, no publication."""
import argparse, json, re, unittest, zipfile
from pathlib import Path
from collections import Counter
from urllib.parse import urlsplit
STOP=set('the a an of in on to for and or is are was were with from by as at after over says said news latest update updates live new has have had will would could this that their its more about what how hong kong china us government report reports'.split())
GENERIC=set('香港 政府 表示 今日 昨日 記者 報道 新聞 最新 消息 公布 事件 相關 方面 有關 進行 中國 美國 以及 目前 指出 認為 回應 當局'.split())
def read(p):
    if str(p).endswith('.zip'):
        with zipfile.ZipFile(p) as z:
            names=[n for n in z.namelist() if n.endswith('.json')]
            if len(names)!=1: raise ValueError('Expected one JSON report')
            return json.loads(z.read(names[0]))
    return json.loads(Path(p).read_text())
def canon(u):
    p=urlsplit(u); return ((p.hostname or '').removeprefix('www.'),p.path.rstrip('/'),p.query if p.hostname in ('news.google.com','www.bing.com') else '')
def terms(s):
    s=s.casefold(); en=set(re.findall(r'[a-z][a-z0-9-]{2,}',s))-STOP
    han=set(w[i:i+3] for w in re.findall(r'[\u3400-\u9fff]+',s) for i in range(len(w)-2))
    return en|{w for w in han if not any(g in w for g in GENERIC)}
def screen(c,anchors):
    t=terms(c['title']); s=terms(c.get('summary',''))
    best=max(((len(terms(a['title'])&t),len(terms(a['title'])&s),len(terms(a.get('summary',''))&t)) for a in anchors),default=(0,0,0))
    # Ranking only: no hard rejection, no numerical agreement rule.
    score=3*best[0]+min(best[1],4)+min(best[2],4)
    return {'score':score,'tier':'priority' if best[0]>=2 or best[0]>=1 and score>=4 else 'reserve','overlap':list(best)}
def assess(e,r):
    has=any(a['status']=='article' and a.get('chars',0)>0 for a in e['baseline'])
    gaps=sorted(set(r['gaps'])-{'none'})
    # Metadata cannot establish semantic sufficiency. Never equate no gaps with adequate.
    state='recovery' if not has or 'current_details' in gaps else 'targeted_enhancement' if gaps or r['background_needed'] else 'sufficiency_unconfirmed'
    return {'baseline_has_article':has,'route':state,'gaps':gaps,'background_needed':r['background_needed'],'assessment_basis':'prior AI gap report plus article availability; not a fresh semantic sufficiency assessment'}
def select(e,r):
    cs={c['id']:c for c in e['candidates']}; out=[]; seen={canon(a['url']) for a in e['baseline']}
    for d in r['decisions']:
        c=cs[d['id']]; rel=d['relation']; novelty=d['novelty']; u=canon(c.get('resolved_url') or c['url'])
        if u in seen or c['status']!='article' or rel not in {'event','background','analysis'}: continue
        if novelty in {'new','conflict'} and d.get('eligible_for_manual_review') and d.get('quote_verified') and (novelty!='conflict' or d.get('baseline_quote_verified')):
            role='provisional_addition'
        elif novelty=='duplicate' and rel=='event' and d.get('quote_verified'):
            role='corroboration_review_only'
        else: continue
        seen.add(u)
        same=any(c['publisher'].strip().casefold()==a['publisher'].strip().casefold() for a in e['baseline'])
        out.append({'id':c['id'],'url':c.get('resolved_url') or c['url'],'publisher':c['publisher'],'published_at':c['published_at'],'type':rel,'role':role,'novelty':novelty,'independence':'uncertain' if same or d['independence']=='independent' else d['independence'],'same_publisher':same,'quote_sha256':d.get('quote_sha256'),'requires_body_revalidation':True})
    return out
def build(report,discovery):
    if str(report['source_run_id'])!=str(discovery['run_id']) or report['edition']!=discovery['edition']: raise ValueError('Mismatched edition')
    reviews={r['id']:r for r in report['reviews']}; ds={str(e['id']):e for e in discovery['rows']}; rows=[]; metrics=Counter();
    for e in report['rows']:
        k=e['id']; r=reviews[k]; original=ds[k]; assert e['title']==original['title']; assert {d['id'] for d in r['decisions']}=={c['id'] for c in e['candidates']}
        a=assess(e,r); selected=select(e,r); decisions={d['id']:d for d in r['decisions']}; cand=[]
        for c in e['candidates']:
            match=next((x for x in original['candidates'] if x['title']==c['title'] and (canon(x['url'])==canon(c['url']) or x['source']==c['publisher'])),{})
            ranking=screen({**c,'summary':match.get('summary','')},original['anchors']); d=decisions[c['id']]; relevant=d['relation'] in {'event','background','analysis'}
            metrics['reviewed_pairs']+=1; metrics['relevant_pairs']+=relevant; metrics['priority_pairs']+=ranking['tier']=='priority'; metrics['priority_relevant']+=relevant and ranking['tier']=='priority'; metrics['priority_unrelated']+=d['relation']=='unrelated' and ranking['tier']=='priority'; metrics['reserve_relevant']+=relevant and ranking['tier']=='reserve'
            cand.append({'id':c['id'],**ranking,'prior_relation':d['relation'],'prior_novelty':d['novelty']})
        additions=[s for s in selected if s['role']=='provisional_addition']; metrics[a['route']]+=1; metrics['provisional_additions']+=len(additions); metrics['events_with_additions']+=bool(additions); metrics['recovery_with_event_addition']+=a['route']=='recovery' and any(s['type']=='event' for s in additions)
        rows.append({'id':k,'title':e['title'],'assessment':a,'baseline_source_ids':[x['id'] for x in e['baseline']],'candidate_screening':cand,'evidence_manifest':selected,'event_gate_unchanged':True})
    return {'version':'56.4','edition':report['edition'],'source_run_id':report['source_run_id'],'status':'offline_diagnostic','limitations':['Prior AI decisions are not ground truth.','Ranking replay uses only previously reviewed candidates, not all 294 candidates.','No candidate is discarded by screening.','Manifest is not a writer-ready evidence package; body and quote revalidation required.','No fresh semantic assessment or recovery success claimed.'],'metrics':dict(metrics),'rows':rows}
class Tests(unittest.TestCase):
    def test_no_body(self): self.assertEqual(assess({'baseline':[]},{'gaps':['none'],'background_needed':False})['route'],'recovery')
    def test_no_gap_not_sufficient(self): self.assertEqual(assess({'baseline':[{'status':'article','chars':800}]},{'gaps':['none'],'background_needed':False})['route'],'sufficiency_unconfirmed')
    def test_numbers(self): self.assertEqual(screen({'title':'Federal Reserve cuts rates 25'},[{'title':'Federal Reserve cuts rates 50'}])['tier'],'priority')
    def test_different_subject(self): self.assertEqual(screen({'title':'Football match result'},[{'title':'Federal Reserve cuts rates'}])['tier'],'reserve')
    def test_background_no_gate(self): self.assertEqual(assess({'baseline':[]},{'gaps':['context'],'background_needed':True})['route'],'recovery')
    def test_unrelated_not_selected(self): self.assertEqual(select({'baseline':[],'candidates':[{'id':'c','url':'https://a.com/a','status':'article'}]},{'decisions':[{'id':'c','relation':'unrelated','novelty':'new','eligible_for_manual_review':True}]}),[])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--researcher');p.add_argument('--discovery');p.add_argument('--out',default='evidence-selection-report.json');a=p.parse_args()
    if a.self_test: unittest.main(argv=['test'])
    else:
        result=build(read(a.researcher),read(a.discovery));Path(a.out).write_text(json.dumps(result,ensure_ascii=False,indent=2));print(result['metrics'])
