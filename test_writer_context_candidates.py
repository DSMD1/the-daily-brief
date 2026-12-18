"""V58.2.5 bounded context candidates; no semantic or publication authorization."""
import argparse, json, re, unittest
from pathlib import Path
from collections import Counter
import test_writer_evidence_refinement as audit

VERSION='58.2.5'
MAX_CHARS=800
need=audit.need
sha=audit.sha

def recover(s):
    body=''
    for i,q in enumerate(s['spans']):
        text=q['text'];start=i*160
        need(q['span_id']==str(i+1) and 6<=len(text)<=220 and sha(text.encode())==q['text_sha256'],'Invalid indexed span')
        need(start<=len(body),'Missing span')
        overlap=min(len(body)-start,len(text))
        need(body[start:start+overlap]==text[:overlap],'Inconsistent overlap')
        body+=text[overlap:]
    need(len(body)==s['characters'] and sha(body.encode())==s['body_sha256'],'Original body not recovered')
    return body

# Deliberately conservative punctuation heuristic, not a language parser.
# Do not treat abbreviations, initials, decimals or source edges as assured boundaries.
ABBR=re.compile(r'(?i)(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|no|fig|gen|lt|col|maj|u\.s|u\.k|e\.g|i\.e)|\b[A-Z])\.$')
def boundaries(body):
    out=[]
    for m in re.finditer(r'[。！？]+|[.!?]+(?=\s|$)',body):
        end=m.end()
        if m.group()=='.' and ABBR.search(body[max(0,end-20):end]):continue
        out.append(end)
    return out

def locate(body,text):
    first=body.find(text)
    need(first>=0,'Evidence not in recovered body')
    if body.find(text,first+1)>=0:return None
    return first,first+len(text)

def expand(body,start,end):
    points=boundaries(body)
    left=max((i for i in points if i<=start),default=0)
    right=min((i for i in points if i>=end),default=len(body))
    while left<start and body[left].isspace():left+=1
    if right-left>MAX_CHARS:return {'status':'over_cap','candidate':None}
    if not (left<=start<end<=right):raise ValueError('Lost original span')
    text=body[left:right]
    return {'status':'candidate','candidate':{'start':left,'end':right,'text':text,'sha256':sha(text.encode()),
            'source_edge_uncertain':left==0 or right==len(body),
            'terminal_boundary_detected':right in points,
            'semantic_review_required':True,'writer_evidence_authorized':False}}

def prepare(d):
    baseline=audit.audit(d);rows=[]
    for t in d['events']:
        k=t['event_key'];sources={s['source_id']:s for s in t['detail_sources']}
        bodies={i:recover(s) for i,s in sources.items()}
        # Group exact same-source text, retain every original role and reference.
        # No role precedence, deletion, claim promotion or cross-source merging.
        groups={}
        for arm in ('A','C'):
            for i,e in enumerate(t['writer_inputs'][arm][0]['evidence']):
                need(e['event_key']==k and e['source_id'] in bodies,'Foreign evidence')
                key=(e['source_id'],e['text'])
                groups.setdefault(key,[]).append({'arm':arm,'index':i,'role':e['evidence_type']})
        items=[]
        for (sid,text),refs in groups.items():
            body=bodies[sid];pos=locate(body,text);roles=sorted({r['role'] for r in refs})
            result=expand(body,*pos) if pos else {'status':'ambiguous_position','candidate':None}
            items.append({'source_id':sid,'body_sha256':sources[sid]['body_sha256'],
                          'original_sha256':sha(text.encode()),'original_offsets':pos,
                          'original_characters':len(text),'references':refs,'roles':roles,
                          'role_review_required':len(roles)>1,'identity_review_required':True,**result})
        rows.append({'event_key':k,'article_id':t['article_id'],'source_count':len(bodies),
                     'article_plan':t['article_plan'],'claims':t['claims'],'prior_flags':t['prior_flags'],
                     'groups':items,'publication_authorized':False})
    return {'version':VERSION,'input_sha256':audit.PIN,'events':rows,'api_requests':0,
            'writer_executed':False,'publication_authorized':False,'semantic_scope_reviewed':False}

