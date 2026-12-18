"""V58.4.3 Recovery: post-hoc diagnostic, seven new Writer calls maximum."""
import argparse
import copy
import json
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
import test_writer_direct_source_live as live

VERSION="58.4.3-recovery"
MODEL=live.MODEL
LIMIT=7
ORIGINAL_ATTEMPTS=5
EVENTS=live.EVENTS
ARMS=live.ARMS
engine, writer, ab = live.engine, live.writer, live.ab
need, sha = live.need, live.sha
PINS={
    "recovery-plan.json":"264964308b83e6491dc0bc53795f9091ca9e070a7fde212b9b7e7545dbdbffad",
    "manifest.json":"1674a390bf877e00b2da54e1ed5985a908259bd6664368a6c027d0ff6b3c1d3c",
    "paired-live-review.json":"6486d5b52c01addd6c610aacc02488a13cb4add46ed5ad1e6cb1502b392c1531",
    "recovery-budget.json":"9bf0fc93aeec73757d433d4a0ada4d9991a4c9763bffc2783f355a11a0f4ee37",
}
def pinned(path,name):
    raw=Path(path).read_bytes()
    need(sha(raw)==PINS[name],"Pinned input mismatch: "+name)
    return json.loads(raw)

def id_only_diagnostic(row):
    need(row["event"]=="N01" and row["stage"]=="A_proxy" and row["outcome"]=="invalid_response","Wrong repair target")
    replay=writer.evaluate(row["response"],"N01")
    need(replay["outcome"]=="invalid_response" and replay["decoded"]==row["decoded"],"Writer replay mismatch")
    original=row["decoded"]
    need(set(original)=={"stories"} and len(original["stories"])==1 and original["stories"][0]["id"]=="1","Not the pinned ID-only case")
    corrected=copy.deepcopy(original)
    corrected["stories"][0]["id"]="N01"
    draft=writer.validate(corrected,"N01")
    # Original result stays invalid. Only this explicitly identified, unblinded diagnostic copy may be compared.
    return {"original_outcome":"invalid_response","correction":{"field":"stories[0].id","from":"1","to":"N01"},
            "draft":draft,"blind":False,"publication_authorized":False}

