"""V58.5.2, frozen fresh D-only pilot. Two requests maximum, both provenance gates pass first."""
import argparse
import json
import os
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_writer_heldout_multisource as held
import test_writer_single_event_contract as contract
import test_writer_direct_source_preparation as prep
import test_writer_fresh_fidelity_acquisition as fresh

VERSION = "58.5.2"
EVENTS = ["M04", "M06"]
ARM = "D_star"
MODEL = held.MODEL
LIMIT = 2
PINS = {
    "manifest.json": "1aaf6afe4397d841943df9f93248a6c63d2978445a1476f9a86becec24996db9",
    "candidate-plan.json": "2d68751b8e6e7254f2664180134f87c47dda2cfdde8f78faf2865ea354bed29a",
    "fresh-acquisition.json": "a5be5c052d20e1760a42a3bf8148d664c55641c088846b9945128e3d0851998f",
    "editorial-reference.json": "9d9e18fdea936170b3a61c34a4d65afa4276b932b39b429e57cdcf5361cd844a",
}
need, sha, engine = held.need, held.sha, held.engine

def make_view(task):
    return {"id": task["event"], "original_event": task["title"], "sources": task["sources"],
            "evidence": [{**{k: u[k] for k in ("unit_id","source_id","text")},
                          "candidate_roles": ["source_candidate"], "qualifications": []} for u in task["units"]],
            "editorial_cautions": list(prep.CAUTIONS)}

def load_cases(folder, reference):
    files = {}
    for n, pin in PINS.items():
        raw = (Path(reference) if n=="editorial-reference.json" else Path(folder)/n).read_bytes()
        need(sha(raw)==pin, "Pinned file mismatch")
        files[n] = json.loads(raw)
    m,p,a,r = (files[n] for n in PINS)
    need(m["run_id"]==r["source_run"]=="51058723821" and m["acquisition_complete"] is True, "Collection identity")
    need(r["manifest_sha256"]==PINS["manifest.json"] and r["candidate_plan_sha256"]==PINS["candidate-plan.json"] and
         r["acquisition_sha256"]==PINS["fresh-acquisition.json"], "Reference binding")
    need(all(m["files"][n]["sha256"]==PINS[n] for n in ("candidate-plan.json","fresh-acquisition.json")) and
         p["snapshot_sha256"]==a["snapshot_sha256"] and a["candidate_plan_sha256"]==PINS["candidate-plan.json"],"Snapshot binding")
    need(all(x["publication_authorized"] is False for x in (m,p,a["metrics"],r)) and
         a["metrics"]["gemini_api_requests"]==0 and a["metrics"]["acquisition_complete"] is True and
         r["model_requests_authorized"] is False and r["final_provenance_verified"] is False, "Authority")
    need([c["event"] for c in r["cases"]]==EVENTS and [c["stratum"] for c in r["cases"]]==list(fresh.STRATA),"Case order")
    members=[(g["group_id"],x["candidate_id"],x["article"]) for g in p["groups"] for x in g["members"]]
    need(len(members)==20 and members==[(x["group_id"],x["candidate_id"],x["article"]) for x in a["rows"]],"Candidate census")
    screen=fresh.pair_screen(p["groups"],a["rows"])
    need(screen==a["metrics"]["fixed_pair_screens"],"Screen replay")
    need([x["group_id"] for x in r["screen_reviews"]]==[x["group_id"] for x in screen if x["screen"]=="pending_review"],"Review census")
    rows={x["candidate_id"]:x for x in a["rows"]}
    out=[]
    for c,count in zip(r["cases"],(30,27)):
        e=c["event"]
        need(list(c["sources"])==[e+"-S1",e+"-S2"],"Fixed pair")
        need(any(x["group_id"]==e and x["screen"]=="pending_review" for x in screen),"Screen hold")
        task={"event":e,"title":c["title"],"sources":[],"units":[]}
        checks=[]
        for sid,s in c["sources"].items():
            row=rows[sid]; art=row["article"];body=row["text"]
            need(row["status"]=="article" and not row["possible_truncation_hold"] and
                 not row["historical_exact_match_signals"] and sha(body.encode())==s["body_sha256"]==row["text_sha256"] and
                 len(body)==row["characters"],"Body integrity")
            paras=body.splitlines();inc=s["include"];exc=[int(k) for k in s["exclusions"]]
            need(len(paras)==s["count"] and inc==sorted(set(inc)) and
                 sorted(inc+exc)==list(range(1,len(paras)+1)), "Scope census")
            need(held.ex.allowed(row["resolved_url"]) and held.multi.outlet(row["resolved_url"])==held.multi.outlet(art["url"]),
                 "Outlet")
            task["sources"].append({"source_id":sid,"publisher":art["source"],"title":art["title"],
                                    "published_at":art["published_at"],"url":row["resolved_url"]})
            task["units"].extend({"unit_id":f"{sid}-P{i}","source_id":sid,"text":paras[i-1]} for i in inc)
            checks.append({"id":sid,"article":art,"url":row["resolved_url"],"sha":s["body_sha256"],"expected_byline":None})
        need(len(task["units"])==count and len({held.multi.outlet(x["url"]) for x in task["sources"]})==2,"Scope count")
        ids={u["unit_id"] for u in task["units"]}
        need(len(c["reader_questions"])==3 and len(c["reference"])==6 and
             all(x["refs"] and set(x["refs"])<=ids for x in c["reference"]),"Reference scope")
        view=make_view(task)
        out.append({"task":task,"checks":checks,"view":view})
    return out

