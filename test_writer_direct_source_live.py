"""V58.4.3: bounded, human-scoped matched diagnostic; never publishes."""
import argparse
import json
import os
import secrets
import time
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

import edit_news_v2 as engine
import test_writer_ab_comparison as ab
import test_writer_actual_writing as writer
import test_writer_direct_source_preparation as prep

VERSION = "58.4.3"
MODEL = ab.MODEL
LIMIT = 12
EVENTS = ["N01", "N02", "N03", "N05"]
ARMS = ("A_proxy", "D_star")
PINS = {
    "manifest.json": "7d31b9ef838738c9ae45b376cca2a95eacf712b12cf5f6b12d0c78a1f4ad8c06",
    "candidate-plan.json": "d882828881705222acfe72c86304b6b360508e17437b69f810fb66f114187818",
    "fresh-acquisition.json": "82e71aa13c47467cad6afc5c38f0284bdc4817156f341e3c4db0c2e1c3c24076",
    "editorial-plan.json": "96ed1d0c6156d527d0b941c9dcea594ec29b5596be627559c4affc3a66b501af",
}
need, sha = prep.need, prep.sha
PROMPT = engine.writer_prompt(True, "56.5.3") + """
candidate_roles 是實驗性的原文用途提示，不是核實結論。core_candidate、detail_candidate、reader_candidate 仍需按原文判斷；context_candidate、limitation_candidate 不可單獨建立當前核心事實。source_candidate 是相同範圍內的原文，需自行判斷閱讀價值及限制。若角色重疊，保留限制及歸因，不把上下文當成獨立證據。不輸出實驗組別，只依相同寫作要求產生草稿。"""
USAGE = {"promptTokenCount", "candidatesTokenCount", "totalTokenCount",
         "thoughtsTokenCount", "cachedContentTokenCount"}

def load_cases(acquisition, plan):
    data = {}
    for name, pin in PINS.items():
        path = Path(plan) if name == "editorial-plan.json" else Path(acquisition)/name
        raw = path.read_bytes()
        need(sha(raw) == pin, "Pinned input mismatch: " + name)
        data[name] = json.loads(raw)
    manifest, candidates, actual, reviewed = (data[k] for k in PINS)
    need(manifest["run_id"] == reviewed["source_acquisition_run"] == "50294449039"
         and manifest["acquisition_complete"] is True, "Wrong collection")
    for name in ("candidate-plan.json", "fresh-acquisition.json"):
        need(manifest["files"][name]["sha256"] == PINS[name], "Manifest pin mismatch")
    need(candidates["snapshot_sha256"] == actual["snapshot_sha256"] == reviewed["snapshot_sha256"]
         and actual["candidate_plan_sha256"] == PINS["candidate-plan.json"], "Snapshot mismatch")
    need(actual["metrics"]["acquisition_complete"] is True
         and actual["metrics"]["gemini_api_requests"] == 0
         and actual["metrics"]["publication_authorized"] is False, "Acquisition state")
    need(reviewed["publication_authorized"] is False and reviewed["source_evidence_authorized"] is False
         and reviewed["approved_for_live_execution"] is False, "Unexpected plan authority")
    need(reviewed["budget"]["total_max"] == LIMIT and reviewed["budget"]["shared_collection_gemini"] == 0, "Budget")
    need([g["group_id"] for g in candidates["groups"]] == [f"N{i:02d}" for i in range(1,13)]
         and [c["id"] for c in reviewed["cases"]] == EVENTS, "Frozen order")
    need([x[0] for x in reviewed["dispositions"]] == [g["group_id"] for g in candidates["groups"]], "Disposition census")
    rows = {r["candidate_id"]: r for r in actual["rows"]}
    members = [m for g in candidates["groups"] for m in g["members"]]
    need(len(rows) == len(actual["rows"]) == len(members) == 28
         and set(rows) == {m["candidate_id"] for m in members}, "Candidate census")
    need(all(rows[m["candidate_id"]]["article"] == m["article"] for m in members), "Candidate metadata drift")
    cases = []
    for c in reviewed["cases"]:
        event, sid = c["id"], c["source"]
        need(sid == event+"-S1", "Not frozen anchor")
        r = rows[sid]
        need(r["group_id"] == event and r["status"] == "article"
             and not r["at_extractor_cap"] and not r["possible_truncation_hold"]
             and not r["historical_exact_match_signals"], "Anchor held")
        text = r["text"]
        need(sha(text.encode()) == r["text_sha256"] == c["body_sha256"]
             and len(text) == r["characters"], "Body hash")
        paragraphs = [p for p in text.splitlines() if p.strip()]
        need(len(paragraphs) == c["paragraph_count"], "Paragraph census")
        included = c["include"]
        excluded = [i for x in c["exclude"] for i in x["ids"]]
        need(included == sorted(set(included)) and sorted(included+excluded) == list(range(1,len(paragraphs)+1)), "Scope census")
        def uid(i): return f"{sid}-P{i}"
        allowed = set(included)
        need(set(c["core"]) <= allowed and bool(c["core"]), "Core scope")
        deps = sorted({(uid(i),uid(j)) for d in c["deps"] for i in d["if_any"] for j in d["retain"] if i != j})
        need(all(i in allowed for d in c["deps"] for i in d["if_any"]+d["retain"]), "Dependency scope")
        hypotheses = c["hypotheses"]
        need([h["id"] for h in hypotheses] == [f"C{i}" for i in range(1,7)]
             and [h["kind"] for h in hypotheses] == ["core","detail","detail","diagnostic","diagnostic","diagnostic"], "Hypothesis census")
        article = r["article"]
        source = {"source_id":sid,"publisher":article["source"]+(" (Reuters)" if event == "N02" else ""),
                  "title":article["title"],"url":r["resolved_url"] or article["url"],
                  "published_at":article["published_at"]}
        task = {"event":event,"title":article["title"],"sources":[source],
                "units":[{"unit_id":uid(i),"source_id":sid,"text":paragraphs[i-1]} for i in included],
                "claims":[{"id":h["id"],"text":h["claim"]} for h in hypotheses]}
        scope = dict.fromkeys((u["unit_id"] for u in task["units"]), "candidate_in_scope")
        cases.append({"task":task,"scope":scope,"deps":deps,"anchors":[[uid(i) for i in c["core"]]],
                      "candidate_claims":["C1","C2","C3"],"excluded":excluded})
    return cases