def public(d):
    rows=[]
    for t in d['events']:
        groups=t['groups'];c=[g for g in groups if g['candidate']]
        rows.append({'event_key':t['event_key'],'sources_recovered':t['source_count'],'groups':len(groups),
                     'original_references':sum(len(g['references']) for g in groups),
                     'role_conflicts':sum(g['role_review_required'] for g in groups),
                     'statuses':dict(Counter(g['status'] for g in groups)),
                     'source_edge_uncertain':sum(g['candidate']['source_edge_uncertain'] for g in c),
                     'terminal_boundary_detected':sum(g['candidate']['terminal_boundary_detected'] for g in c),
                     'original_characters':sum(g['original_characters'] for g in c),
                     'candidate_characters':sum(len(g['candidate']['text']) for g in c),
                     'groups_metadata':[{**{k:v for k,v in g.items() if k!='candidate'},
                                         'candidate':{k:v for k,v in g['candidate'].items() if k!='text'} if g['candidate'] else None} for g in groups]})
    return {'version':VERSION,'complete':True,'input_sha256':audit.PIN,'max_candidate_characters':MAX_CHARS,
            'events':rows,'summary':{k:sum(r[k] for r in rows) for k in ('sources_recovered','groups','original_references','role_conflicts','source_edge_uncertain','terminal_boundary_detected','original_characters','candidate_characters')},
            'api_requests':0,'writer_executed':False,'publication_authorized':False,
            'limitations':['Recovered archived source snapshot, not necessarily full publisher article.',
            'Punctuation boundaries are heuristic; source edges and semantic scope remain uncertain.',
            'Candidates retain original references but do not authorize role changes, deduplication or expansion.',
            'No writing quality or independent truth claim.']}

class Tests(unittest.TestCase):
    def fixture(self):
        body='A'*160+'B'*60+'C'*40
        return {'characters':len(body),'body_sha256':sha(body.encode()),'spans':[{'span_id':str(i+1),'text':body[n:n+220],'text_sha256':sha(body[n:n+220].encode())} for i,n in enumerate(range(0,len(body),160))]},body
    def test_recover(self):
        s,b=self.fixture();self.assertEqual(recover(s),b)
    def test_overlap(self):
        s,b=self.fixture();q=s['spans'][1];q['text']='X'+q['text'][1:];q['text_sha256']=sha(q['text'].encode())
        with self.assertRaises(ValueError):recover(s)
    def test_body_hash(self):
        s,b=self.fixture();s['body_sha256']='wrong'
        with self.assertRaises(ValueError):recover(s)
    def test_ambiguous(self):self.assertIsNone(locate('abc abc','abc'))
    def test_cjk(self):
        b='第一句。第二句完整。第三句。';p=locate(b,'二句');r=expand(b,*p)['candidate'];self.assertEqual(r['text'],'第二句完整。');self.assertFalse(r['writer_evidence_authorized'])
    def test_english(self):
        b='First sentence. Dr. Smith spoke today. Next.';r=expand(b,*locate(b,'Smith'))['candidate'];self.assertEqual(r['text'],'Dr. Smith spoke today.')
    def test_edge(self):self.assertTrue(expand('truncated text',0,5)['candidate']['source_edge_uncertain'])
    def test_cap(self):self.assertEqual(expand('a'*801,10,20)['status'],'over_cap')
    def test_contains(self):
        b='One. Two words. Three.';p=locate(b,'words. Th');r=expand(b,*p)['candidate'];self.assertIn('words. Th',r['text'])
    def test_missing(self):
        with self.assertRaises(ValueError):locate('one','two')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input');p.add_argument('--private-output');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            raw=Path(a.input).read_bytes();need(sha(raw)==audit.PIN,'Pinned archive hash mismatch')
            d=prepare(json.loads(raw));r=public(d)
            Path(a.private_output).write_text(json.dumps(d,ensure_ascii=False,sort_keys=True),encoding='utf-8')
            Path('writer-context-candidate-report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(r['summary']))
        except Exception as e:
            print('Context candidate preparation failed:',type(e).__name__);raise SystemExit(1)
