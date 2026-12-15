"""V58.2.4 offline evidence audit. Diagnostic only; no scope authorization."""
import argparse, json, hashlib, unittest
from pathlib import Path
from collections import Counter
import test_writer_paired as paired

VERSION='58.2.4'
PIN='f498a308a9e2f25020fb1e9c6174acd790f1edb41047e1a3a82b90eed37512be'
need=paired.need
sha=paired.sha
canonical=paired.canonical

def boundary_hint(text):
    # Punctuation and word-fragment heuristics, not semantic completeness.
    x=text.strip()
    return {'terminal_punctuation':bool(x and x[-1] in '.!?。！？；;'),
            'lowercase_ascii_start':bool(x and 'a'<=x[0]<='z')}

def compare(a,b):
    if a==b:return 'exact'
    if a in b:return 'contained_in_shared'
    if b in a:return 'extends_shared'
    return 'distinct_or_partial_overlap'

def audit_event(t):
    k=t['event_key'];a=t['writer_inputs']['A'][0];c=t['writer_inputs']['C'][0]
    need(a['id']==c['id']==k,'Wrong event')
    need({i:v for i,v in a.items() if i!='evidence'}=={i:v for i,v in c.items() if i!='evidence'},'Changed shared input')
    shared=a['evidence'];extra=c['evidence'][len(shared):]
    need(c['evidence'][:len(shared)]==shared and len(extra)==len(t['selected_details']),'Changed shared evidence')
    candidates={}
    for s in t['detail_sources']:
        need(s['event_key']==k,'Wrong candidate owner')
        for q in s['spans']:
            key=(s['source_id'],q['span_id'])
            need(key not in candidates and q['writer_evidence_authorized'] is False and sha(q['text'].encode())==q['text_sha256'],'Invalid span')
            candidates[key]=q
    need(len(t['selection']['selections'])==len(extra),'Selection mismatch')
    details=[]
    for s,e,r in zip(t['selected_details'],extra,t['selection']['selections']):
        key=(s['source_id'],s['span_id']);q=candidates[key]
        need(key==(r['source_id'],r['span_id']) and s['event_key']==e['event_key']==k and e['source_id']==key[0] and e['evidence_type']=='detail' and s['text']==e['text']==q['text'],'Detail mismatch')
        matches=[{'shared_index':i,'role':x['evidence_type'],'relation':compare(e['text'],x['text'])}
                 for i,x in enumerate(shared) if x['source_id']==e['source_id'] and compare(e['text'],x['text'])!='distinct_or_partial_overlap']
        exact=[x for x in matches if x['relation']=='exact']
        details.append({'source_id':key[0],'span_id':key[1],'text_sha256':q['text_sha256'],
                        'matches':matches,'exact_shared_duplicate':bool(exact),
                        'role_review_required':any(x['role']!='detail' for x in exact),
                        'boundary_hint':boundary_hint(q['text'])})
    shared_pairs=[]
    for i,x in enumerate(shared):
        for j,y in enumerate(shared[:i]):
            if x['source_id']==y['source_id'] and x['text']==y['text']:
                shared_pairs.append({'first':j,'second':i,'roles':[y['evidence_type'],x['evidence_type']]})
    # Frozen-case editorial review observations are distinct from automated findings.
    # A scope risk flag is not proof of contamination; missing flag is not clearance.
    flags=t['prior_flags']
    return {'event_key':k,'shared_count':len(shared),'core_count':sum(x['evidence_type']=='current_event' for x in shared),
            'prior_flags':flags,'shared_exact_pairs':shared_pairs,'selected':details,
            'shared_boundary_hints':[{'index':i,'role':e['evidence_type'],**boundary_hint(e['text'])} for i,e in enumerate(shared)],
            'identity_review_required':True,'publication_authorized':False}

def audit(d):
    need(d['version']=='58.2.3' and d['paired_run_id']==49491107085 and d['unique_drafts']==11 and d['publication_authorized'] is False,'Wrong archive')
    need(tuple(t['event_key'] for t in d['events'])==paired.prep.CASES,'Wrong sample')
    rows=[audit_event(t) for t in d['events']]
    details=[s for r in rows for s in r['selected']]
    need(len(details)==29,'Selection census mismatch')
    return {'version':VERSION,'complete':True,'archive_sha256':PIN,'events':rows,
            'summary':{'events':len(rows),'selected_spans':len(details),
                       'exact_shared_duplicates':sum(s['exact_shared_duplicate'] for s in details),
                       'role_review_candidates':sum(s['role_review_required'] for s in details),
                       'selected_without_terminal_punctuation':sum(not s['boundary_hint']['terminal_punctuation'] for s in details),
                       'shared_exact_pairs':sum(len(r['shared_exact_pairs']) for r in rows)},
            'api_requests':0,'evidence_modified':False,'writer_executed':False,'publication_authorized':False,
            'limitations':['Exact same-source matches only; partial overlaps and cross-source equivalence are not classified as duplicates.',
                           'Boundary hints are punctuation heuristics, not sentence or semantic validation.',
                           'No automatic role reassignment, scope clearance, deletion, expansion or editorial acceptance.']}

class Tests(unittest.TestCase):
    def test_exact(self):self.assertEqual(compare('a','a'),'exact')
    def test_containment(self):self.assertEqual(compare('a','ab'),'contained_in_shared')
    def test_extension(self):self.assertEqual(compare('ab','a'),'extends_shared')
    def test_partial(self):self.assertEqual(compare('abc','bcd'),'distinct_or_partial_overlap')
    def test_boundary(self):
        self.assertEqual(boundary_hint('fragment'),{'terminal_punctuation':False,'lowercase_ascii_start':True})
        self.assertTrue(boundary_hint('完整句子。')['terminal_punctuation'])
    def test_boundary_not_scope(self):
        self.assertTrue(boundary_hint('Different event.')['terminal_punctuation'])
    def test_bad_archive(self):
        with self.assertRaises((ValueError,KeyError)):audit({'version':'wrong'})
    def test_changed_shared(self):
        t={'event_key':'E1','writer_inputs':{'A':[{'id':'E1','evidence':[{'text':'a'}]}],'C':[{'id':'E1','evidence':[{'text':'b'}]}]},'selected_details':[]}
        with self.assertRaises(ValueError):audit_event(t)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--input');a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        try:
            raw=Path(a.input).read_bytes();need(sha(raw)==PIN,'Pinned archive hash mismatch')
            result=audit(json.loads(raw))
            Path('writer-evidence-refinement-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
            print(json.dumps(result['summary']))
        except Exception as e:
            print('Offline audit failed:',type(e).__name__)
            raise SystemExit(1)
