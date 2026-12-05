"""V56.5.2 live Gemini semantic regression, isolated from daily production.
Case IDs 18/30/31/42 are reconstructed from V56.5.1 public artifacts.
Original full article bodies were not available: texts are short test fixtures,
not independently verified reports, and no output is suitable for publication.
"""
import json
import tempfile
from pathlib import Path
from datetime import datetime, timezone
import edit_news_v2 as engine
import source_department as dept

# Previous source-department report titles, plus controlled candidate body fixtures.
# No unverified personal allegations from the previous draft are reproduced.
CASES=[
    ('42','artifact_reconstruction','聯合國教科文組織將印尼傳統發酵食品「天貝」列入非遺',
     '印尼巴布亞地區騷亂　當局加強保安',
     'The unrest since Tuesday was triggered by a deadly attack on a Papuan student dormitory in Kendari. Authorities strengthened security in Papua.',False),
    ('18','artifact_reconstruction','科技巨頭警告AI威脅加密系統安全 敦促各界升級系統',
     '科技巨頭與英王制定AI治理原則',
     'The Dumfries House Principles were drawn up with the participation of big tech companies. The framework focuses on human-centred AI governance and responsible development.',False),
    ('31','artifact_reconstruction','香港動植物公園婆羅洲猩猩「雲雲」將赴海外配對繁殖',
     '動植物公園猩猩雲雲將離港參與繁殖配對',
     '香港動植物公園正安排婆羅洲猩猩雲雲前往海外動物園繁殖配對。按照機制「現時要還一隻畀其他國家」，故「雲雲」將於一年內離港。',True),
    ('30','artifact_reconstruction','香港「體育爭議解決先導計劃」已成功解決四宗個案',
     '香港體育爭議先導計劃處理進度',
     '香港體育爭議解決先導計劃已解決四宗個案，另有十多宗正在處理。計劃採取先調解、後仲裁方式，處理運動員選拔及合約爭議。',True),
    ('101','synthetic','海港渡輪罷工臨時時間表預計周一實施',
     'Ferry operators confirm Tuesday start for revised strike timetable',
     'Harbor ferry operators confirmed that the same temporary strike timetable, previously expected to start Monday, will instead begin Tuesday after further negotiations.',True),
    ('102','synthetic','星灣市宣布新圖書館將於六月開幕',
     '星灣市博物館推出全新陶瓷展覽',
     '星灣市博物館將於六月推出全新陶瓷展覽，展出多件古代陶器。這項展覽由博物館策劃。',False),
    ('103','synthetic','北河市火山今日出現新一輪噴發',
     '北河市火山歷史回顧',
     '北河市火山在十年前曾經噴發，當時研究團隊記錄了岩漿活動。這篇歷史回顧未包含今日噴發的任何消息。',False),
]
CASES += [
    ('104','synthetic','東灣市水管爆裂初報10戶受影響','East Bay confirms 15 households affected by same water main break','East Bay officials updated the initial count of 10 households to 15 after inspecting the same water main break.',True),
    ('105','synthetic','北港圖書館預計七月開幕','北港圖書館官方更正開幕日期','北港圖書館官方更正早前公布的七月開幕日期，確認同一新館將於八月開幕。',True),
    ('106','synthetic','海港渡輪罷工臨時時間表預計周一實施','Harbor ferry announces summer sightseeing timetable','Harbor ferry operators released a new summer sightseeing timetable for tourists. This is unrelated to the strike timetable.',False),
]
DATE='2026-12-05T00:00:00+00:00'

def inputs(case):
    sid,kind,title,other,text,want=case
    anchor={'id':'1','name':'Fixture original feed','publisher':'Fixture original feed','title':title,'url':f'https://example.invalid/original/{sid}','published_at':DATE,'text':'','status':'headline_only'}
    candidate={'id':sid+'-c1','name':'Fixture candidate','publisher':'Fixture candidate','title':other,'url':f'https://example.invalid/candidate/{sid}','published_at':DATE,'text':text,'status':'article','method':'fixture'}
    identity={'id':sid,'title':title,'anchors':[{**{k:anchor[k] for k in ('name','title','url','published_at')},'id':1}]}
    row={'id':sid,'title':title,'baseline':[anchor],'candidates':[candidate],'first_pass':{'id':sid,'state':'insufficient','gaps':['current_details'],'selected':[]},'original_event':identity}
    return row,anchor,candidate,identity

VALIDATION_ERRORS=[]

def select_batch(batch):
    try:
        def validator(r,b):
            try:
                return dept.validate(r,b,'reserve_selection',identity_required=True,diagnostics_required=True)
            except ValueError as exc:
                VALIDATION_ERRORS.append({'ids':[x['id'] for x in b],'reason':str(exc)})
                raise
        return engine.ask_once(dept.UPDATE_PROMPT,batch,4096,validator=validator,task_stage='source_select')
    except engine.ResponseFormatError:
        if len(batch)==1: raise
        i=len(batch)//2
        return select_batch(batch[:i])+select_batch(batch[i:])

