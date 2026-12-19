"""V58.4.6 frozen multisource A/D pilot. No production use or publication."""
import argparse
import json
import os
import re
import time
import unittest
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch
import extract_article as ex
import edit_news_v2 as engine
import test_writer_direct_source_live as live
import test_writer_direct_source_preparation as prep
import test_writer_single_event_contract as contract
import test_writer_fresh_acquisition as acquisition
import test_writer_multisource_fresh as multi

VERSION="58.4.6"
EVENTS=["M05","M07"]
MODEL=live.MODEL
LIMIT=6
HTTP_LIMIT=32
PINS={
    "manifest.json":"8dcdd399eb1b0a9b834ec96a4fd54264f5787ad816ab7d715f67e7ca4bf83af6",
    "candidate-plan.json":"1392f50d8832868d2ab7a7cb4937660c6c74114eda71adc5b63c7ac79f6c139a",
    "fresh-acquisition.json":"05f8e929df3f6dd6dde885466801520cf600d8594c5cc2fac0febef000a8449f",
    "editorial-plan.json":"c643e282586aaeedff8a89335e2e370935ff977ce43a77ee46dc5653cb2d0739",
}
need,sha=prep.need,prep.sha

def load_cases(folder,plan):
    files={}
    for n,h in PINS.items():
        raw=(Path(plan) if n=="editorial-plan.json" else Path(folder)/n).read_bytes()
        need(sha(raw)==h,"Pinned file mismatch")
        files[n]=json.loads(raw)
    m,p,a,review=(files[n] for n in PINS)
    need(m["run_id"]==review["source_run"]=="50442304207" and m["acquisition_complete"] is True,"Source run")
    need(all(m["files"][n]["sha256"]==PINS[n] for n in ("candidate-plan.json","fresh-acquisition.json")),"Manifest identity")
    need(p["snapshot_sha256"]==a["snapshot_sha256"] and a["candidate_plan_sha256"]==PINS["candidate-plan.json"],"Snapshot identity")
    need(all(x["publication_authorized"] is False for x in (m,review,a["metrics"])) and a["metrics"]["gemini_api_requests"]==0,"Authority")
    members={x["candidate_id"]:x["article"] for g in p["groups"] for x in g["members"]}
    rows={r["candidate_id"]:r for r in a["rows"]}
    need(len(members)==len(rows)==len(a["rows"])==21 and all(rows[k]["article"]==v for k,v in members.items()),"Census")
    need([c["event"] for c in review["cases"]]==EVENTS,"Case order")
    result=[]
    for c in review["cases"]:
        e=c["event"]
        need(list(c["sources"])==[e+"-S1",e+"-S2"],"No replacement")
        task={"event":e,"title":c["title"],"sources":[],"units":[],"claims":[{"id":f"C{i}","text":x} for i,x in enumerate(c["claims"],1)]}
        need(len(task["claims"])==6,"Hypothesis census")
        checks=[]
        for sid,s in c["sources"].items():
            r=rows[sid];art=r["article"];body=r["text"]
            need(r["group_id"]==e and r["status"]=="article" and not r["possible_truncation_hold"] and not r["historical_exact_match_signals"],"Frozen body held")
            need(sha(body.encode())==r["text_sha256"]==s["body_sha256"] and len(body)==r["characters"],"Body integrity")
            paras=body.splitlines();inc=s["include"]
            need(len(paras)==s["count"] and inc==sorted(set(inc)) and set(inc)<=set(range(1,len(paras)+1)),"Scope census")
            need(ex.allowed(r["resolved_url"]) and multi.outlet(r["resolved_url"])==multi.outlet(art["url"]),"Outlet mismatch")
            task["sources"].append({"source_id":sid,"publisher":art["source"],"title":art["title"],"published_at":art["published_at"],"url":r["resolved_url"]})
            task["units"].extend({"unit_id":f"{sid}-P{i}","source_id":sid,"text":paras[i-1]} for i in inc)
            checks.append({"id":sid,"article":art,"url":r["resolved_url"],"sha":s["body_sha256"],"expected_byline":s["expected_byline"]})
        scope=dict.fromkeys((u["unit_id"] for u in task["units"]),"candidate_in_scope")
        need(len({multi.outlet(s["url"]) for s in task["sources"]})==2,"Distinct outlets")
        need(all(set(g)<=set(scope) and g for g in c["anchors"]) and all(len(d)==2 and set(d)<=set(scope) for d in c["deps"]),"Scope dependency")
        result.append({"task":task,"scope":scope,"deps":c["deps"],"anchors":c["anchors"],"candidate_claims":["C1","C2","C3"],"checks":checks,
                       "cautions":c["cautions"],"reader_questions":c["reader_questions"]})
    return result

