"""V56.6 isolated paired evaluation; uses production V56.5.3 functions, never publishes."""
import argparse, copy, hashlib, json, os, time, unittest, tempfile
from contextlib import chdir
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine
import source_department as dept

VERSION='56.6'
SNAP='source-private-ab-snapshot.json'
ENH='source-private-ab-enhanced.json'
RESULT='source-private-ab-results.json'
REPORT=Path('enrichment-quality-report.json')

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def save(name,x):engine.atomic_json(engine.CACHE/name,x)
def load(name):return json.loads((engine.CACHE/name).read_text(encoding='utf-8'))
def exists(name):return (engine.CACHE/name).exists()
def attempts():return dict(engine.ATTEMPTS)
def diff(a,b):return {k:b[k]-a[k] for k in a}
def sample(events):
    # Fixed before enrichment: Essential 10 + up to five limited and five full, fill unused slots in Chief order.
    essential=events[:10]; rest=events[10:]; limited=[e for e in rest if engine.coverage(e)!='article_text']; full=[e for e in rest if engine.coverage(e)=='article_text']
    chosen={e['id'] for e in essential+limited[:5]+full[:5]}
    for e in rest:
        if len(chosen)>=min(20,len(events)):break
        chosen.add(e['id'])
    return [copy.deepcopy(e) for e in events if e['id'] in chosen]
class Captured(Exception):pass

def freeze():
    if exists(SNAP):
        s=load(SNAP)
        if s['raw_sha256']!=hashlib.sha256(Path('raw_news.json').read_bytes()).hexdigest():raise RuntimeError('Frozen snapshot raw mismatch')
        return s
    def capture(events,lookup,raw,eng):
        s={'version':VERSION,'raw_sha256':hashlib.sha256(Path('raw_news.json').read_bytes()).hexdigest(),'all_selected':len(events),'selection':[{'id':e['id'],'title':e['title'],'tags':e['tags'],'source_ids':e['source_ids']} for e in events],'sample':sample(events),'date':datetime.fromisoformat(raw['collected_at']).astimezone(timezone(timedelta(hours=8))).date().isoformat(),'selection_attempts':attempts()}
        if any(not e.get('original_event') for e in s['sample']):raise RuntimeError('Missing V56.5.3 original event anchor')
        save(SNAP,s);raise Captured()
    os.environ['V2_SOURCE_DEPARTMENT']='1'
    with patch.object(dept,'enrich',capture):
        try:engine.build()
        except Captured:return load(SNAP)
    raise RuntimeError('Baseline capture not reached')

def render(e,date):
    # Same production writer, evidence gate, output fields and fidelity review for both arms.
    # Single-event batches are intentional for pairing/resume; no change to live pipeline.
    e=copy.deepcopy(e);level=engine.coverage(e)
    if level=='article_text':s=engine.ask_stories(engine.writer_prompt(True,'56.5.3'),[e],16000)['stories'][0]
    else:
        s=engine.brief(e)
        if level=='rss_summary':s['summary']='\n\n'.join(r['name']+'：'+r['text'] for r in e['evidence'] if r['text'].strip())
    watch=s.get('watch',[])
    story={'id':e['id'],'category':e['tags'][0],'tags':e['tags'],'title':s['title'],'summary':s['summary'],'context':s['full_story'],'full_story':s['full_story'],'importance':s['importance'],'watch':[x for x in watch if isinstance(x,str)][:3] if isinstance(watch,list) else [],'sources':[{k:r[k] for k in ('name','url','published_at')} for r in e['evidence']],'evidence_level':'article' if e['article_available'] else 'limited','image_url':None,'source_coverage':level,'relevance_days':max(1,min(30,s.get('relevance_days',7))) if type(s.get('relevance_days')) is int else 7}
    if level=='article_text':story=engine.audit_stories([story],[e],date)[0]
    return story