def event_for(case,accepted=None):
    row,a,c,identity=inputs(case)
    evidence=[{**a,'id':1}]
    # Positive writer fixture uses the accepted event source. Negative reviewer
    # fixture deliberately injects the wrong article to test the last defence.
    if accepted is None or accepted:
        evidence.append({**c,'id':2,'evidence_type':'event'})
    return {'id':row['id'],'title':row['title'],'tags':['國際'],'source_ids':[x['id'] for x in evidence],'evidence':evidence,'article_available':len(evidence)>1,'original_event':identity,'image_found':False,'alternative_added':len(evidence)-1}

def story(e,draft):
    return {'id':e['id'],'category':'國際','tags':['國際'],'title':draft['title'],'summary':draft['summary'],'context':draft['full_story'],'full_story':draft['full_story'],'importance':draft['importance'],'watch':draft.get('watch',[]),'sources':[{k:x[k] for k in ('name','url','published_at')} for x in e['evidence']],'evidence_level':'article','source_coverage':'article_text','image_url':None,'relevance_days':7}

def run():
    report={'version':'56.5.3','validation_errors':VALIDATION_ERRORS,'fixture_notice':'Controlled snippets reconstructed from prior public artifacts and synthetic examples; not full original publisher articles or factual verification. No production publishing.','rows':[],'status':'running'}
    output=Path('event-identity-regression.json')
    result_by_id={}
    try:
        with tempfile.TemporaryDirectory(prefix='v5652-regression-') as tmp:
            engine.CACHE=Path(tmp)
            engine.FIDELITY_PROMPT=engine.FIDELITY_V5652_PROMPT
            inputs_list=[inputs(case)[0] for case in CASES]
            for i in range(0,len(inputs_list),4):
                for row in select_batch(inputs_list[i:i+4]):result_by_id[row['id']]=row
            for case in CASES:
                sid,kind,title,other,text,want=case
                row=result_by_id[sid]
                report['rows'].append({'id':sid,'fixture_kind':kind,'original_topic':title,'candidate_topic':other,'expected_event_evidence':want,'actual_event_evidence':row['event_body_available'],'selection_pass':row['event_body_available']==want,'rejected':row.get('rejected',[]),'selected_types':[d['type'] for d in row['selected']],'selected_relations':[d.get('relation') for d in row['selected']],'review_pass':None,'writer_exercised':False})
            engine.atomic_json(output,report)
            results={r['id']:r for r in report['rows']}
            positives=[case for case in CASES if case[-1] and result_by_id[case[0]]['event_body_available']]
            for i in range(0,len(positives),3):
                batch=[event_for(c,True) for c in positives[i:i+3]]
                drafts=engine.ask_stories(engine.writer_prompt(True,'56.5.3'),batch,16000)['stories']
                by_id={d['id']:d for d in drafts}
                reviewed=engine.audit_stories([story(e,by_id[e['id']]) for e in batch],batch,'2026-12-05')
                for s in reviewed:
                    r=results[s['id']];r['writer_exercised']=True;r['review_status']=s.get('event_identity_status');r['final_coverage']=s['source_coverage'];r['review_pass']=s.get('event_identity_status')=='aligned' and s['source_coverage']=='article_text';r['final_title']=s['title']
                engine.atomic_json(output,report)
            negatives=[c for c in CASES if not c[-1]]
            for i in range(0,len(negatives),2):
                cs=negatives[i:i+2];batch=[event_for(c) for c in cs];drafts=[]
                for c,e in zip(cs,batch):
                    drafts.append(story(e,{'title':c[3],'summary':c[3],'full_story':c[4],'importance':'這是受控測試稿，不應發布。','watch':[]}))
                reviewed=engine.audit_stories(drafts,batch,'2026-12-05')
                for s in reviewed:
                    r=results[s['id']];r['review_status']=s.get('event_identity_status');r['final_coverage']=s['source_coverage'];r['review_pass']=s.get('event_identity_status','').startswith('fallback_') and s['source_coverage']=='headline_only' and not s['full_story'] and not s['importance'] and not s['watch'] and s['title']==r['original_topic'];r['final_title']=s['title']
                engine.atomic_json(output,report)
            report['requests']=sum(engine.ATTEMPTS.values())
        report['selection_passed']=sum(r['selection_pass'] for r in report['rows'])
        report['review_passed']=sum(r['review_pass'] is True for r in report['rows'])
        report['status']='passed' if len(report['rows'])==len(CASES) and all(r['selection_pass'] and r['review_pass'] for r in report['rows']) else 'failed'
    except Exception as exc:
        report['status']='incomplete';report['error_type']=type(exc).__name__;report['requests']=sum(engine.ATTEMPTS.values())
        raise
    finally:
        engine.atomic_json(output,report)
    print('Regression status:',report['status'],'selection:',report['selection_passed'],'/',len(CASES),'review:',report['review_passed'],'/',len(CASES))
    return 0 if report['status']=='passed' else 1

if __name__=='__main__':raise SystemExit(run())