def names_from_page(page,title):
    parser=ex.ArticleParser();parser.feed(page);parser.close()
    names=set()
    for node in ex.article_nodes(parser.jsonld):
        if not ex.matches(title,str(node.get("headline",""))):continue
        authors=node.get("author",[]);authors=authors if isinstance(authors,list) else [authors]
        for a in authors:
            if not isinstance(a,dict) or a.get("@type")!="Person":continue
            name=ex.clean(a.get("name",""))
            if 2<=len(name.split())<=8 and 4<=len(name)<=100 and not re.search(r"\b(bbc|guardian|news|staff|team|reuters|press|agency|afp|associated)\b",name,re.I):
                names.add(name)
    return sorted(names)

def provenance(cases,save):
    budget=acquisition.Budget();rows=[];eligible=[]
    def bounded(url,limit):
        need(budget.calls<HTTP_LIMIT,"Provenance budget")
        return budget.fetch(url,limit)
    ex.robots.cache_clear()
    with patch.object(ex,"fetch_once",bounded):
        for c in cases:
            checked=[]
            for check in c["checks"]:
                row={"source_id":check["id"],"status":"held","body_hash_match":False,"bylines":[]}
                try:
                    page,url=ex.read_page(check["url"])
                    need(multi.outlet(url)==multi.outlet(check["url"]),"Outlet drift")
                    body,_,status,_=ex.parse_page(page,check["article"],url)
                    row["extract_status"]=status
                    row["body_hash_match"]=status=="article" and sha(body.encode())==check["sha"]
                    row["bylines"]=names_from_page(page,check["article"]["title"]) if status=="article" else []
                    expected=check["expected_byline"]
                    if row["body_hash_match"] and row["bylines"] and (expected is None or expected in row["bylines"]):
                        row["status"]="pass"
                except HTTPError as err:row["http_status"]=err.code
                except Exception as err:row["error_type"]=type(err).__name__
                checked.append(row);rows.append(row);save(rows,budget.calls,eligible)
            if all(r["status"]=="pass" for r in checked) and not ({x.casefold() for x in checked[0]["bylines"]}&{x.casefold() for x in checked[1]["bylines"]}):
                eligible.append(c["task"]["event"])
            save(rows,budget.calls,eligible)
    return eligible

def execute(cases,request,save,attempts):
    rows=[];states={e:{"status":"not_eligible"} for e in EVENTS};stop="complete";strikes=0
    for c in cases:states[c["task"]["event"]]={"status":"not_started"}
    def call(e,stage,payload,evaluate):
        nonlocal stop,strikes
        if len(rows)>=LIMIT or attempts()>=LIMIT:stop="request_ceiling";return None
        row={"event":e,"stage":stage,"payload_sha256":sha(payload),"payload_bytes":len(payload),"model":MODEL}
        started=time.monotonic()
        try:
            response=request(MODEL,payload,e+"_"+stage)
            row["response"]=response
            row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in live.USAGE and type(v) is int}
            row.update(evaluate(response));strikes=0
        except HTTPError as err:
            row.update(outcome="http",status=err.code)
            if err.code==503:
                strikes+=1
                if strikes>=2:stop="two_consecutive_503"
            else:stop="http_"+str(err.code)
        except (URLError,TimeoutError):row["outcome"]="transport_failure";stop="transport_failure"
        except Exception as err:row.update(outcome="local_error",error_type=type(err).__name__);stop="local_error"
        finally:
            row["seconds"]=round(time.monotonic()-started,2);rows.append(row);save(rows,states,stop)
        return row
    for c in cases:
        if stop!="complete":break
        t=c["task"];e=t["event"]
        states[e]={"status":"research_started"}
        research=call(e,"A_research",live.ab.payload(t,"A"),lambda r:live.ab.evaluate(r,t,"A"))
        if not research or research["outcome"]!="accepted":
            states[e]={"status":"held","reason":"research_failed"};save(rows,states,stop);continue
        mapped=live.projection(c,research["validated"])
        states[e]={"status":"projected","projection":mapped}
        if mapped["held"]:
            states[e].update(status="held",reason=mapped["hold_reason"]);save(rows,states,stop);continue
        # Use identical cautions in both views, but no private answer key or reader questions.
        for arm in live.ARMS:mapped["views"][arm]["editorial_cautions"]=list(prep.CAUTIONS)+c["cautions"]
        bindings={arm:contract.build(e,arm,mapped["views"][arm]) for arm in live.ARMS}
        states[e]["bindings"]={arm:{"id":b.binding_id,"payload_sha256":b.payload_sha256} for arm,b in bindings.items()}
        save(rows,states,stop)
        for arm in (live.ARMS if EVENTS.index(e)%2==0 else live.ARMS[::-1]):
            if stop!="complete":break
            b=bindings[arm]
            r=call(e,arm,b.payload,lambda response,b=b:contract.evaluate(b,response,b.binding_id))
            if r:
                r["input_units"]=len(mapped["views"][arm]["evidence"])
                r["input_characters"]=sum(len(u["text"]) for u in mapped["views"][arm]["evidence"])
            save(rows,states,stop)
        n=sum(r["event"]==e and r["stage"] in live.ARMS and r["outcome"]=="structurally_accepted" for r in rows)
        states[e]["status"]="matched_structural" if n==2 else "held"
        if n!=2:states[e]["reason"]="incomplete_or_invalid_writer_pair"
        save(rows,states,stop)
    return rows,states,stop