def public_story(s):
    if not s:return None
    # Do not export private evidence, raw model responses, or reviewer quotes.
    out={k:s.get(k) for k in ('id','title','summary','full_story','importance','watch','sources','source_coverage','review_status','event_identity_status')}
    r=s.get('source_review',{})
    out['review_change_count']=len(r.get('changes',[]));out['review_note_count']=len(r.get('notes',[]))
    # Production RSS fallback contains raw excerpts: omit from public diagnostic.
    if out['source_coverage']=='rss_summary':out['summary']='[原始 RSS 摘要未輸出至公開診斷報告；請參閱來源。]'
    return out

def build_report(s,enh,state,source_report):
    rows=[];mapping={}; by={e['id']:e for e in (enh or [])}; original={e['id']:e for e in s['sample']}
    for sid,a in original.items():
        r=state.get('pairs',{}).get(sid,{}); b=by.get(sid); changed=b is not None and digest(a)!=digest(b)
        aa=public_story(r.get('A'));bb=public_story(r.get('B')); swap=int(digest([s['raw_sha256'],sid])[-1],16)%2==1
        mapping[sid]={'left':'B' if swap else 'A','right':'A' if swap else 'B'}
        rows.append({'id':sid,'rank':int(sid),'essential':int(sid)<=10,'original_title':a['title'],'original_sources':[{k:r[k] for k in ('name','url','published_at')} for r in a['evidence']],'evidence_changed':changed if b is not None else None,'identical_evidence_reused':r.get('reused',False),'baseline_coverage':engine.coverage(a),'enhanced_coverage':engine.coverage(b) if b else None,'left':bb if swap else aa,'right':aa if swap else bb,'complete':aa is not None and bb is not None,'requests_A':r.get('requests_A'),'requests_B':r.get('requests_B')})
    complete=[r for r in rows if r['complete']]; changed=[r for r in complete if r['evidence_changed']]
    report={'version':VERSION,'date':s['date'],'raw_sha256':s['raw_sha256'],'all_selected':s['all_selected'],'sample_size':len(rows),'complete_pairs':len(complete),'changed_complete_pairs':len(changed),'unchanged_reused':sum(r['identical_evidence_reused'] for r in complete),'initial_coverage':dict(Counter(r['baseline_coverage'] for r in rows)),'enhanced_coverage':dict(Counter(r['enhanced_coverage'] or 'pending' for r in rows)),'series_requests':attempts(),'source_report':source_report,'pairs':rows,'limitations':['Paired diagnostic sample, not representative of all news.','Same production prompts; single-event batches, shared fallback model pool; model and stochastic differences can remain.','Identical evidence reuses A; not an independent second generation.','Review is source fidelity, not independent fact-checking. Raw evidence not exported.','RSS excerpts omitted from public diagnostic.']}
    engine.atomic_json(REPORT,report);engine.atomic_json(Path('enrichment-quality-key.json'),mapping)
    return report

def run():
    engine.load_budget();s=freeze();engine.FIDELITY_PROMPT=engine.FIDELITY_V5652_PROMPT
    state=load(RESULT) if exists(RESULT) else {'pairs':{}}
    raw=json.loads(Path('raw_news.json').read_text());lookup={i+1:a for i,a in enumerate(raw['articles'])}
    enhanced=load(ENH) if exists(ENH) else None
    source_report=json.loads(Path('source-department-report.json').read_text()) if Path('source-department-report.json').exists() else state.get('source_report')
    try:
        if enhanced is None:
            enhanced=dept.enrich(copy.deepcopy(s['sample']),lookup,raw,engine)
            if [e['id'] for e in enhanced]!=[e['id'] for e in s['sample']]:raise RuntimeError('Enrichment changed event order')
            for a,b in zip(s['sample'],enhanced):
                if a['original_event']!=b['original_event'] or a['tags']!=b['tags'] or a['title']!=b['title']:raise RuntimeError('Enrichment changed event identity metadata')
            source_report=json.loads(Path('source-department-report.json').read_text());state['source_report']=source_report;save(RESULT,state);save(ENH,enhanced)
        by={e['id']:e for e in enhanced}
        # Interleave paired arms, alternate first arm to reduce systematic model/time bias.
        for a in s['sample']:
            sid=a['id'];b=by[sid];r=state['pairs'].setdefault(sid,{})
            same=digest(a)==digest(b)
            order=['A','B'] if same or int(sid)%2 else ['B','A']
            for arm in order:
                if arm in r:continue
                if same and arm=='B':r['B']=copy.deepcopy(r['A']);r['reused']=True;r['requests_B']={k:0 for k in attempts()}
                else:
                    engine.check_cycle_time()
                    start_key='start_'+arm
                    if start_key not in r:r[start_key]=attempts();save(RESULT,state)
                    r[arm]=render(a if arm=='A' else b,s['date']);r['requests_'+arm]=diff(r[start_key],attempts())
                save(RESULT,state);build_report(s,enhanced,state,source_report)
            print('Completed pair',sid,flush=True)
    finally:build_report(s,enhanced,state,source_report)
    if len(state['pairs'])!=len(s['sample']) or any(not all(x in r for x in ('A','B')) for r in state['pairs'].values()):raise RuntimeError('Incomplete A/B test')

