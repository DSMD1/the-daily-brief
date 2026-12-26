"""V59.6.2: one unchanged D/Qwen direct-source U1 Writer, private held evaluation."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import test_source_readiness_pilot as source
import test_editorial_evidence_bridge as bridge
import test_writer_fresh_direct_writing as fresh
import test_writer_cloudflare_context_pair as adapter
import test_writer_cloudflare_context_resume as compat
import test_writer_real_event_batch_live as budget_model
from test_integrated_preview_live_writer import validate_budget

VERSION='59.6.2'
EVENT='U1'
TITLE='Joint statement on the holiday ceasefires in Ukraine: 24 December 2026'
LINK='https://www.gov.uk/government/news/joint-statement-on-the-holiday-ceasefires-in-ukraine-24-december-2026'
TARGET=LINK.replace('www.gov.uk/','www.gov.uk/api/content/')
DATE='2026-12-24'
BODY='c7c4d0a22ea316f75b243e8471bfe92eb82d86e5e3f8b24bf42d65502bb83c57'
RESERVE=5000
PINS={'test_source_readiness_pilot.py':'0e9a9efd01da1e4fdbbb992e472fa52c5b01bb1e',
 'test_editorial_evidence_bridge.py':'990a53fed2a8da399db6af171d665f0051ba3bc6',
 'test_writer_single_event_contract.py':'db10ad18bced69cfb702ae575708e03804c24eb9',
 'test_writer_fresh_direct_writing.py':'16784e7f19b8a17b50088211c83ce5ffa11da10b',
 'test_writer_cloudflare_context_pair.py':'c872e1521c450fdcaf14b3b0ba52b9a5690473a9',
 'test_writer_cloudflare_context_resume.py':'dbfc3894cdc58731a6abbfeca7377ced25f52b19',
 'test_writer_real_event_batch_live.py':'0213fb98caf03e363d27f74b786654d35dd5e121',
 'test_writer_direct_source_preparation.py':'4c1fbf7038881fda8834a3684bb0f7fba4ff3a33',
 'test_writer_direct_source_live.py':'58a8d54c064b1aeb705a0ef681ce01b9414313db',
 'test_gdelt_discovery_pilot.py':'65f6ce0e1d9acede440e054557670125bc6c4f9b',
 'test_integrated_preview_live_writer.py':'ce04dec0aea2ded382e9320420a1533a1ee7d069'}
SHA=lambda b:hashlib.sha256(b).hexdigest()
NEED=adapter.need
ATTRIBUTION='Contains public sector information from GOV.UK (Prime Minister’s Office, 24 December 2026), licensed under the Open Government Licence v3.0 where applicable.'
LICENCE='https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'

def pin_code(root):
    for p,expected in PINS.items():
        data=(root/p).read_bytes()
        NEED(hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==expected,'Reviewed code drift: '+p)

def reference(raw):
    r=bridge.load_exact(raw)
    u=next(x for x in r['cases'] if x['id']==EVENT)
    NEED(u['reference_ready'] and not u['writer_ready'] and len(u['facts'])==3 and all(a['source_url']==LINK for a in u['facts']),'Frozen reference scope')
    return u

def bind(raw,headers):
    observation=source.assess({'channel':'uk_press','title':TITLE,'date':DATE,'link':LINK},raw,headers)
    NEED(observation['text_sha256']==BODY and observation['paragraphs']==6 and observation['characters']==1111,'Frozen original body changed')
    doc=adapter.contract.strict_json(raw.decode('utf-8-sig'))
    p=source.ScopedHTML(False);p.feed(doc['details']['body']);p.close()
    rows=[x for x in p.rows() if len(x)>=15 and not re.match(r'^(完|Ends|發稿時間|Issued at|新聞公報|Back to top)',x,re.I)]
    NEED(SHA('\n'.join(rows).encode())==BODY,'Exact scoped prose replay')
    sid=EVENT+'-S1'
    view=fresh.make_view({'event':EVENT,'title':TITLE,'sources':[{'source_id':sid,'publisher':'Prime Minister’s Office, No 10 (GOV.UK)','title':TITLE,'published_at':DATE,'url':LINK}],
       'units':[{'source_id':sid,'unit_id':f'{sid}-P{i}','text':v} for i,v in enumerate(rows,1)]})
    b=adapter.from_original('baseline',adapter.contract.build(EVENT,'D_star',view))
    NEED(len(b.payload)<=12000 and b==adapter.from_original(b.arm,b.original),'Bound baseline request')
    return b

def execute(get,request,save,budget):
    NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,'Free planning allowance')
    state={'source_requests':1,'model_attempts_reserved':0,'status':'source_reserved','binding':None,'row':None,'remaining_planning_estimate':budget}
    save(state)
    try:
        raw,headers=get(TARGET); b=bind(raw,headers)
    except (ValueError,KeyError,TypeError,UnicodeError,source.FeedError,HTTPError,URLError,TimeoutError,OSError):
        state['status']='held_source';save(state);return state
    state.update(binding=adapter.row_metadata(b),model_attempts_reserved=1,status='attempt_reserved')
    save(state)
    row={'outcome':'attempt_reserved'};usage={};start=time.monotonic()
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row['outcome']='response_bound'
        else:
            row.update(raw_response_base64=base64.b64encode(raw).decode('ascii'),raw_response_sha256=SHA(raw))
            response=adapter.contract.strict_json(raw.decode('utf-8'));usage=compat.response_usage(response);row['usage']=usage
            row.update(compat.assess(b,response,b.binding_id))
    except HTTPError as e:row.update(outcome='http_error',http_status=e.code)
    except (URLError,TimeoutError,OSError):row['outcome']='transport_failure'
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):row['outcome']='invalid_response'
    except Exception:row['outcome']='local_error'
    debit=budget_model.debit_for(usage)
    row.update(seconds=round(time.monotonic()-start,3),planning_debit=debit)
    state.update(row=row,remaining_planning_estimate=None if debit is None else max(0,budget-debit),status=row['outcome'] if row['outcome']!='structurally_accepted' else 'usage_unverified' if debit is None else 'usage_above_reserve' if debit>RESERVE else 'held_for_semantic_review')
    save(state);return state

def summary(state,rid,head,budget):
    return {**{k:v for k,v in state.items() if k!='row'},'row':compat.public_row(state['row']) if state['row'] else None,
        'version':VERSION,'run_id':rid,'head_sha':head,'event':EVENT,'source_url':LINK,'source_date':DATE,'body_sha256':BODY,
        'reference_sha256':bridge.PARENT_HASH,'source_attribution':ATTRIBUTION,'licence_url':LICENCE,
        'scope':'one transient official body, published OGL notice, no independent joint-author rights clearance',
        'raw_source_archived':False,'model':adapter.MODEL,'provider':adapter.PROVIDER,'initial_confirmed_planning_budget':budget,
        'reserve_neurons':RESERVE,'billing_verified':False,'semantic_evaluation_complete':False,'publication_authorized':False,
        'rank_authorized':False,'production_changed':False,'reviewer_requests':0}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--self-test',action='store_true');ap.add_argument('--confirmed',action='store_true');ap.add_argument('--available-neurons');ap.add_argument('--reference',type=Path);ap.add_argument('--reservation',type=Path);ap.add_argument('--output',type=Path);a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.confirmed,'Owner confirmation required');rid,head=source.check_dispatch(os.environ,a.reservation.read_text());budget=validate_budget(a.available_neurons)
    pin_code(Path(__file__).resolve().parent);reference(a.reference.read_bytes())
    account,token=os.getenv('CLOUDFLARE_ACCOUNT_ID',''),os.getenv('CLOUDFLARE_API_TOKEN','');NEED(re.fullmatch(r'[0-9a-fA-F]{32}',account) and bool(token),'Missing Workers AI credentials')
    a.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        s=summary(state,rid,head,budget)
        private={'summary':s,'row':state['row']}
        files={'writer-summary.json':s,'writer-private.json':private}
        for n,v in files.items():adapter.atomic(a.output/n,v)
        manifest={'version':VERSION,'run_id':rid,'head_sha':head,'publication_authorized':False,'files':{n:{'sha256':SHA((a.output/n).read_bytes()),'bytes':(a.output/n).stat().st_size} for n in files}}
        adapter.atomic(a.output/'manifest.json',manifest)
    end=execute(source.fetch,lambda b:adapter.request_once(b,account,token),save,budget)
    print('Writer attempts reserved:',end['model_attempts_reserved'],'status:',end['status'],flush=True)
    if end['status']!='held_for_semantic_review':raise SystemExit(1)

class Tests(unittest.TestCase):
    def fake(self):
        rows=['Synthetic fixture '+str(i)+'x'*160 for i in range(6)];rows[-1]+='y'*(1111-sum(map(len,rows)))
        return rows,json.dumps({'base_path':LINK.split('www.gov.uk')[1],'title':TITLE,'first_published_at':DATE,'details':{'body':''.join('<p>'+r+'</p>' for r in rows)}}).encode()
    def test_pins(self):pin_code(Path(__file__).resolve().parent)
    def test_source_drift_no_model(self):
        calls=[];s=execute(lambda _: (b'{}',{}),lambda _:calls.append(1),lambda _:None,5000);self.assertEqual((s['status'],calls),('held_source',[]))
    def test_exact_binding_and_one_call(self):
        rows,raw=self.fake();calls=[];snapshots=[]
        with patch(__name__+'.BODY',SHA('\n'.join(rows).encode())):
            b=bind(raw,{})
            self.assertEqual(b.arm,'baseline');self.assertNotIn('critical_anchors',b.payload.decode());self.assertNotIn('qualifier',b.payload.decode())
            s=execute(lambda _: (raw,{}),lambda b:(calls.append(b) or b'{}'),lambda s:snapshots.append(s['status']),5000)
            self.assertEqual(calls,[b]);self.assertEqual(s['model_attempts_reserved'],1);self.assertIn('attempt_reserved',snapshots)
            self.assertNotIn('raw_response_base64',summary(s,'1','a'*40,5000)['row'])
    def test_native_held(self):
        rows,raw=self.fake();draft={'title':'測試標題','summary':'測試摘要。','full_story':'測試內容。','importance':'測試分析。','watch':['後續測試'],'relevance_days':1}
        response={'model':adapter.MODEL,'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps(draft)}}],'usage':{'prompt_tokens':1000,'completion_tokens':500,'neurons':700}}
        with patch(__name__+'.BODY',SHA('\n'.join(rows).encode())):
            s=execute(lambda _: (raw,{}),lambda _: json.dumps(response).encode(),lambda _:None,5000)
        self.assertEqual(s['status'],'held_for_semantic_review')
        self.assertFalse(s['row']['publication_authorized'])
        self.assertEqual(s['model_attempts_reserved'],1)
        self.assertNotIn('draft',summary(s,'1','a'*40,5000)['row'])
    def test_header_hold(self):
        rows,raw=self.fake()
        with patch(__name__+'.BODY',SHA('\n'.join(rows).encode())):
            with self.assertRaises(source.FeedError):bind(raw,{'X-Robots-Tag':'noai'})
    def test_budget_hold(self):
        with self.assertRaises(ValueError):execute(None,None,None,4999)

if __name__=='__main__':main()
