"""V57.1: observe the unchanged V56.5.3 selection pipeline, stop before extraction."""
import argparse, copy, hashlib, json, os, tempfile, unittest
from collections import Counter
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch
import edit_news_v2 as engine

REPORT=Path('editorial-audit-report.json')
class SelectionCaptured(Exception): pass

def run():
    raw_bytes=Path('raw_news.json').read_bytes(); raw=json.loads(raw_bytes)
    candidates={i:{'id':i,'title':a['title'],'publisher':a['source'],'published_at':a['published_at'],'url':a['url'],'tags':a.get('candidate_tags',[a['category']]),'has_summary':bool(a.get('summary','').strip())} for i,a in enumerate(raw['articles'],1)}
    sections={}; chief={}; selected=[]; completed=False
    before=dict(engine.ATTEMPTS); original_ask=engine.ask
    def report():
        proposed={i for p in chief.get('proposals',[]) for i in p['source_ids']}
        accepted={i for e in selected for i in e['source_ids']}
        # During interruption, section output is provisional, not a final rejection ledger.
        if not chief.get('received'):
            proposed={i for s in sections.values() for p in s.get('proposals',[]) for i in p['source_ids']}
        rows=[]
        for i,c in candidates.items():
            reviewed=[tag for tag,s in sections.items() if i in s['candidate_ids'] and s['complete']]
            rows.append({**c,'reviewed_sections':reviewed,'stage':'selected_source' if i in accepted else 'proposed_source' if i in proposed else 'not_proposed_source' if completed else 'pending_or_not_proposed'})
        data={'version':'57.1','complete':completed,'collected_at':raw['collected_at'],'raw_sha256':hashlib.sha256(raw_bytes).hexdigest(),'raw_source_count':len(candidates),'proposed_source_count':len(proposed),'selected_source_count':len(accepted),'selected_event_count':len(selected),'sections':sections,'chief':chief,'selected_events':selected,'candidates':rows,'api_requests_this_run':{m:engine.ATTEMPTS[m]-before[m] for m in before},'api_requests_checkpoint_series':dict(engine.ATTEMPTS),'limitations':['Source ID not selected does not imply event omitted; alternative reports can cover the same event.','Selection audit is headline/metadata based, not independent fact verification.','No raw RSS summary or article body exported.','No changes to production selection prompts or publication.']}
        engine.atomic_json(REPORT,data)
        return data
    def observe(prompt,data,tokens):
        if isinstance(data,dict) and 'proposals' in data:
            chief.update(received=True,proposals=copy.deepcopy(data['proposals']),candidate_ids=[c['id'] for c in data['sources']],complete=False)
            report(); result=original_ask(prompt,data,tokens)
            # Keep only expected fields, not arbitrary model payloads.
            chief['returned_events']=[{'title':r.get('title'),'source_ids':r.get('source_ids'),'tags':r.get('tags')} for r in result.get('events',[]) if isinstance(r,dict)]
            chief['complete']=True;report();return result
        tag=next((t for t in engine.TAGS if prompt.startswith('你是'+t+'專題編輯。')),None)
        if tag is None: raise RuntimeError('Unexpected request after selection boundary')
        ids=[c['id'] for c in data]; valid=set(ids)
        sections[tag]={'candidate_ids':ids,'complete':False,'proposals':[]};report()
        result=original_ask(prompt,data,tokens)
        for e in result.get('events',[]):
            if not isinstance(e,dict):continue
            refs=list(dict.fromkeys(i for i in e.get('source_ids',[]) if type(i)==int and i in valid))[:3]
            if refs and isinstance(e.get('title'),str) and e['title'].strip():
                sections[tag]['proposals'].append({'title':e['title'],'source_ids':refs,'reason':str(e.get('reason',''))[:300]})
        sections[tag]['complete']=True;report();return result
    def capture(self,events):
        nonlocal completed,selected
        selected=copy.deepcopy(events);completed=True
        # Include empty categories, distinguish from failed/incomplete editor.
        for tag in engine.TAGS:
            if tag not in sections:
                ids=[i for i,c in candidates.items() if tag in c['tags']]
                if ids:raise RuntimeError('Missing section audit: '+tag)
                sections[tag]={'candidate_ids':[],'complete':True,'proposals':[]}
        report();raise SelectionCaptured()
    engine.load_budget();before=dict(engine.ATTEMPTS)
    try:
        with patch.object(engine,'ask',observe),patch.object(engine.PartialEdition,'select',capture),patch.object(engine,'extract',side_effect=AssertionError('Audit must stop before extraction')):
            engine.build()
    except SelectionCaptured:pass
    finally:report()
    if not completed:raise RuntimeError('Selection capture incomplete')
    print('Audit complete:',len(candidates),'sources;',len(selected),'events',flush=True)

class Tests(unittest.TestCase):
    def fixture(self):
        return {'collected_at':'2026-12-06T00:00:00+00:00','articles':[{'title':f'Fixture {i}','source':'Fixture Publisher','category':'國際','candidate_tags':['國際','科技 AI'] if i==1 else ['國際'],'published_at':'2026-12-05T23:00:00+00:00','url':f'https://example.invalid/{i}','summary':'PRIVATE EXCERPT'} for i in range(1,13)]}
    def fake(self,prompt,data,tokens):
        if isinstance(data,dict):return {'events':[{'title':f'Fixture {i}','source_ids':[i],'tags':['國際']} for i in range(1,11)]}
        return {'events':[{'title':c['title'],'source_ids':[c['id']],'reason':'fixture'} for c in data if c['id']<=11]}
    def test_capture(self):
        with tempfile.TemporaryDirectory() as d,chdir(d),patch.object(engine,'CACHE',Path('.v2_checkpoint')),patch.object(engine,'ask',self.fake),patch.object(engine,'load_budget'):
            Path('raw_news.json').write_text(json.dumps(self.fixture()));run();r=json.loads(REPORT.read_text())
            self.assertTrue(r['complete']);self.assertEqual(r['raw_source_count'],12);self.assertEqual(r['proposed_source_count'],11);self.assertEqual(r['selected_source_count'],10);self.assertEqual(r['selected_event_count'],10)
            self.assertEqual(len(r['candidates'][0]['reviewed_sections']),2);self.assertEqual(r['candidates'][11]['stage'],'not_proposed_source');self.assertEqual(r['candidates'][10]['stage'],'proposed_source');self.assertNotIn('PRIVATE EXCERPT',REPORT.read_text());self.assertFalse(Path('v2_preview.json').exists())
    def test_interruption(self):
        with tempfile.TemporaryDirectory() as d,chdir(d),patch.object(engine,'CACHE',Path('.v2_checkpoint')),patch.object(engine,'ask',side_effect=engine.ModelsUnavailable('fixture')),patch.object(engine,'load_budget'):
            Path('raw_news.json').write_text(json.dumps(self.fixture()))
            with self.assertRaises(engine.ModelsUnavailable):run()
            r=json.loads(REPORT.read_text());self.assertFalse(r['complete']);self.assertTrue(all(c['stage']=='pending_or_not_proposed' for c in r['candidates']))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:run()