def gate_pass(cases, gate):
    if [c["task"]["event"] for c in cases]!=EVENTS or gate.get("eligible")!=EVENTS: return False
    rows=gate.get("rows",[])
    if [r.get("source_id") for r in rows]!=[s["id"] for c in cases for s in c["checks"]]: return False
    if not all(r.get("status")=="pass" and r.get("body_hash_match") is True and r.get("bylines") for r in rows):return False
    return all(not ({n.casefold() for n in rows[i]["bylines"]}&{n.casefold() for n in rows[i+1]["bylines"]})
               for i in (0,2))

def execute(cases, gate, request, save, attempts):
    states={e:"not_started" for e in EVENTS}
    rows=[]; stop="complete";strikes=0
    if not gate_pass(cases,gate):
        states={e:"held_provenance" for e in EVENTS}
        save(rows,states,"held_provenance")
        return rows,states,"held_provenance"
    for c in cases:
        if stop!="complete":break
        if attempts()>=LIMIT or len(rows)>=LIMIT:stop="request_ceiling";break
        e=c["task"]["event"];b=contract.build(e,ARM,c["view"])
        row={"event":e,"stage":ARM,"model":MODEL,"binding_id":b.binding_id,
             "payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload),
             "input_units":len(c["view"]["evidence"])}
        before=attempts();start=time.monotonic()
        try:
            response=request(MODEL,b.payload,e+"_D_star")
            row["response"]=response
            row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in held.live.USAGE and type(v) is int}
            row.update(contract.evaluate(b,response,b.binding_id));strikes=0
        except HTTPError as err:
            row.update(outcome="http",status=err.code)
            if err.code==503:
                strikes+=1
                if strikes>=2:stop="two_consecutive_503"
            else:stop="http_"+str(err.code)
        except (URLError,TimeoutError):row["outcome"]="transport_failure";stop="transport_failure"
        except Exception as err:row.update(outcome="local_error",error_type=type(err).__name__);stop="local_error"
        finally:
            row["seconds"]=round(time.monotonic()-start,2);row["request_attempts"]=attempts()-before
            states[e]=row["outcome"];rows.append(row);save(rows,states,stop)
    save(rows,states,stop)
    return rows,states,stop

def run(args,cases):
    need(args.free_tier_confirmed,"Explicit free-tier confirmation required")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    def write(name,data):engine.atomic_json(out/name,data)
    gate={"rows":[],"http_calls":0,"eligible":[]}
    def save_gate(rows,calls,eligible):
        gate.update(rows=list(rows),http_calls=calls,eligible=list(eligible))
        write("provenance.json",gate)
        write("fresh-writer-summary.json",{"version":VERSION,"stage":"provenance","eligible":eligible,
                                        "http_calls":calls,"gemini_api_requests":0,"publication_authorized":False})
    save_gate([],0,[])
    held.provenance(cases,save_gate)
    engine.CACHE=out/"budget";engine.load_budget()
    need(sum(engine.ATTEMPTS.values())==0,"Existing request attempts")
    engine.BUDGET[MODEL]=LIMIT
    engine.log_error=lambda m,e,s,b,t,k:print(json.dumps({"model":m,"stage":s,"http":e.code,"bytes":b}),flush=True)
    write("writer-inputs.json",{"version":VERSION,"views":[c["view"] for c in cases],"publication_authorized":False})
    def save(rows,states,stop):
        common={"version":VERSION,"source_run":"51058723821","input_pins":PINS,"model":MODEL,
                "request_ceiling":LIMIT,"attempts":dict(engine.ATTEMPTS),"eligible":gate["eligible"],
                "provenance_http_calls":gate["http_calls"],"stop":stop,"states":states,
                "semantic_evaluation_complete":False,"publication_authorized":False,"fidelity_executed":False}
        write("fresh-writer-review.json",{**common,"rows":rows})
        write("writer-original-drafts.json",{"version":VERSION,"drafts":[{"event":r["event"],"draft":r["draft"],
              "draft_sha256":sha(contract.canonical(r["draft"]))} for r in rows if r["outcome"]=="structurally_accepted"],
              "publication_authorized":False})
        write("fresh-writer-summary.json",{**common,"gemini_api_requests":sum(engine.ATTEMPTS.values()),
              "provenance":[{"source_id":r["source_id"],"status":r["status"],"body_hash_match":r["body_hash_match"],
                             "named_byline_count":len(r["bylines"])} for r in gate["rows"]],
              "rows":[{k:r[k] for k in ("event","stage","outcome","status","seconds","usage","input_units",
                                      "payload_bytes","request_attempts") if k in r} for r in rows],
              "baseline_drafts":sum(r["outcome"]=="structurally_accepted" for r in rows)})
    key=os.environ.get("GEMINI_API_KEY")
    if gate_pass(cases,gate):need(bool(key),"Missing key")
    rows,states,stop=execute(cases,gate,lambda m,p,s:engine.request_model(m,p,key,s),save,lambda:sum(engine.ATTEMPTS.values()))
    if (engine.CACHE/"recovery-budget.json").exists():
        write("recovery-budget.json",json.loads((engine.CACHE/"recovery-budget.json").read_text()))
    print("Fresh D Writer:",gate["eligible"],"attempts",sum(engine.ATTEMPTS.values()),"stop",stop,flush=True)
    if stop not in ("complete","held_provenance"):raise SystemExit(1)