def load_recovery(acquisition,plan,original,recovery_plan):
    cases=live.load_cases(acquisition,plan)
    original=Path(original)
    p=pinned(recovery_plan,"recovery-plan.json")
    m=pinned(original/"manifest.json","manifest.json")
    d=pinned(original/"paired-live-review.json","paired-live-review.json")
    b=pinned(original/"recovery-budget.json","recovery-budget.json")
    need(m["run_id"]==p["original_run"]=="50306149306" and m["head_sha"]==p["original_head"],"Original run identity")
    need(m["matched_pairs"]==p["original_matched_pairs"]==0 and m["stop"]=="complete","Original result")
    need(m["files"]["paired-live-review.json"]["sha256"]==PINS["paired-live-review.json"]==p["original_live_review_sha256"],"Original evidence pin")
    need(m["files"]["recovery-budget.json"]["sha256"]==PINS["recovery-budget.json"],"Original ledger pin")
    need(d["attempts"]==b["attempts"] and d["attempts"][MODEL]==ORIGINAL_ATTEMPTS and sum(d["attempts"].values())==ORIGINAL_ATTEMPTS,"Original attempts")
    need(d["input_pins"]==live.PINS and d["model"]==MODEL and d["stop"]=="complete","Original input identity")
    need(p["source_plan_sha256"]==live.PINS["editorial-plan.json"] and p["case_order"]==EVENTS and p["scope_unchanged"] is True,"Recovery scope")
    need(p["recovery_max"]==LIMIT and p["original_attempts"]==ORIGINAL_ATTEMPTS and p["original_attempts_including_recovery_ceiling"]==LIMIT+ORIGINAL_ATTEMPTS,"Recovery budget")
    need(p["post_hoc"] is True and p["publication_authorized"] is False,"Recovery authority")
    expected=[("N01","A_research"),("N01","A_proxy"),("N02","A_research"),("N03","A_research"),("N05","A_research")]
    need([(r["event"],r["stage"]) for r in d["rows"]]==expected,"Original stage census")
    need([r["event"] for r in p["core_review"]]==EVENTS,"Core review census")
    result=[]
    for c,review in zip(cases,p["core_review"]):
        t=c["task"]; e=t["event"]
        r=next(r for r in d["rows"] if r["event"]==e and r["stage"]=="A_research")
        need(r["outcome"]=="accepted" and sha(ab.payload(t,"A"))==r["payload_sha256"],"Research request replay")
        check=ab.evaluate(r["response"],t,"A")
        need(check["outcome"]=="accepted" and check["decoded"]==r["decoded"] and check["validated"]==r["validated"],"Research response replay")
        old=live.projection(c,r["validated"])
        need(old==d["states"][e]["projection"],"Original projection replay")
        if e=="N01":
            need(not old["held"],"Original N01 gate")
        else:
            need(old["held"] and old["hold_reason"]=="A_core_links_not_human_reviewed","Original held reason")
        new=copy.deepcopy(c)
        new["anchors"]=[[f"{e}-S1-P{i}" for i in review["support"]]]
        mapped=live.projection(new,r["validated"])
        need(not mapped["held"],"Recovery gate held")
        a,dstar=[mapped["views"][arm]["evidence"] for arm in ARMS]
        ids={u["unit_id"] for u in a}
        need({f"{e}-S1-P{i}" for i in review["required_projected"]}<=ids,"Required projected context absent")
        need(len(a)==review["A_units"] and len(dstar)==review["D_units"],"Reviewed projection census")
        need({u["unit_id"] for u in dstar}=={u["unit_id"] for u in t["units"]},"D scope drift")
        need(ids<={u["unit_id"] for u in dstar},"A scope drift")
        result.append({"event":e,"views":mapped["views"],"lineage":mapped["lineage"],"arms":review["new_writer_arms"]})
    need([c["arms"] for c in result]==[["D_star"],["D_star","A_proxy"],["A_proxy","D_star"],["D_star","A_proxy"]],"Writer schedule mismatch")
    old_writer=d["rows"][1]
    need(sha(writer.payload(live.PROMPT,result[0]["views"],"A_proxy"))==old_writer["payload_sha256"],"Original writer input replay")
    corrected=id_only_diagnostic(old_writer)
    return result,corrected

def execute(cases, request, save, attempts):
    rows=[];states={e:{"status":"not_started"} for e in EVENTS}
    stop="complete";strikes=0
    for c in cases:
        e=c["event"]
        if stop!="complete":break
        states[e]={"status":"writing"}
        for arm in c["arms"]:
            if len(rows)>=LIMIT or attempts()>=LIMIT:
                stop="request_ceiling";states[e]={"status":"held","reason":stop};break
            view=c["views"][arm];payload=writer.payload(live.PROMPT,c["views"],arm)
            row={"event":e,"stage":arm,"model":MODEL,"payload_sha256":sha(payload),"payload_bytes":len(payload),
                 "input_units":len(view["evidence"]),"input_characters":sum(len(u["text"]) for u in view["evidence"])}
            start=time.monotonic()
            try:
                response=request(MODEL,payload,e+"_"+arm)
                row["response"]=response
                row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in live.USAGE and type(v) is int}
                row.update(writer.evaluate(response,e));strikes=0
            except HTTPError as err:
                row.update(outcome="http",status=err.code)
                if err.code==503:
                    strikes+=1
                    if strikes>=2:stop="two_consecutive_503"
                else:stop="http_"+str(err.code)
            except (URLError,TimeoutError):
                row["outcome"]="transport_failure";stop="transport_failure"
            except Exception as err:
                row.update(outcome="local_error",error_type=type(err).__name__);stop="local_error"
            finally:
                row["seconds"]=round(time.monotonic()-start,2)
                rows.append(row)
                if row["outcome"]!="accepted":states[e]={"status":"held","reason":"writer_failed_"+arm}
                save(rows,states,stop)
            if row["outcome"]!="accepted":break
        else:
            states[e]={"status":"unblinded_diagnostic_pair" if e=="N01" else "matched_structural"}
        save(rows,states,stop)
    return rows,states,stop