def checkpoint(mode,path):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    secret=os.environ.get('GEMINI_API_KEY')
    if not secret:raise RuntimeError('Missing secret for A/B checkpoint')
    cipher=AESGCM(hashlib.sha256(b'daily-brief/ab/v56.6\0'+secret.encode()).digest()); aad=b'v56.6-checkpoint';path=Path(path)
    if mode=='seal':
        files={f.name:json.loads(f.read_text()) for f in engine.CACHE.glob('*.json')}
        # Preserve exact raw bytes so the frozen SHA256 survives restoration.
        payload={'version':VERSION,'raw':Path('raw_news.json').read_text(encoding='utf-8'),'cache':files}
        nonce=os.urandom(12);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(nonce+cipher.encrypt(nonce,json.dumps(payload,ensure_ascii=False).encode(),aad))
    else:
        data=path.read_bytes()
        try:payload=json.loads(cipher.decrypt(data[:12],data[12:],aad))
        except Exception:raise RuntimeError('A/B checkpoint could not be decrypted') from None
        if payload['version']!=VERSION or not isinstance(payload['cache'],dict):raise RuntimeError('Invalid A/B checkpoint')
        if any(Path(k).name!=k or not k.endswith('.json') for k in payload['cache']):raise RuntimeError('Invalid checkpoint filename')
        if Path('raw_news.json').exists() or any(engine.CACHE.glob('*.json')):raise RuntimeError('Refusing to restore into nonempty workspace')
        Path('raw_news.json').write_text(payload['raw'],encoding='utf-8')
        for k,v in payload['cache'].items():save(k,v)

