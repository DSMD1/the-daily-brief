"""V59.7.9a — three held-out cases, same frozen cohort, source/evidence preflight.
No rediscovery, source-content archive, model calls, or publication authority.
"""
import argparse, datetime as dt, hashlib, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import test_source_department_handoff as base
import test_source_scope_holdout as scope
import test_source_scope_binding as prior
import test_source_readiness_pilot as official
import test_sitemap_source_readiness as newsroom
import test_newsroom_source_preparation as prep
from test_source_portfolio_pilot import write_outputs
from test_gdelt_discovery_pilot import UTC, check_dispatch

VERSION="59.7.9a"
PARENT="52476573127"
PINS={"discovery-private.json":"02998180d947f266157522a2dddb16be97c59864",
      "prospective-selection.json":"a914584cd5bab569db1f0564cbbd5a96ebbae218",
      "editorial-reference.json":"6a66d7337006a4424bb4c1aa4ee46c85bd86ee62"}
IDS=(("M1","hk_isd_zh:11"),("M2","kyiv_independent:9"),("M3","euronews:2"))
CORE=("publication_authorized","rank_authorized","writer_authorized","raw_body_archived","independent_origins_verified")
need=base.require

def verify_pins(root):
    scope.verify_pins(root)
    need(base.blob((root/"test_source_scope_holdout.py").read_bytes())=="040d96cfb7652a21dd866214f07c6302e222accf","scope adapter drift")

def freeze(folder):
    data={}
    for f,h in PINS.items():
        raw=(folder/f).read_bytes();need(base.blob(raw)==h,"frozen input mismatch");data[f]=json.loads(raw)
    c,s,ref=(data[f] for f in PINS)
    need(c["version"]=="59.7.2a" and c["run_id"]==s["parent_run"]==PARENT and c["head_sha"]==s["parent_head"],"cohort identity")
    need(s["version"]==ref["version"]==VERSION and s["parent_cohort_blob"]==PINS["discovery-private.json"] and ref["selection_blob"]==PINS["prospective-selection.json"],"selection/reference identity")
    need(not any(s[k] for k in ("body_reviewed","writer_authorized","rank_authorized","publication_authorized")) and not ref["writer_authorized"] and not ref["publication_authorized"],"authority drift")
    need(s["edition_day"]==ref["edition_day"]=="2026-12-30","edition day drift")
    by={r["candidate_id"]:r for r in c["leads"]}
    need(len(by)==len(c["leads"])==s["cohort_count"]==91,"cohort census")
    need(tuple((r["case"],r["metadata"]["candidate_id"]) for r in s["selected"])==IDS and tuple(r["id"] for r in ref["cases"])==tuple(x[0] for x in IDS),"case drift")
    need(s["other_candidate_ids"]==[k for k in by if k not in dict(IDS).values()],"omitted candidate census")
    cases=[]
    for x,z in zip(s["selected"],ref["cases"]):
        r=x["metadata"];need(r==by[r["candidate_id"]] and not r["original_text_ready"],"metadata drift")
        cases.append(dict(id=x["case"],channel=r["channel"],candidate_id=r["candidate_id"],link=r["link"],
            date=r["declared_date_utc"][:10] if r["channel"]=="hk_isd_zh" else r["declared_date_utc"],
            title=r.get("title",""),reference=(z["paragraphs"],z["characters"],z["sha256"])))
    return cases

def compare(spec,raw,headers):
    ch=spec["channel"]
    if ch=="hk_isd_zh":
        old=official.assess(spec,raw,headers)
        p=official.ScopedHTML(True);p.feed(raw.decode("utf-8-sig"));p.close()
        need(p.body_hits==1 and not p.directive,"scope guard")
        rows=scope.hk_narrative(p.rows(),spec["title"])
    else:
        old=newsroom.inspect(spec,raw,headers)
        ok=old["status"]=="technical_candidate_pending_editorial_review"
        if not ok and not (ch=="kyiv_independent" and old.get("reason")=="ambiguous_body"):
            return dict(status="held",reason=old.get("reason","baseline_gate_not_passed"),baseline_status=old["status"])
        p=prior.ZoneProbe();p.feed(raw.decode("utf-8-sig"));p.close()
        need(not p.directive and not p.access_marker,"scope guard")
        if ch=="kyiv_independent":
            zone,_,_,_=scope.structural_select(p)
        else:
            zones=[z for z,rs in p.pars.items() if rs]
            top=[z for z in zones if p.zones[z]==max(p.zones[t] for t in zones)] if zones else []
            zone=top[0] if len(top)==1 else None
        if zone is None:return dict(status="held",reason="unique_structural_zone_not_established",baseline_status=old["status"])
        rows=p.pars[zone]
    m=prior.metric(rows,spec["reference"])
    return dict(status="exact_desk_scope_observed" if m["exact_desk_match"] else "held",
        reason=None if m["exact_desk_match"] else "desk_narrative_digest_mismatch",
        baseline_status=old["status"],fingerprint=m)

def public(p):
    keys=("id","channel","status","reason","robots_status","page_requests","http_status","baseline_status")
    return {**p,"cases":[{k:r[k] for k in keys if k in r} for r in p["cases"]]}