def persist(out,rows,states,stop,attempts,order,diagnostic):
    pairs,key=writer.blind_pairs([dict(r,arm=r["stage"]) for r in rows if r["event"]!="N01"],EVENTS[1:],order)
    n01=next((r["draft"] for r in rows if r["event"]=="N01" and r["outcome"]=="accepted"),None)
    common={"version":VERSION,"model":MODEL,"original_run_id":"50306149306","original_matched_pairs":0,
            "original_attempts":ORIGINAL_ATTEMPTS,"recovery_attempts":attempts,"cumulative_attempts":ORIGINAL_ATTEMPTS+sum(attempts.values()),
            "recovery_request_ceiling":LIMIT,"cumulative_ceiling":ORIGINAL_ATTEMPTS+LIMIT,"input_pins":PINS,"stop":stop,
            "post_hoc":True,"publication_authorized":False,"source_evidence_authorized":False,"semantic_evaluation_complete":False}
    engine.atomic_json(out/"recovery-live-review.json",{**common,"rows":rows,"states":states})
    engine.atomic_json(out/"reader-draft-pairs.json",{"version":VERSION,"pairs":pairs,"publication_authorized":False,"post_hoc":True})
    engine.atomic_json(out/"reader-label-key.json",{"version":VERSION,"mapping":key})
    engine.atomic_json(out/"n01-unblinded-diagnostic.json",{"version":VERSION,"A_proxy":diagnostic,"D_star":n01,"matched":n01 is not None,"blind":False,"publication_authorized":False})
    engine.atomic_json(out/"recovery-summary.json",{**common,"matched_blind_eligible_pairs":sum(p["matched"] for p in pairs),"n01_unblinded_diagnostic_pair":n01 is not None,
        "cases":states,"rows":[{k:r[k] for k in ("event","stage","outcome","status","seconds","usage","input_units","input_characters","payload_bytes") if k in r} for r in rows],
        "missing_usage_rows":sum("totalTokenCount" not in r.get("usage",{}) for r in rows),
        "recovery_reported_tokens":sum(r.get("usage",{}).get("totalTokenCount",0) for r in rows),"original_reported_tokens":15406})

