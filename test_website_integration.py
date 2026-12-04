"""Offline integration fixtures and assertions; no network or Gemini calls."""
import json, tempfile, copy
from pathlib import Path
from datetime import datetime, timezone
from recovery_control import plan, finish
from build_website_preview import build, validate
from partial_publish import demo


def main():
    start=1796340000; old={}; now=start
    for c,delay in enumerate([1800,3600,7200,None],1):
        state=finish(old,c,'test_or_resume' if c==1 else 'automatic',now,now+60,str(100+c),'75',True,False)
        assert state['automatic_cycles']==c and state['manual_cycles']==0
        assert len(state['history'])==c
        if delay:
            assert state['status']=='recovering' and state['next_at']==now+60+delay
            assert plan(state,'automatic',state['next_at']-1) is None
            assert plan(state,'automatic',state['next_at'])==c+1
            try: plan(state,'manual_recovery',now)
            except ValueError: pass
            else: raise AssertionError('Manual allowed during auto series')
            now=state['next_at']
        else:
            assert state['status']=='exhausted' and state['next_at'] is None
            assert plan(state,'automatic',now+10000) is None
        old=state
    assert plan(old,'manual_recovery',now)==5
    manual=finish(old,5,'manual_recovery',now,now+60,'105','75',True,False)
    assert manual['status']=='exhausted' and manual['automatic_cycles']==4 and manual['manual_cycles']==1 and manual['next_at'] is None
    assert len(manual['history'])==5 and plan(manual,'automatic',now+10000) is None
    completed=finish(manual,6,'manual_recovery',now+60,now+120,'106','0',True,True)
    assert completed['status']=='complete' and completed['manual_cycles']==2
    assert plan(completed,'automatic',now+20000) is None
    blocked=finish({},1,'test_or_resume',start,start+60,'101','1',True,False)
    assert blocked['status']=='blocked' and blocked['next_at'] is None
    assert finish({},1,'test_or_resume',start,start+60,'101','75',False,False)['status']=='blocked'
    print('PASS: four auto cycles, due-time gate, complete history, manual single cycle, no automatic restart, blocked errors')
    demo()
    out=Path('website_demo');out.mkdir(exist_ok=True)
    inputs=sorted(Path('partial_demo').glob('*.json'))
    assert len(inputs)==6
    sample=json.loads(inputs[4].read_text());previous={'schema_version':2,'date':'2026-12-03','stories':copy.deepcopy(sample['stories'][:3]),'essential_ids':['1','2','3'],'publication':{'status':'complete','synthetic_test':True}}
    for s in previous['stories']:
        s['title']='Previous edition · '+s['title']
    for path in inputs:
        data=json.loads(path.read_text())
        if data['publication']['status']=='partial':
            # Provide genuine simulated four-cycle history, not invented production data.
            data['publication']['recovery']=copy.deepcopy(old)
        build('magazine_preview.html',data,previous,out/(path.stem+'.html'))
    unavailable={'schema_version':2,'date':'2026-12-04','stories':[],'essential_ids':[],'raw_feed':[],'publication':{'status':'unavailable','stage':'collection','synthetic_test':True,'recovery':blocked,'max_cycles':4}}
    build('magazine_preview.html',unavailable,previous,out/'07-unavailable.html')
    complete=copy.deepcopy(previous);complete['date']='2026-12-04';build('magazine_preview.html',complete,None,out/'08-complete.html')
    manual_demo=copy.deepcopy(sample);manual_demo['publication']['status']='partial';manual_demo['publication']['recovery']=manual;build('magazine_preview.html',manual_demo,previous,out/'09-manual-exhausted.html')
    # Verify script data escaping against malicious title.
    escaped=copy.deepcopy(complete);escaped['stories'][0]['title']='</script><script>alert(1)</script>'
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/'x.html';build('magazine_preview.html',escaped,None,path);text=path.read_text();assert '<script>alert(1)</script>' not in text and '\\u003c/script\\u003e' in text
        try: build('magazine_preview.html',complete,dict(previous,date='2027-01-01'),path)
        except ValueError: pass
        else: raise AssertionError('Future previous edition accepted')
    print('PASS: nine standalone website previews, safe JSON embedding, previous edition validation')

if __name__=='__main__': main()