class Tests(unittest.TestCase):
    def test_sample(self):
        events=[{'id':str(i),'evidence':[{'status':'article' if i%2 else 'headline','text':'body' if i%2 else ''}]} for i in range(1,41)]
        selected=sample(events);self.assertEqual(len(selected),20);self.assertEqual([e['id'] for e in selected[:10]],[str(i) for i in range(1,11)]);self.assertEqual(sum(engine.coverage(e)=='article_text' for e in selected),10);self.assertEqual(len(sample(events[:12])),12)
    def test_private_export(self):
        s={'source_coverage':'rss_summary','summary':'PRIVATE EXCERPT','source_review':{'changes':[{'quote':'PRIVATE QUOTE'}]},'evidence':[{'text':'PRIVATE BODY'}]}
        out=json.dumps(public_story(s));self.assertNotIn('PRIVATE',out);self.assertEqual(public_story(s)['review_change_count'],1)
    def test_brief(self):
        e={'id':'1','title':'test','tags':['國際'],'source_ids':[1],'article_available':False,'evidence':[{'name':'source','title':'test','url':'https://example.com','published_at':'2026-12-01','status':'headline','text':''}]}
        with patch.object(engine,'ask_stories',side_effect=AssertionError('Unexpected AI call')):s=render(e,'2026-12-01')
        self.assertEqual(s['full_story'],'');self.assertEqual(s['source_coverage'],'headline_only')
    def test_checkpoint(self):
        with tempfile.TemporaryDirectory() as d, chdir(d), patch.object(engine,'CACHE',Path('.v2_checkpoint')), patch.dict(os.environ,{'GEMINI_API_KEY':'fixture-key'}):
            Path('raw_news.json').write_text('{"articles": []}\n');raw=Path('raw_news.json').read_bytes();save(SNAP,{'secret':'PRIVATE BODY'});save('review.json',{'quote':'PRIVATE QUOTE'})
            checkpoint('seal','checkpoint.bin');self.assertNotIn(b'PRIVATE',Path('checkpoint.bin').read_bytes())
            Path('raw_news.json').unlink()
            for f in engine.CACHE.glob('*.json'):f.unlink()
            checkpoint('restore','checkpoint.bin');self.assertEqual(Path('raw_news.json').read_bytes(),raw);self.assertEqual(load(SNAP)['secret'],'PRIVATE BODY');self.assertEqual(load('review.json')['quote'],'PRIVATE QUOTE')
    def test_resume_pairs(self):
        def event(i):return {'id':str(i),'title':'fixture '+str(i),'tags':['國際'],'source_ids':[i],'article_available':False,'original_event':{'id':str(i)},'evidence':[{'name':'fixture','title':'fixture '+str(i),'url':'https://example.com/'+str(i),'published_at':'2026-12-01','status':'headline','text':''}]}
        a=[event(1),event(2)];b=copy.deepcopy(a);b[0]['evidence'][0]['text']='new evidence';b[0]['evidence'][0]['status']='rss'
        snap={'raw_sha256':'fixture','date':'2026-12-01','all_selected':2,'sample':a}
        with tempfile.TemporaryDirectory() as d,chdir(d),patch.object(engine,'CACHE',Path('.v2_checkpoint')),patch.object(engine,'load_budget'),patch.object(engine,'check_cycle_time'),patch.object(engine,'FIDELITY_PROMPT',engine.FIDELITY_V5652_PROMPT),patch(__name__+'.freeze',return_value=snap),patch(__name__+'.REPORT',Path('enrichment-quality-report.json')):
            Path('raw_news.json').write_text('{"articles":[]}');save(ENH,b)
            calls=[]
            def fake_render(e,date):
                calls.append((e['id'],engine.coverage(e)))
                if len(calls)==2:raise engine.ModelsUnavailable('simulated interruption')
                return {'id':e['id'],'title':e['title'],'source_coverage':engine.coverage(e),'summary':'fixture'}
            with patch(__name__+'.render',side_effect=fake_render):
                with self.assertRaises(engine.ModelsUnavailable):run()
            self.assertIn('A',load(RESULT)['pairs']['1']);self.assertNotIn('B',load(RESULT)['pairs']['1'])
            def resume_render(e,date):
                calls.append((e['id'],engine.coverage(e)));return {'id':e['id'],'title':e['title'],'source_coverage':engine.coverage(e),'summary':'fixture'}
            with patch(__name__+'.render',side_effect=resume_render):run()
            r=json.loads(Path('enrichment-quality-report.json').read_text());self.assertEqual(r['complete_pairs'],2);self.assertEqual(r['unchanged_reused'],1);self.assertEqual(r['changed_complete_pairs'],1);self.assertEqual(calls.count(('1','headline_only')),1);self.assertEqual(calls.count(('2','headline_only')),1)
    def test_digest(self):
        self.assertEqual(digest({'a':1,'b':2}),digest({'b':2,'a':1}));self.assertNotEqual(digest({'a':1}),digest({'a':2}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--seal');p.add_argument('--restore');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.seal:checkpoint('seal',a.seal)
    elif a.restore:checkpoint('restore',a.restore)
    else:
        try:run()
        except (engine.ModelsUnavailable,engine.CycleTimeLimit) as exc:print(str(exc),flush=True);raise SystemExit(75)