def observe(cases,get,now,rid,head):
    need(tuple((r["id"],r["candidate_id"]) for r in cases)==IDS,"case identity")
    start=now();out=[]
    for spec in cases:
        ch=spec["channel"]
        r=dict(id=spec["id"],channel=ch,target=spec["link"],candidate_id=spec["candidate_id"],robots_status="unconfirmed",page_requests=0)
        try:
            raw,h=get(base.ROBOTS[ch])
            need(bool(raw.strip()) and not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"robots unconfirmed")
            if not prep.robot_rules(raw,spec["link"],agent=official.AGENT):
                r.update(status="held",reason="robots_disallowed",robots_status="disallowed")
            else:
                r.update(robots_status="allowed",page_requests=1)
                raw,h=get(spec["link"]);r.update(compare(spec,raw,h))
        except base.ERRORS as exc:
            # No exception text or source body in output, only allowlisted status.
            err=base.failure(exc)
            r.update(status=err["status"],reason="source_guard_or_transport_failure")
            if "http_status" in err:r["http_status"]=err["http_status"]
        out.append(r)
    p=dict(version=VERSION,run_id=rid,head_sha=head,parent_run=PARENT,selection_blob=PINS["prospective-selection.json"],
        reference_blob=PINS["editorial-reference.json"],edition_day="2026-12-30",started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
        cohort_count=91,selected_count=3,other_count=88,robots_requests=3,page_requests=sum(r["page_requests"] for r in out),
        exact_scope_matches=sum(r["status"]=="exact_desk_scope_observed" for r in out),model_calls=0,source_ready_packets=0,
        **{k:False for k in CORE},cases=out)
    return p,public(p)

def verify_outputs(folder):
    files={n:(folder/n).read_bytes() for n in ("discovery-private.json","discovery-summary.json")}
    p,s=map(json.loads,files.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],publication_authorized=False,files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()}),"manifest")
    need(s==public(p) and p["version"]==VERSION and p["parent_run"]==PARENT and p["selection_blob"]==PINS["prospective-selection.json"] and p["reference_blob"]==PINS["editorial-reference.json"],"projection")
    need(all(p[k] is False for k in CORE) and p["model_calls"]==p["source_ready_packets"]==0,"authority")
    need(tuple((r["id"],r["candidate_id"]) for r in p["cases"])==IDS and p["robots_requests"]==3 and p["page_requests"]==sum(r["page_requests"] for r in p["cases"])<=3 and all(r["page_requests"] in (0,1) for r in p["cases"]),"request census")
    need((p["cohort_count"],p["selected_count"],p["other_count"])==(91,3,88) and p["exact_scope_matches"]==sum(r["status"]=="exact_desk_scope_observed" for r in p["cases"]),"cohort census")
    need(all(r["fingerprint"]["exact_desk_match"] is True for r in p["cases"] if r["status"]=="exact_desk_scope_observed"),"scope match")
    return p,s

def main():
    a=argparse.ArgumentParser();a.add_argument("--input",type=Path);a.add_argument("--output",type=Path);a.add_argument("--reservation",type=Path);a.add_argument("--verify",type=Path);x=a.parse_args()
    verify_pins(Path(__file__).resolve().parent)
    if x.verify:verify_outputs(x.verify);return
    cases=freeze(x.input)
    if not x.output and not x.reservation:return
    need(x.output is not None and x.reservation is not None,"reservation and output required")
    rid,head=check_dispatch(os.environ,x.reservation.read_text());need(not x.output.exists(),"output exists")
    os.umask(0o077)
    p,s=observe(cases,official.fetch,lambda:dt.datetime.now(UTC),rid,head)
    write_outputs(x.output,p,s,version=VERSION);verify_outputs(x.output);print(json.dumps(s,ensure_ascii=False))

class Tests(unittest.TestCase):
    def cases(self):
        return [dict(id=i,candidate_id=c,channel=c.split(":")[0],link=base.ROBOTS[c.split(":")[0]].replace("robots.txt","test")) for i,c in IDS]
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_mixed_outcomes_no_retry(self):
        calls=[]
        def get(url):
            calls.append(url)
            if url==base.ROBOTS["hk_isd_zh"]:return b"User-agent: *\nDisallow: /\n",{}
            if url in base.ROBOTS.values():return b"User-agent: *\nAllow: /\n",{}
            if "kyivindependent" in url:raise TimeoutError
            return b"fixture",{}
        with patch(__name__+".compare",return_value=dict(status="exact_desk_scope_observed",fingerprint={"exact_desk_match":True})):
            p,s=observe(self.cases(),get,lambda:dt.datetime(2026,12,30,tzinfo=UTC),"1","a"*40)
        self.assertEqual(len(calls),5);self.assertEqual(p["page_requests"],2);self.assertEqual(p["exact_scope_matches"],1)
        self.assertEqual([r["status"] for r in p["cases"]],["held","network_failure","exact_desk_scope_observed"])
        self.assertNotIn("target",s["cases"][0]);self.assertNotIn("fingerprint",s["cases"][2])
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/"out";write_outputs(q,p,s,version=VERSION);self.assertEqual(verify_outputs(q),(p,s))
    def test_no_failed_newsroom_gate_override(self):
        with patch.object(newsroom,"inspect",return_value=dict(status="held",reason="canonical_unconfirmed")):
            self.assertEqual(compare({"channel":"kyiv_independent"},b"",{})["reason"],"canonical_unconfirmed")
if __name__=="__main__":main()
