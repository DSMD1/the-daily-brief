"""V58.2.31c: freeze model inputs and independent editorial reference; zero AI."""
import argparse, hashlib, json, unittest
from pathlib import Path
from collections import Counter
VERSION='58.2.31c'
ACQ_PIN='68b3cdfded77960dbd3a5bb407ffb79f877ddc1e66efd869ccd3a70c36ef31fc'
REF_BLOB='d25d8de456f8805eb6dbdfe9b6d3eb19fcf54147'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
def load(path,pin,git=False):
    raw=Path(path).read_bytes();need((blob(raw) if git else sha(raw))==pin,'Pinned input mismatch');return json.loads(raw)
def build(acq,ref):
    need(acq['version']=='58.2.31b' and acq['metrics']['acquisition_complete'] is True and acq['metrics']['publication_authorized'] is False,'Acquisition identity mismatch')
    need(ref['version']==VERSION and ref['acquisition_sha256']==ACQ_PIN and ref['publication_authorized'] is False,'Reference identity mismatch')
    rows={r['candidate_id']:r for r in acq['rows']}
    need(len(rows)==len(acq['rows'])==15,'Acquisition census mismatch')
    need([c['event'] for c in ref['cases']]==['T02','T03','T04','T06'] and ref['held_groups']==['T01','T05'],'Group census mismatch')
    tasks=[];audits=[];used=set();counts=Counter()
    for c in ref['cases']:
        e=c['event'];units=[];sources=[];scope={};ids=set()
        expected={k for k,r in rows.items() if r['group_id']==e and r['status']=='article'}
        need({s['id'] for s in c['sources']}==expected and len(c['sources'])==len(expected),'Source census mismatch')
        for s in c['sources']:
            k=s['id'];r=rows[k];need(k not in used,'Duplicate source');used.add(k)
            body=r['text'];need(sha(body.encode())==r['text_sha256']==s['body_sha256'] and len(body)==r['characters'],'Body integrity mismatch')
            parts=body.split('\n');need(len(parts)==s['paragraph_count'] and all(p.strip() for p in parts),'Paragraph census mismatch')
            sid=k.split('-')[-1];a=r['article']
            sources.append({'source_id':sid,'publisher':a['source'],'title':a['title'],'url':a['url'],'published_at':a['published_at'],'body_sha256':s['body_sha256']})
            offset=0
            for n,p in enumerate(parts,1):
                uid=f'{sid}-P{n}';need(uid not in ids,'Duplicate paragraph');ids.add(uid)
                units.append({'unit_id':uid,'source_id':sid,'start':offset,'end':offset+len(p),'text':p,'text_sha256':sha(p.encode())})
                scope[uid]='candidate_in_scope';offset+=len(p)+1
            need(offset==len(body)+1,'Offset mismatch')
        for source,lo,hi,label in c['excluded']:
            need(source in expected and type(lo) is int and type(hi) is int and 1<=lo<=hi and label in ('other_event','boilerplate'),'Invalid exclusion')
            for n in range(lo,hi+1):
                uid=f"{source.split('-')[-1]}-P{n}";need(scope.get(uid)=='candidate_in_scope','Invalid or overlapping exclusion');scope[uid]=label
        def links(xs):
            need(isinstance(xs,list) and len(xs)==len(set(xs)) and set(xs)<=ids,'Invalid unit links')
        claims=c['claims'];need([x['id'] for x in claims]==[f'C{i}' for i in range(1,7)],'Claim census mismatch')
        for x in claims:
            need(x['status'] in ('full','partial','none') and isinstance(x['text'],str) and x['text'].strip(),'Invalid claim')
            links(x['support']);links(x['limits'])
            need(all(scope[u]=='candidate_in_scope' for u in x['support']),'Excluded support')
            need(bool(x['support'])==(x['status']!='none') and (x['status']=='full' or bool(x['limits'])),'Support/limit mismatch')
            need(not set(x['support'])&set(x['limits']),'Overlapping support and limits')
            need(len(x['flags'])==len(set(x['flags'])) and set(x['flags'])<={'attribution','temporal','conditional','uncertainty','scope'},'Invalid flags')
            counts[x['status']]+=1
        for g in c['groups']:
            links(g['ids']);need(g['ids'] and all(scope[u]=='candidate_in_scope' for u in g['ids']),'Invalid reader group')
        need(len({g['name'] for g in c['groups']})==len(c['groups']),'Duplicate reader group')
        for pair in c['deps']:
            need(len(pair)==2,'Invalid dependency');links(pair)
        # Deliberate allowlist. All acquired text (including negative controls)
        # is visible, but no role/scope/reference/dependency/answer metadata.
        tasks.append({'event':e,'title':c['title'],'sources':sources,'units':units,'claims':[{'id':x['id'],'text':x['text']} for x in claims]})
        audits.append({'event':e,'scope':scope,'source_count':len(sources),'paragraph_count':len(units),'claim_count':len(claims),'reader_group_count':len(c['groups'])})
    need(dict(counts)=={'full':10,'none':10,'partial':4},'Status census mismatch')
    need(sum(x['paragraph_count'] for x in audits)==195 and sum(x['reader_group_count'] for x in audits)==31 and len(used)==9,'Reference census mismatch')
    held=[{'candidate_id':k,'group_id':r['group_id'],'status':r['status'],'reason':'single_source_group' if r['group_id'] in ref['held_groups'] else 'unavailable_source'} for k,r in rows.items() if k not in used]
    need(len(held)==6,'Held census mismatch')
    return {'version':VERSION,'tasks':tasks,'publication_authorized':False},{'version':VERSION,'cases':audits,'held':held,'claim_status_counts':dict(counts),'gemini_api_requests':0,'publication_authorized':False}
def run(a):
    acq=load(a.acquisition,ACQ_PIN);ref=load(a.reference,REF_BLOB,True)
    inputs,audit=build(acq,ref);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    for name,d in [('multisource-model-inputs.json',inputs),('reference-validation.json',audit)]:
        (out/name).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'editorial-reference.json').write_bytes(Path(a.reference).read_bytes())
    public={'version':VERSION,'cases':len(inputs['tasks']),'sources':9,'paragraphs':195,'claims':24,'reader_groups':31,'held_materials':len(audit['held']),'claim_status_counts':audit['claim_status_counts'],'gemini_api_requests':0,'publication_authorized':False}
    Path('writer-multisource-reference-report.json').write_text(json.dumps(public,indent=2),encoding='utf-8')
class Tests(unittest.TestCase):
    def test_hash(self):self.assertEqual(sha(b'abc'),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    def test_blob(self):self.assertEqual(blob(b''),'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391')
    def test_bad_pin(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x';p.write_text('{}')
            with self.assertRaises(ValueError):load(p,'wrong')
    def test_bad_acquisition(self):
        with self.assertRaises(ValueError):build({'version':'wrong'}, {})
    def test_bad_reference(self):
        with self.assertRaises(ValueError):build({'version':'58.2.31b','metrics':{'acquisition_complete':True,'publication_authorized':False}},{'version':'wrong'})
    def test_bad_census(self):
        with self.assertRaises(ValueError):build({'version':'58.2.31b','metrics':{'acquisition_complete':True,'publication_authorized':False},'rows':[]},{'version':VERSION,'acquisition_sha256':ACQ_PIN,'publication_authorized':False})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--acquisition');p.add_argument('--reference');p.add_argument('--output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:run(a)
        except Exception as e:print('Multisource reference validation failed:',type(e).__name__);raise SystemExit(1)