def projection(c, answer):
    return prep.project(c["task"], c["scope"], c["deps"], answer, c["candidate_claims"], c["anchors"])

def execute(cases, request, save, attempts):
    rows, states = [], {c["task"]["event"]:{"status":"not_started"} for c in cases}
    stop, strikes = "complete", 0
    def call(event, stage, payload, evaluator, extra=None):
        nonlocal stop, strikes
        if len(rows)>=LIMIT or attempts()>=LIMIT:
            stop="request_ceiling"; return None
        row={"event":event,"stage":stage,"model":MODEL,"payload_sha256":sha(payload),
             "payload_bytes":len(payload)}
        if extra: row.update(extra)
        start=time.monotonic()
        try:
            response=request(MODEL,payload,event+"_"+stage)
            row["response"]=response
            row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in USAGE and type(v) is int}
            row.update(evaluator(response))
            strikes=0
        except HTTPError as e:
            row.update(outcome="http",status=e.code)
            if e.code==503:
                strikes+=1
                if strikes>=2: stop="two_consecutive_503"
            else: stop="http_"+str(e.code)
        except (URLError,TimeoutError):
            row["outcome"]="transport_failure"; stop="transport_failure"
        except Exception as e:
            row.update(outcome="local_error",error_type=type(e).__name__);stop="local_error"
        finally:
            row["seconds"]=round(time.monotonic()-start,2)
            rows.append(row);save(rows,states,stop)
        return row
    for i,c in enumerate(cases):
        t=c["task"];event=t["event"]
        if stop!="complete":break
        states[event]={"status":"research_started"}
        research=call(event,"A_research",ab.payload(t,"A"),lambda r:ab.evaluate(r,t,"A"))
        if not research or research["outcome"]!="accepted":
            states[event]={"status":"held","reason":"research_failed"}
            save(rows,states,stop);continue
        mapped=projection(c,research["validated"])
        states[event]={"status":"projected","projection":mapped}
        if mapped["held"]:
            states[event].update(status="held",reason=mapped["hold_reason"])
            save(rows,states,stop);continue
        save(rows,states,stop)
        # Same writer prompt/settings for both; order alternated in frozen order.
        for arm in (ARMS if i%2==0 else ARMS[::-1]):
            if stop!="complete":break
            view=mapped["views"][arm]
            r=call(event,arm,writer.payload(PROMPT,mapped["views"],arm),
                   lambda response:writer.evaluate(response,event),
                   {"input_units":len(view["evidence"]),"input_characters":sum(len(u["text"]) for u in view["evidence"])})
            if not r or r["outcome"]!="accepted":
                states[event].update(status="held",reason="writer_failed_"+arm)
                break
        else:
            states[event]["status"]="matched_structural"
        if states[event]["status"]=="projected":
            states[event].update(status="held",reason="stopped_before_pair_complete")
        save(rows,states,stop)
    return rows,states,stop

