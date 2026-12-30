"""V60.10 two fixed public robots.txt observations; never fetch listing/article.
Same response bytes to both bounded parsers; no adoption or content authorization.
"""
import argparse
from collections import Counter
from dataclasses import asdict
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
import test_specialist_discovery as legacy
import test_robots_admission_audit as audit

VERSION="60.10"
ROUTES=(
    ("vogue_fashion","https://www.vogue.com/robots.txt","https://www.vogue.com/fashion"),
    ("fashionlaw_fashion","https://www.thefashionlaw.com/robots.txt","https://www.thefashionlaw.com/retail/fashion-and-luxury/"),
)
RECORDS={"user-agent","allow","disallow","crawl-delay"}
MAX_PROJECTION_RECORDS=512
MAX_PROJECTION_BYTES=65536
FLAGS={"source_ready":0,"listing_requests":0,"article_requests":0,"media_requests":0,"model_calls":0,
       "listing_authorized":False,"publication_authorized":False,"rank_authorized":False,"registry_adopted":False}

def digest(raw):return hashlib.sha256(raw).hexdigest()
def dispositions(raw,target):
    return dict(zip(("legacy","candidate","shadow"),map(asdict,audit.audit(raw,target))))
def projection(raw,target,actual):
    """Retain only recognized policy records, not full response, comments or unrelated records.
    Replay is explicitly checked; no claim of original byte equivalence.
    """
    try:text=legacy.decode(raw)
    except (legacy.Hold,UnicodeError):
        return dict(projection_status="encoding_or_size_unconfirmed",records=None,replay_equal=False)
    if legacy.DIRECTIVE.search(text):
        return dict(projection_status="publisher_directive_present",records=None,replay_equal=False)
    if re.search(r"<(?:html|!doctype)",text,re.I):
        return dict(projection_status="non_robots_response",records=None,replay_equal=False)
    records=[]
    for line in text.splitlines():
        line=line.partition("#")[0].strip()
        if not line:continue
        key,sep,_=line.partition(":")
        if (sep and key.strip().lower() in RECORDS) or (not sep and re.match(r"(?i)^(?:user-agent|allow|disallow)\b",line)):
            records.append(line)
    projected=("\n".join(records)+"\n").encode("utf-8")
    if len(records)>MAX_PROJECTION_RECORDS or len(projected)>MAX_PROJECTION_BYTES:
        return dict(projection_status="projection_budget",records=None,replay_equal=False)
    replay=dispositions(projected,target)
    return dict(projection_status="replay_equal" if replay==actual else "replay_differs",
        records=records,projection_sha256=digest(projected),replay_equal=replay==actual,projection_dispositions=replay)
def applicable_census(raw,target):
    try:
        rules,groups=audit.parse(raw,target,False)
        return dict(status="candidate_group_parsed",selected_groups=groups,applicable_rules=len(rules),
            percent_patterns=sum("%" in v for _,v in rules),non_ascii_patterns=sum(not v.isascii() for _,v in rules),
            non_slash_patterns=sum(not v.startswith("/") for _,v in rules))
    except audit.Uncertain as e:return dict(status="held",reason=str(e))
def compare(raw,target):
    decisions=dispositions(raw,target)
    p=projection(raw,target,decisions)
    return dict(response_bytes=len(raw),response_sha256=digest(raw),dispositions=decisions,
        applicable_rule_census=applicable_census(raw,target),**p)
def observe(get,now,run,head):
    started=now();reports=[];private=[]
    for rid,robots,target in ROUTES:
        r=dict(route_id=rid,requests=1,status="transport_held")
        e=dict(route_id=rid,robots_endpoint=robots,target_endpoint=target)
        try:
            raw=get(robots) # exactly one request per fixed robots URL, no derived target fetch
            detail=compare(raw,target);e.update(detail)
            d=detail["dispositions"]
            r.update(status="compared",response_bytes=detail["response_bytes"],
                legacy=d["legacy"]["status"],legacy_reason=d["legacy"]["reason"],
                candidate=d["candidate"]["status"],candidate_reason=d["candidate"]["reason"],
                shadow=d["shadow"]["status"],shadow_reason=d["shadow"]["reason"],
                projection_status=detail["projection_status"],projection_replay_equal=detail["replay_equal"])
            r["changed"]=r["legacy"]!=r["shadow"]
        except HTTPError as exc:
            r.update(http_status=exc.code,reason="robots_not_found_existing_policy_no_comparison" if exc.code==404 else "robots_http_unconfirmed")
        except (URLError,TimeoutError,OSError):r.update(reason="network_failure")
        except legacy.Hold as exc:r.update(reason=str(exc))
        except (ValueError,UnicodeError,RecursionError):r.update(reason="comparison_unconfirmed")
        private.append(e);reports.append(r)
    s=dict(version=VERSION,run_id=run,head_sha=head,started_at_utc=started.isoformat(),finished_at_utc=now().isoformat(),
           crawler_identity=legacy.AGENT,routes=reports,requests=sum(r["requests"] for r in reports),
           compared=sum(r["status"]=="compared" for r in reports),
           shadow_transitions=dict(Counter(r["legacy"]+" -> "+r["shadow"] for r in reports if r["status"]=="compared")),**FLAGS)
    legacy.require(s["requests"]==2,"request_census")
    return s,private
