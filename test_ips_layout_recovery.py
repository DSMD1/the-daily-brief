"""V59.6.1j: recover only two frozen IPS extraction failures."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import urllib.error

from test_gdelt_discovery_pilot import UTC,FeedError,check_dispatch,json_bytes
from test_newsroom_source_preparation import target_url,ROBOTS,robot_rules,assess,fetch,failure
from test_source_portfolio_pilot import write_outputs

VERSION='59.6.1j'
PARENT_HASH='8945559278f4a75f1ce1e9133ed23495409c9487e50bcf2a85a70691943bbf96'
PARENT_RUN='51829003348'
PARENT_HEAD='4138a8b6e3edd27e993e8c65ff309be720a5a405'
IDS=(('I3',3),('I7',7))

def freeze(raw):
    if hashlib.sha256(raw).hexdigest()!=PARENT_HASH:raise FeedError('parent_hash_mismatch')
    d=json.loads(raw)
    if d['version']!='59.6.1i' or d['run_id']!=PARENT_RUN or d['head_sha']!=PARENT_HEAD or len(d['cases'])!=3:
        raise FeedError('parent_identity_mismatch')
    out=[]
    for sid,pos in IDS:
        rows=[x for x in d['cases'] if x['id']==sid and x['channel']=='ips_general' and x['position']==pos]
        if len(rows)!=1:raise FeedError('frozen_case_missing')
        r=rows[0]
        if r['status']!='held' or r['reason']!='scoped_article_body_missing' or r['original_packet_ready']:
            raise FeedError('parent_failure_mismatch')
        spec={k:r[k] for k in ('id','channel','position','family','topic_hint','link','date')}
        spec['target']=target_url(r['link'],'ips_general')
        if not spec['target'].startswith('https://www.ipsnews.net/'):raise FeedError('robots_host_mismatch')
        out.append(spec)
    return out

def observe(specs,get,now,run,head):
    start=now();rules=None;status='unavailable_or_unconfirmed';attempts=1
    url=ROBOTS['ips_general']
    try:
        raw,_=get(url);robot_rules(raw,url);rules=raw;status='parsed'
    except urllib.error.HTTPError as e:
        if e.code==404:rules=b'';status='not_found'
        else:status='http_error'
    except (FeedError,UnicodeError,TimeoutError,OSError,urllib.error.URLError):pass
    cases=[]
    for spec in specs:
        r={k:spec[k] for k in ('id','channel','position','family','topic_hint','link','date')}
        r.update(original_packet_ready=False,preparation_candidate=False,attempted=False)
        if rules is None or not robot_rules(rules,spec['target']):
            r.update(status='held',reason='robots_unavailable_or_disallowed')
        else:
            attempts+=1;r['attempted']=True
            try:
                raw,headers=get(spec['target']);r['response_bytes']=len(raw)
                r.update(assess(spec,raw,headers,ips_layout=True))
            except (FeedError,TimeoutError,OSError,urllib.error.URLError) as e:r.update(failure(e))
        cases.append(r)
    private=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT_RUN,parent_sha256=PARENT_HASH,
                 observed_at=start.isoformat(),finished_at=now().isoformat(),requests_attempted=attempts,
                 source_requests_attempted=sum(x['attempted'] for x in cases),robots_status=status,
                 selected=len(cases),model_calls=0,source_ready_packets=0,publication_authorized=False,
                 preparation_candidates=sum(x['preparation_candidate'] for x in cases),
                 cases=cases,counts=dict(Counter(x['status'] for x in cases)))
    summary={k:v for k,v in private.items() if k!='cases'}
    summary['cases']=[{k:v for k,v in x.items() if k not in ('link','date','position')} for x in cases]
    assert attempts<=3 and len(cases)==2
    return private,summary

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test',action='store_true');ap.add_argument('--input',type=Path)
    ap.add_argument('--output',type=Path);ap.add_argument('--reservation',type=Path)
    a=ap.parse_args()
    if a.self_test:
        import unittest
        suite=unittest.defaultTestLoader.loadTestsFromName('test_ips_layout_recovery_cases')
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
        return
    if not all((a.input,a.output,a.reservation)):ap.error('missing arguments')
    run,head=check_dispatch(os.environ,a.reservation.read_text())
    specs=freeze(a.input.read_bytes())
    if a.output.exists():raise SystemExit('existing output')
    os.umask(0o077)
    private,summary=observe(specs,fetch,lambda:dt.datetime.now(UTC),run,head)
    write_outputs(a.output,private,summary,version=VERSION)
    print(json_bytes(summary).decode(),end='')

if __name__=='__main__':main()