def persist(out,rows,states,stop,attempts,order):
    common={"version":VERSION,"model":MODEL,"input_pins":PINS,"request_ceiling":LIMIT,
            "attempts":attempts,"stop":stop,"publication_authorized":False,
            "source_evidence_authorized":False,"human_scope_core":True,
            "semantic_evaluation_complete":False}
    engine.atomic_json(out/"paired-live-review.json",{**common,"rows":rows,"states":states})
    pairs,key=writer.blind_pairs([dict(r,arm=r["stage"]) for r in rows if r["stage"] in ARMS],EVENTS,order)
    engine.atomic_json(out/"reader-draft-pairs.json",{"version":VERSION,"pairs":pairs,"publication_authorized":False})
    engine.atomic_json(out/"reader-label-key.json",{"version":VERSION,"mapping":key})
    engine.atomic_json(out/"paired-summary.json",{**common,"matched_pairs":sum(p["matched"] for p in pairs),
        "cases":{e:{k:v for k,v in s.items() if k in ("status","reason")} for e,s in states.items()},
        "rows":[{k:r[k] for k in ("event","stage","outcome","status","seconds","usage","input_units","input_characters","payload_bytes") if k in r} for r in rows],
        "missing_usage_rows":sum("totalTokenCount" not in r.get("usage",{}) for r in rows)})

