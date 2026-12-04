"""Safe, dry-run partial edition snapshots. No API calls or live publishing."""
import json, os, time
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit

SNAPSHOT=Path('v2_partial_snapshot.json')

def atomic(path, data):
    path=Path(path); tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(path)

def source(a):
    url=a.get('url',''); p=urlsplit(url)
    if p.scheme not in ('https','http') or not p.hostname or p.username or p.password: raise ValueError('Invalid publisher link')
    return {'name':a['source'],'url':url,'published_at':a['published_at']}

class PartialEdition:
    def __init__(self, raw):
        self.date=datetime.fromisoformat(raw['collected_at']).astimezone(timezone(timedelta(hours=8))).date().isoformat()
        self.lookup={i+1:a for i,a in enumerate(raw['articles'])}
        self.events=[]; self.reviewed={}; self.written=0; self.expected_reviews=None; self.sections=0
        self.stage='section'; self.save()
    def select(self, events):
        self.events=events; self.stage='extraction'; self.save()
    def brief(self, e):
        rows=[self.lookup[i] for i in e['source_ids']]
        first=rows[0]; title=first['title']; src=[source(a) for a in rows]
        return {'id':e['id'],'category':e['tags'][0],'tags':e['tags'],'title':title,
                'summary':f"{first['source']} 報道：{title}。完整編輯內容暫未提供，請參閱原始來源。",
                'context':'','full_story':'','importance':'','watch':[],'sources':src,
                'evidence_level':'limited','source_coverage':'headline_only','image_url':None,'relevance_days':7,'publication_status':'brief_pending'}
    def save(self):
        # Before chief selection, retain feed entries separately, never pretend they are Essential 10.
        raw=[]
        if not self.events:
            seen=set()
            for i,a in self.lookup.items():
                try: src=source(a)
                except (ValueError,KeyError): continue
                if src['url'] in seen: continue
                seen.add(src['url']); raw.append({'id':f'raw-{i}','title':a['title'],'category':a['category'],'source':src})
        stories=[]
        for e in self.events:
            s=self.reviewed.get(e['id'])
            if s and s.get('review_status') in ('source_aligned','corrected') and s.get('full_story'):
                # Do not expose reviewer quotes or internal draft history in partial output.
                s={k:v for k,v in s.items() if k!='source_review'}; s['publication_status']='reviewed'
            else:
                s=self.brief(e)
                if e['id'] in self.reviewed: s['publication_status']='brief_review_notes'
            stories.append(s)
        atomic(SNAPSHOT,{'schema_version':2,'date':self.date,'essential_ids':[e['id'] for e in self.events[:10]],'stories':stories,'raw_feed':raw,
            'publication':{'status':'recovering','stage':self.stage,'sections_processed':self.sections,'selected':len(self.events),'written':self.written,'reviews_processed':len(self.reviewed),'reviews_expected':self.expected_reviews,'full_available':sum(s['publication_status']=='reviewed' for s in stories),'updated_at':datetime.now(timezone.utc).isoformat(),'preview_only':True}})

def finalize(snapshot, recovery, output):
    state=json.loads(Path(recovery).read_text()); path=Path(snapshot)
    if state['status']=='complete': return False
    if not path.exists():
        data={'schema_version':2,'date':datetime.fromtimestamp(state['started_at'],timezone(timedelta(hours=8))).date().isoformat(),'essential_ids':[],'stories':[],'raw_feed':[],'publication':{'stage':'collection','selected':0,'written':0,'reviews_processed':0,'reviews_expected':None,'full_available':0,'preview_only':True,'updated_at':datetime.now(timezone.utc).isoformat()}}
    else: data=json.loads(path.read_text())
    pub=data['publication']; pub['status']='recovering' if state['status']=='recovering' else ('partial' if data['stories'] or data['raw_feed'] else 'unavailable')
    pub['recovery']={k:state.get(k) for k in ('cycle','automatic_cycles','manual_cycles','mode','status','reason','started_at','cycle_started_at','finished_at','next_at','run_id','history')}; pub['max_cycles']=4
    atomic(output,data); return True

def demo():
    # Explicitly fictional fixture; never use for live publication.
    from tempfile import TemporaryDirectory
    from contextlib import chdir
    output=Path('partial_demo').resolve(); output.mkdir(exist_ok=True)
    raw={'collected_at':'2026-12-04T01:00:00+00:00','articles':[{'title':f'Synthetic publisher headline {i}','source':'Fictional Test Publisher','category':'國際','published_at':'2026-12-04T00:00:00+00:00','url':f'https://example.invalid/story/{i}'} for i in range(1,11)]}
    events=[{'id':str(i),'title':a['title'],'tags':['國際'],'source_ids':[i]} for i,a in enumerate(raw['articles'],1)]
    with TemporaryDirectory() as tmp, chdir(tmp):
        p=PartialEdition(raw)
        state={'cycle':1,'status':'recovering','reason':'Simulated HTTP 503','started_at':1796340000,'cycle_started_at':1796340000,'finished_at':1796340060,'next_at':1796341860,'run_id':'synthetic','history':[{'cycle':1,'status':'recovering','reason':'Simulated HTTP 503','cycle_started_at':1796340000,'finished_at':1796340060}]}
        def export(name):
            atomic('recovery.json',state)
            path=output/(name+'.json'); finalize(SNAPSHOT,'recovery.json',path)
            d=json.loads(path.read_text()); d['publication']['synthetic_test']=True; atomic(path,d)
        export('01-section-interrupted')
        p.stage='chief'; p.save(); export('02-chief-interrupted')
        p.select(events); export('03-extraction-interrupted')
        p.stage='writer'; p.written=5; p.expected_reviews=10; p.save(); export('04-writer-interrupted')
        p.stage='review'; p.written=10
        for i in range(1,5):
            e=events[i-1]; s=p.brief(e); s.update(full_story='Synthetic reviewed body',context='Synthetic reviewed body',summary='Synthetic reviewed summary',importance='Synthetic analysis',review_status='review_notes' if i==4 else 'source_aligned',evidence_level='article',source_coverage='article_text'); p.reviewed[e['id']]=s
        p.save(); export('05-review-interrupted')
        state.update(cycle=4,status='exhausted',next_at=None,reason='Simulated recovery exhausted'); export('06-cycles-exhausted')
        assert len(json.loads((output/'05-review-interrupted.json').read_text())['stories'])==10
        assert json.loads((output/'05-review-interrupted.json').read_text())['publication']['full_available']==3
        state['status']='complete'; atomic('recovery.json',state)
        assert not finalize(SNAPSHOT,'recovery.json',output/'unexpected-complete.json')
    print('Synthetic partial previews exported:',len(list(output.glob('*.json'))))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--demo']: demo()
    else: finalize(*sys.argv[1:])