class Tests(unittest.TestCase):
    def fixture(self):
        cs=[];rows=[]
        for e in EVENTS:
            v=contract.Tests().view(e)
            checks=[{"id":e+"-S1"},{"id":e+"-S2"}]
            cs.append({"task":{"event":e},"view":v,"checks":checks})
            rows.extend({"source_id":s["id"],"status":"pass","body_hash_match":True,"bylines":[f"Name {i}"]} for i,s in enumerate(checks))
        return cs,{"eligible":list(EVENTS),"rows":rows}
    def call(self,cs,g,response=None,start=0):
        attempts=start;requests=[];saves=[]
        def req(*a):
            nonlocal attempts
            attempts+=1;requests.append(a)
            if isinstance(response,Exception):raise response
            return response or contract.Tests().response()
        result=execute(cs,g,req,lambda *x:saves.append(x),lambda:attempts)
        return result,requests
    def test_eligible(self):
        c,g=self.fixture();self.assertTrue(gate_pass(c,g))
    def test_both_required(self):
        c,g=self.fixture();g["eligible"]=["M04"];r,req=self.call(c,g);self.assertEqual(r[2],"held_provenance");self.assertEqual(req,[])
    def test_hash_drift(self):
        c,g=self.fixture();g["rows"][1]["body_hash_match"]=False;self.assertEqual(self.call(c,g)[1],[])
    def test_missing_author(self):
        c,g=self.fixture();g["rows"][3]["bylines"]=[];self.assertEqual(self.call(c,g)[1],[])
    def test_shared_author(self):
        c,g=self.fixture();g["rows"][1]["bylines"]=g["rows"][0]["bylines"];self.assertEqual(self.call(c,g)[1],[])
    def test_missing_source(self):
        c,g=self.fixture();g["rows"].pop();self.assertEqual(self.call(c,g)[1],[])
    def test_two_requests(self):
        c,g=self.fixture();r,q=self.call(c,g);self.assertEqual(len(q),2);self.assertEqual([x["event"] for x in r[0]],EVENTS);self.assertTrue(all(x["outcome"]=="structurally_accepted" for x in r[0]))
    def test_invalid_no_retry(self):
        c,g=self.fixture();r,q=self.call(c,g,contract.Tests().response(finish="MAX_TOKENS"));self.assertEqual(len(q),2);self.assertTrue(all(x["outcome"]=="invalid_response" for x in r[0]))
    def test_503(self):
        c,g=self.fixture();r,q=self.call(c,g,HTTPError("https://example.invalid",503,"",{},None));self.assertEqual(len(q),2);self.assertEqual(r[2],"two_consecutive_503")
    def test_429(self):
        c,g=self.fixture();r,q=self.call(c,g,HTTPError("https://example.invalid",429,"",{},None));self.assertEqual(len(q),1);self.assertEqual(r[2],"http_429")
    def test_transport(self):
        c,g=self.fixture();r,q=self.call(c,g,URLError("timeout"));self.assertEqual(len(q),1);self.assertEqual(r[2],"transport_failure")
    def test_budget(self):
        c,g=self.fixture();r,q=self.call(c,g,start=2);self.assertEqual(q,[]);self.assertEqual(r[2],"request_ceiling")
    def test_private_reference_not_view(self):
        t={"event":"X","title":"Harbor","sources":[],"units":[{"unit_id":"X-S1-P1","source_id":"X-S1","text":"Opened Monday","private_tag":"SECRET"}],"reference":["GOLD"],"reader_questions":["GOLD"]}
        v=make_view(t);self.assertNotIn("GOLD",json.dumps(v));self.assertNotIn("SECRET",json.dumps(v));self.assertEqual(v["editorial_cautions"],prep.CAUTIONS)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--free-tier-confirmed",action="store_true")
    for n in ("acquisition","reference","output"):p.add_argument("--"+n)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        cs=load_cases(a.acquisition,a.reference)
        if a.preflight:
            for c in cs:contract.build(c["task"]["event"],ARM,c["view"])
            print("Two pinned D views, 30/27 units; provenance pending; zero API.")
        else:run(a,cs)