def run(args,cases):
    need(args.free_tier_confirmed,"Explicit free tier confirmation required")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    def write(name,data):engine.atomic_json(out/name,data)
    gate={"rows":[],"http_calls":0,"eligible":[]}
    def save_gate(rows,calls,eligible):
        gate.update(rows=list(rows),http_calls=calls,eligible=list(eligible))
        write("provenance.json",gate)
        write("paired-summary.json",{"version":VERSION,"stage":"provenance","eligible":eligible,"http_calls":calls,"gemini_api_requests":0,"publication_authorized":False})
    save_gate([],0,[])
    eligible=provenance(cases,save_gate)
    selected=[c for c in cases if c["task"]["event"] in eligible]
    engine.CACHE=out/"budget";engine.load_budget()
    need(sum(engine.ATTEMPTS.values())==0,"Existing request attempts")
    engine.BUDGET[MODEL]=LIMIT
    engine.log_error=lambda model,e,stage,size,started,key:print(json.dumps({"model":model,"stage":stage,"http":e.code,"bytes":size}),flush=True)
    # Label is independently randomized before output inspection and saved privately.
    import secrets
    order={e:list(live.ARMS if secrets.randbelow(2)==0 else live.ARMS[::-1]) for e in EVENTS}
    def save(rows,states,stop):
        common={"version":VERSION,"model":MODEL,"source_run":"50442304207","input_pins":PINS,"attempts":dict(engine.ATTEMPTS),"request_ceiling":LIMIT,
                "provenance_http_calls":gate["http_calls"],"eligible":eligible,"stop":stop,"publication_authorized":False,
                "source_evidence_authorized":False,"semantic_evaluation_complete":False}
        write("paired-live-review.json",{**common,"rows":rows,"states":states})
        reviewed=[dict(r,arm=r["stage"],outcome="accepted" if r["outcome"]=="structurally_accepted" else r["outcome"]) for r in rows if r["stage"] in live.ARMS]
        pairs,key=live.writer.blind_pairs(reviewed,EVENTS,order)
        write("reader-draft-pairs.json",{"version":VERSION,"pairs":pairs,"publication_authorized":False})
        write("reader-label-key.json",{"version":VERSION,"mapping":key})
        write("paired-summary.json",{**common,"provenance":[{"source_id":r["source_id"],"status":r["status"],"body_hash_match":r["body_hash_match"],"named_byline_count":len(r["bylines"])} for r in gate["rows"]],
              "gemini_api_requests":sum(engine.ATTEMPTS.values()),"matched_pairs":sum(p["matched"] for p in pairs),
              "cases":{e:{k:v for k,v in s.items() if k in ("status","reason")} for e,s in states.items()},
              "rows":[{k:r[k] for k in ("event","stage","outcome","status","seconds","usage","input_units","input_characters","payload_bytes") if k in r} for r in rows],
              "missing_usage_rows":sum("totalTokenCount" not in r.get("usage",{}) for r in rows)})
    save([],{e:{"status":"not_started" if e in eligible else "not_eligible"} for e in EVENTS},"started")
    key=os.environ.get("GEMINI_API_KEY")
    if selected:need(bool(key),"Missing key")
    rows,states,stop=execute(selected,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,states,stop)
    if (engine.CACHE/"recovery-budget.json").exists():
        write("recovery-budget.json",json.loads((engine.CACHE/"recovery-budget.json").read_text()))
    print("V58.4.6 eligible cases:",len(eligible),"attempts:",sum(engine.ATTEMPTS.values()),"stop:",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def test_named_person(self):
        page='<script type="application/ld+json">'+json.dumps({"@type":"NewsArticle","headline":"Harbor opens today","author":[{"@type":"Person","name":"Jane Doe"},{"@type":"Organization","name":"Reuters"},{"@type":"Person","name":"News Staff"}]})+'</script>'
        self.assertEqual(names_from_page(page,"Harbor opens today"),["Jane Doe"])
        self.assertEqual(names_from_page(page,"Unrelated trial"),[])
    def test_blank(self):self.assertEqual(names_from_page("<p>Nothing</p>","Title"),[])
    def test_no_cases_no_calls(self):
        rows,states,stop=execute([],lambda *a:self.fail("called"),lambda *a:None,lambda:0)
        self.assertEqual(rows,[]);self.assertTrue(all(s["status"]=="not_eligible" for s in states.values()))
    def test_contract(self):
        b=contract.Tests().binding();self.assertEqual(contract.evaluate(b,contract.Tests().response(),b.binding_id)["outcome"],"structurally_accepted")
    def test_provenance_hold_changed_body(self):
        art={"title":"Harbor opens today","url":"https://www.bbc.co.uk/news/123"}
        check={"id":"M05-S1","article":art,"url":art["url"],"sha":sha(b"frozen"),"expected_byline":None}
        c={"task":{"event":"M05"},"checks":[check,dict(check,id="M05-S2")]}
        with patch.object(ex,"read_page",return_value=("",art["url"])),patch.object(ex,"parse_page",return_value=("changed","","article","article_tag")),patch(__name__+".names_from_page",return_value=["Jane Doe"]):
            self.assertEqual(provenance([c],lambda *a:None),[])
    def test_provenance_distinct(self):
        art={"title":"Harbor opens today","url":"https://www.bbc.co.uk/news/123"}
        check={"id":"M05-S1","article":art,"url":art["url"],"sha":sha(b"frozen"),"expected_byline":None}
        c={"task":{"event":"M05"},"checks":[check,dict(check,id="M05-S2")]}
        with patch.object(ex,"read_page",return_value=("",art["url"])),patch.object(ex,"parse_page",return_value=("frozen","","article","article_tag")),patch(__name__+".names_from_page",side_effect=[["Jane Doe"],["John Doe"]]):
            self.assertEqual(provenance([c],lambda *a:None),["M05"])
    def test_same_byline_held(self):
        art={"title":"Harbor opens today","url":"https://www.bbc.co.uk/news/123"}
        check={"id":"M05-S1","article":art,"url":art["url"],"sha":sha(b"frozen"),"expected_byline":None}
        c={"task":{"event":"M05"},"checks":[check,dict(check,id="M05-S2")]}
        with patch.object(ex,"read_page",return_value=("",art["url"])),patch.object(ex,"parse_page",return_value=("frozen","","article","article_tag")),patch(__name__+".names_from_page",return_value=["Jane Doe"]):
            self.assertEqual(provenance([c],lambda *a:None),[])
    def test_archive_projection(self):
        # Synthetic accepted core validates mapping and identical source metadata.
        v=contract.Tests().view("M05")
        t={"event":"M05","title":v["original_event"],"sources":v["sources"],"units":[{k:x[k] for k in ("unit_id","source_id","text")} for x in v["evidence"]],"claims":[{"id":f"C{i}","text":"Hypothesis"} for i in range(1,7)]}
        uid=t["units"][0]["unit_id"]
        answer={"event":"M05","reader":[],"claims":[{"claim_id":f"C{i}","support":"full" if i==1 else "none","unit_ids":[uid] if i==1 else [],"limit_ids":[],"context_ids":[],"qualifications":[],"needs_full_source":False,"reason":"test"} for i in range(1,7)]}
        c={"task":t,"scope":{uid:"candidate_in_scope"},"deps":[],"anchors":[[uid]],"candidate_claims":["C1","C2","C3"],"checks":[],"cautions":[]}
        def req(model,payload,stage):
            return contract.Tests().response(answer) if stage.endswith("research") else contract.Tests().response()
        rows,states,stop=execute([c],req,lambda *a:None,lambda:0)
        self.assertEqual(len(rows),3);self.assertEqual(states["M05"]["status"],"matched_structural")
        self.assertEqual(states["M07"]["status"],"not_eligible")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--acquisition");p.add_argument("--plan");p.add_argument("--output")
    p.add_argument("--free-tier-confirmed",action="store_true");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:
            cases=load_cases(args.acquisition,args.plan)
            if args.preflight:
                print("Frozen case identity verified:",len(cases),"cases, no API.")
            else:run(args,cases)
        except Exception as err:
            print("Held-out pilot failed:",type(err).__name__,flush=True);raise SystemExit(1)