def run(args,cases):
    need(args.free_tier_confirmed,"Free tier confirmation required")
    key=os.environ.get("GEMINI_API_KEY");need(bool(key),"Missing key")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    engine.CACHE=out/"budget";engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,"Existing attempts")
    engine.BUDGET[MODEL]=LIMIT
    # Public Actions logs must not contain provider error bodies or source text.
    engine.log_error=lambda model,e,stage,size,started,key: print(
        json.dumps({"model":model,"stage":stage,"http":e.code,"bytes":size}),flush=True)
    order={e:list(ARMS if secrets.randbelow(2)==0 else ARMS[::-1]) for e in EVENTS}
    def save(rows,states,stop):persist(out,rows,states,stop,dict(engine.ATTEMPTS),order)
    save([],{e:{"status":"not_started"} for e in EVENTS},"started")
    rows,states,stop=execute(cases,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,states,stop)
    print("Paired diagnostic:",len(rows),"observations; stop:",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def fixture(self,event="N01"):
        t={"event":event,"title":"event","sources":[{"source_id":"S1","publisher":"publisher","title":"title","url":"https://example.invalid","published_at":"2026-12-18"}],
           "units":[{"unit_id":f"S1-P{i}","source_id":"S1","text":f"paragraph {i}"} for i in range(1,5)],
           "claims":[{"id":f"C{i}","text":"hypothesis"} for i in range(1,7)]}
        v={"event":event,"reader":[{"unit_id":"S1-P1","scope":"same_event","qualifications":[],"reason":"reader"}],
           "claims":[{"claim_id":f"C{i}","support":"full" if i in (1,4) else "none","unit_ids":["S1-P1"] if i==1 else ["S1-P4"] if i==4 else [],
                     "limit_ids":[],"context_ids":[],"qualifications":[],"needs_full_source":False,"reason":"test"} for i in range(1,7)]}
        return {"task":t,"scope":dict.fromkeys([u["unit_id"] for u in t["units"]],"candidate_in_scope"),
                "deps":[("S1-P1","S1-P2")],"anchors":[["S1-P1"]],"candidate_claims":["C1","C2","C3"]},v
    def response(self,v,finish="STOP"):
        return {"candidates":[{"finishReason":finish,"content":{"parts":[{"text":json.dumps(v)}]}}]}
    def draft(self,e):
        return {"stories":[{"id":e,"title":"title","summary":"summary","full_story":"story","importance":"","watch":[],"relevance_days":1}]}
    def test_projection(self):
        c,v=self.fixture();m=projection(c,v)
        self.assertFalse(m["held"]);self.assertEqual([u["unit_id"] for u in m["views"]["A_proxy"]["evidence"]],["S1-P1","S1-P2"])
        self.assertEqual(len(m["views"]["D_star"]["evidence"]),4)
        self.assertNotIn("claims",m["views"]["A_proxy"])
    def test_core(self):
        c,v=self.fixture();v["claims"][0]["unit_ids"]=["S1-P3"]
        self.assertTrue(projection(c,v)["held"])
    def test_outside(self):
        c,v=self.fixture();v["reader"][0]["unit_id"]="S1-P99"
        self.assertTrue(projection(c,v)["held"])
    def test_same_writer(self):
        c,v=self.fixture();views=projection(c,v)["views"]
        a,d=[json.loads(writer.payload(PROMPT,views,x)) for x in ARMS]
        self.assertEqual(a["generationConfig"],d["generationConfig"])
        self.assertEqual(a["contents"][0]["parts"][0]["text"].split("\n資料：\n")[0],d["contents"][0]["parts"][0]["text"].split("\n資料：\n")[0])
    def test_budget_and_order(self):
        cs=[self.fixture(e)[0] for e in EVENTS];calls=[]
        def req(m,p,n):
            calls.append(n);e=n.split("_")[0]
            return self.response(self.fixture(e)[1] if n.endswith("research") else self.draft(e))
        rows,states,stop=execute(cs,req,lambda *a:None,lambda:len(calls))
        self.assertEqual(len(calls),12);self.assertEqual(stop,"complete")
        self.assertEqual([r["stage"] for r in rows[:6]],["A_research","A_proxy","D_star","A_research","D_star","A_proxy"])
        self.assertTrue(all(s["status"]=="matched_structural" for s in states.values()))
    def test_invalid_no_pair(self):
        c,v=self.fixture();rows,states,stop=execute([c],lambda *a:self.response(v,"MAX_TOKENS"),lambda *a:None,lambda:0)
        self.assertEqual(len(rows),1);self.assertEqual(states["N01"]["status"],"held")
    def test_quota_stop(self):
        def req(*a):raise HTTPError("https://example.invalid",429,"fixture",{},None)
        rows,states,stop=execute([self.fixture()[0]],req,lambda *a:None,lambda:0)
        self.assertEqual(len(rows),1);self.assertEqual(stop,"http_429")
    def test_503_stop(self):
        def req(*a):raise HTTPError("https://example.invalid",503,"fixture",{},None)
        rows,states,stop=execute([self.fixture(e)[0] for e in EVENTS],req,lambda *a:None,lambda:0)
        self.assertEqual(len(rows),2);self.assertEqual(stop,"two_consecutive_503")
    def test_ceiling(self):
        rows,states,stop=execute([self.fixture()[0]],lambda *a:self.fail("request"),lambda *a:None,lambda:12)
        self.assertFalse(rows);self.assertEqual(stop,"request_ceiling")
    def test_private_blind_and_safe_summary(self):
        c,v=self.fixture()
        rows=[{"event":"N01","stage":arm,"outcome":"accepted","draft":{"title":"PRIVATE_SENTINEL"}} for arm in ARMS]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);order={e:list(ARMS) for e in EVENTS}
            persist(out,rows,{"N01":{"status":"matched_structural","projection":projection(c,v)}},"complete",{MODEL:2},order)
            safe=(out/"paired-summary.json").read_text()
            blind=json.loads((out/"reader-draft-pairs.json").read_text())
            self.assertNotIn("PRIVATE_SENTINEL",safe)
            self.assertNotIn("projection",safe)
            self.assertTrue(blind["pairs"][0]["matched"])
            self.assertNotIn("arm",blind["pairs"][0]["drafts"][0])
            self.assertIn("PRIVATE_SENTINEL",(out/"paired-live-review.json").read_text())
    def test_writer_fail_no_partner(self):
        c,v=self.fixture();calls=[]
        def req(*a):
            calls.append(a);return self.response(v) if len(calls)==1 else self.response({}, "MAX_TOKENS")
        rows,states,stop=execute([c],req,lambda *a:None,lambda:len(calls))
        self.assertEqual(len(calls),2);self.assertEqual(states["N01"]["status"],"held")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--acquisition");p.add_argument("--plan");p.add_argument("--output");p.add_argument("--free-tier-confirmed",action="store_true");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:
            cases=load_cases(args.acquisition,args.plan)
            if args.preflight:
                print("Pinned four scoped inputs:",[len(c["task"]["units"]) for c in cases],flush=True)
            else:run(args,cases)
        except SystemExit:raise
        except Exception as exc:
            print("Paired pilot failed:",type(exc).__name__,flush=True);raise SystemExit(1)