def run(args,cases,diagnostic):
    need(args.free_tier_confirmed,"Free tier confirmation required")
    key=os.environ.get("GEMINI_API_KEY");need(bool(key),"Missing key")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    engine.CACHE=out/"budget";engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,"Existing recovery attempts")
    engine.BUDGET[MODEL]=LIMIT
    engine.log_error=lambda model,e,stage,size,started,key:print(json.dumps({"model":model,"stage":stage,"http":e.code,"bytes":size}),flush=True)
    order={e:list(ARMS if secrets.randbelow(2)==0 else ARMS[::-1]) for e in EVENTS[1:]}
    engine.atomic_json(out/"recovery-input-views.json",{"version":VERSION,"cases":cases,"publication_authorized":False})
    def save(rows,states,stop):persist(out,rows,states,stop,dict(engine.ATTEMPTS),order,diagnostic)
    save([],{e:{"status":"not_started"} for e in EVENTS},"started")
    rows,states,stop=execute(cases,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,states,stop)
    print("Recovery observations:",len(rows),"cumulative attempts:",ORIGINAL_ATTEMPTS+sum(engine.ATTEMPTS.values()),"stop:",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def cases(self):
        return [{"event":e,"arms":arms,"views":{a:{"id":e,"evidence":[]} for a in ARMS}} for e,arms in zip(EVENTS,[["D_star"],["D_star","A_proxy"],["A_proxy","D_star"],["D_star","A_proxy"]])]
    def response(self,e):
        return live.Tests().response(live.Tests().draft(e))
    def test_schedule(self):
        calls=[]
        def req(m,p,n):calls.append(n);return self.response(n.split("_")[0])
        rows,states,stop=execute(self.cases(),req,lambda *a:None,lambda:len(calls))
        self.assertEqual(calls,["N01_D_star","N02_D_star","N02_A_proxy","N03_A_proxy","N03_D_star","N05_D_star","N05_A_proxy"])
        self.assertEqual(len(rows),7);self.assertEqual(stop,"complete")
        self.assertEqual(states["N01"]["status"],"unblinded_diagnostic_pair")
    def test_ceiling(self):
        rows,states,stop=execute(self.cases(),lambda *a:self.fail("request"),lambda *a:None,lambda:7)
        self.assertEqual(rows,[]);self.assertEqual(stop,"request_ceiling")
    def test_invalid_skips_partner(self):
        calls=[]
        def req(m,p,n):
            calls.append(n);return self.response("wrong" if n=="N02_D_star" else n.split("_")[0])
        rows,states,stop=execute(self.cases(),req,lambda *a:None,lambda:len(calls))
        self.assertNotIn("N02_A_proxy",calls);self.assertEqual(states["N02"]["status"],"held")
    def test_http429_stops(self):
        def req(*a):raise HTTPError("https://example.invalid",429,"fixture",{},None)
        rows,states,stop=execute(self.cases(),req,lambda *a:None,lambda:0)
        self.assertEqual(len(rows),1);self.assertEqual(stop,"http_429")
    def test_503_two_strikes(self):
        def req(*a):raise HTTPError("https://example.invalid",503,"fixture",{},None)
        rows,states,stop=execute(self.cases(),req,lambda *a:None,lambda:0)
        self.assertEqual(len(rows),2);self.assertEqual(stop,"two_consecutive_503")
    def test_id_copy_preserves_original(self):
        response=self.response("1");r={"event":"N01","stage":"A_proxy","response":response,**writer.evaluate(response,"N01")}
        original=copy.deepcopy(r);fixed=id_only_diagnostic(r)
        self.assertEqual(r,original);self.assertEqual(fixed["draft"]["id"],"N01");self.assertFalse(fixed["blind"])
    def test_other_invalid_not_repaired(self):
        response=self.response("2");r={"event":"N01","stage":"A_proxy","response":response,**writer.evaluate(response,"N01")}
        with self.assertRaises(ValueError):id_only_diagnostic(r)
    def test_blinding_and_public_privacy(self):
        rows=[{"event":e,"stage":a,"outcome":"accepted","draft":{"title":"PRIVATE_SENTINEL"}} for e in EVENTS for a in ARMS if (e,a)!=("N01","A_proxy")]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);persist(out,rows,{},"complete",{MODEL:7},{e:list(ARMS) for e in EVENTS[1:]},{"draft":{"title":"N01_PRIVATE"}})
            summary=json.loads((out/"recovery-summary.json").read_text());pairs=json.loads((out/"reader-draft-pairs.json").read_text())
            self.assertEqual(summary["cumulative_attempts"],12);self.assertEqual(summary["matched_blind_eligible_pairs"],3)
            self.assertNotIn("PRIVATE",json.dumps(summary));self.assertNotIn("N01",json.dumps(pairs));self.assertNotIn("arm",pairs["pairs"][0]["drafts"][0])

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    for arg in ("acquisition","plan","original","recovery-plan","output"):p.add_argument("--"+arg)
    p.add_argument("--free-tier-confirmed",action="store_true");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:
            cases,diagnostic=load_recovery(args.acquisition,args.plan,args.original,args.recovery_plan)
            if args.preflight:print("Pinned recovery projections:",[(c["event"],*[len(c["views"][a]["evidence"]) for a in ARMS]) for c in cases],flush=True)
            else:run(args,cases,diagnostic)
        except SystemExit:raise
        except Exception as err:print("Recovery failed:",type(err).__name__,flush=True);raise SystemExit(1)