def write(out,s,rows):
    out.mkdir(mode=0o700)
    files={"summary.json":legacy.json_bytes(s),"private-policy-evidence.json":legacy.json_bytes(rows)}
    files["manifest.json"]=legacy.json_bytes(dict(version=VERSION,run_id=s["run_id"],head_sha=s["head_sha"],
        files={k:dict(bytes=len(b),sha256=digest(b)) for k,b in files.items()}))
    for n,b in files.items():
        with (out/n).open("xb") as f:f.write(b)
def verify(out):
    m=json.loads((out/"manifest.json").read_bytes())
    legacy.require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-policy-evidence.json"},"manifest")
    for n,c in m["files"].items():
        b=(out/n).read_bytes();legacy.require(c==dict(bytes=len(b),sha256=digest(b)),"manifest_hash")
    s=json.loads((out/"summary.json").read_bytes());rows=json.loads((out/"private-policy-evidence.json").read_bytes())
    legacy.require(s["version"]==VERSION and (s["run_id"],s["head_sha"])==(m["run_id"],m["head_sha"]) and s["requests"]==2 and s["crawler_identity"]==legacy.AGENT,"binding")
    legacy.require(all(s[k]==v for k,v in FLAGS.items()) and len(rows)==len(s["routes"])==len(ROUTES),"no_promotion")
    count=0;transitions=Counter()
    for (rid,robots,target),r,e in zip(ROUTES,s["routes"],rows):
        legacy.require(r["route_id"]==e["route_id"]==rid and e["robots_endpoint"]==robots and e["target_endpoint"]==target and r["requests"]==1,"route_binding")
        if r["status"]=="compared":
            count+=1
            d=e["dispositions"]
            legacy.require(r["response_bytes"]==e["response_bytes"] and 0<=e["response_bytes"]<=legacy.MAX_BYTES and bool(re.fullmatch(r"[0-9a-f]{64}",e["response_sha256"])),"response_binding")
            for k in ("legacy","candidate","shadow"):
                x=d[k]
                legacy.require(x["status"] in ("allowed","disallowed","held") and r[k]==x["status"] and r[k+"_reason"]==x["reason"] and x["source_ready"] is False and x["publication_authorized"] is False,"decision_binding")
            legacy.require(not(d["legacy"]["status"]=="disallowed" and d["shadow"]["status"]=="allowed"),"legacy_denial")
            legacy.require(r["projection_status"]==e["projection_status"] and r["projection_replay_equal"]==e["replay_equal"] and r["changed"]==(r["legacy"]!=r["shadow"]),"projection_binding")
            if e["records"] is not None:
                b=("\n".join(e["records"])+"\n").encode("utf-8")
                replay=dispositions(b,target)
                legacy.require(len(e["records"])<=MAX_PROJECTION_RECORDS and len(b)<=MAX_PROJECTION_BYTES and digest(b)==e["projection_sha256"] and replay==e["projection_dispositions"] and (replay==d)==e["replay_equal"],"projection_replay")
            else:legacy.require(e["replay_equal"] is False,"no_projection")
            transitions[r["legacy"]+" -> "+r["shadow"]]+=1
        else:legacy.require(r["status"]=="transport_held" and "dispositions" not in e,"no_comparison")
    legacy.require(s["compared"]==count and s["shadow_transitions"]==dict(transitions),"comparison_census")
    return s
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);p.add_argument("--reservation",type=Path,required=True);a=p.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    legacy.require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and a.reservation.read_text()==run+"\n" and not a.output.exists(),"dispatch_binding")
    s,rows=observe(legacy.fetch,lambda:dt.datetime.now(legacy.UTC),run,head)
    os.umask(0o077);write(a.output,s,rows);verify(a.output);print(legacy.json_bytes(s).decode(),end="")
if __name__=="__main__":main()
