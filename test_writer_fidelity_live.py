"""V58.4.8: at most two live Fidelity requests, development-seen pair only."""
import argparse
import copy
import json
import os
import secrets
import time
import unittest
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError

import test_writer_fidelity_preparation as prep
import test_writer_single_event_contract as contract
import test_writer_heldout_multisource as held

VERSION="58.4.8"
MODEL=held.MODEL
LIMIT=2
ORDER=("A_proxy","D_star")
engine=held.engine
need,sha=held.need,held.sha
FIELDS=("title","summary","full_story","importance","watch")
BASE_TOTAL={"A_proxy":7920,"D_star":5807}
BASE_CALLS={"A_proxy":2,"D_star":1}

def prompt():
    base=engine.FIDELITY_BASE_PROMPT
    marker="每個輸入 id 一次。JSON格式"
    need(base.count(marker)==1,"Legacy prompt drift")
    # Retain existing no-rewrite/source-grounded instruction; replace obsolete output schema.
    base=base.split(marker)[0]
    return base+"""
此為單一已固定選題的新聞。逐一核對 title、summary、full_story、importance、watch；確認選題與正文仍屬同一事件，區分已發生事實、計劃、條件、來源聲稱、時間、範圍及分析。分析可作有來源根據的條件推論，不可把不確定結果寫成定論。來源標題及選題只識別事件，不可獨立作事實證據。若核心錯配、資料不足或無法確認，event_identity 用 drift 或 uncertain，不作局部修正；以 notes 說明。
只修正具實質影響的問題，保留已正確且有閱讀價值的內容。若遺漏明確改變讀者對事件的理解，且原文支持補充，可提出 omission，並非要求補齊所有細節。omission 只限 full_story，在原稿中一段唯一短片段 old 後追加必要內容，new 必須完整以 old 開頭；一般修正 kind=repair。不得重寫全文、任意刪減、添加外部資料或純潤色。每項均引用對應 evidence 段落的 unit_id、逐字 quote（8至300字元），可引用多段；引文必須支持修改及限制。原稿中 old 必須逐字唯一，所有修正定位於未修改的原稿，不能重疊或以先前修正結果為 old。field 只可 title、summary、full_story、importance、watch；watch 的 index 為零起算整數，其餘欄位 index=null。每項 old/new 最多220字元，單項增加最多120，總計最多12項；正文所有修正的較大 old/new 長度總和不超過原正文35%，增加總和不超過160字元；summary/importance 分別不超過 max(40,原欄位65%) 的累計修正長度。若局部修正不足，使用具體 notes 而非大幅重寫。沒有重大差異則 edits 及 notes 為空。只回傳一個 JSON 物件，不要輸出 id、陣列或額外欄位。
JSON格式 {"event_identity":"aligned","edits":[{"kind":"repair","field":"summary","index":null,"old":"原稿唯一片段","new":"必要修訂","reason":"具體原因","references":[{"unit_id":"實際段落ID","quote":"來源原文逐字短引文"}]}],"notes":["尚未解決的重要問題"]}。event_identity 只可 aligned、drift、uncertain。
"""

@dataclass(frozen=True)
class Binding:
    payload:bytes
    payload_sha256:str
    case_binding:str
    binding_id:str

def model_view(case,scope):
    # No private review reference, key, arm, writer-unit census, claims, gold or evaluation notes.
    need(all(k in case["draft"] for k in FIELDS),"Draft fields")
    return {"original_event":scope["title"],
            "sources":[{k:s[k] for k in ("source_id","publisher","title","published_at")} for s in scope["sources"]],
            "evidence":[{k:u[k] for k in ("unit_id","source_id","text")} for u in case["evidence"]],
            "draft":{k:case["draft"][k] for k in FIELDS}}

def build(case,scope):
    need(scope["event"]==case["event"] and scope["units"]==case["evidence"],"Scope drift")
    view=model_view(case,scope)
    payload=contract.canonical({"contents":[{"parts":[{"text":prompt()+"\n資料：\n"+json.dumps(view,ensure_ascii=False)}]}],
                               "generationConfig":{"responseMimeType":"application/json","temperature":0.2,"maxOutputTokens":8000}})
    digest=sha(payload);cb=prep.binding(case)
    return Binding(payload,digest,cb,prep.digest({"version":VERSION,"case_binding":cb,"payload_sha256":digest,"model":MODEL}))

def inspect_untouched(case,result):
    for f in FIELDS:
        originals=case["draft"][f] if f=="watch" else [case["draft"][f]]
        outputs=result["draft"][f] if f=="watch" else [result["draft"][f]]
        need(len(originals)==len(outputs),"Field count drift")
        for i,(old,new) in enumerate(zip(originals,outputs)):
            edits=sorted((x for x in result["applied"] if x["field"]==f and x["index"]==(i if f=="watch" else None)),key=lambda x:x["start"])
            cursor=0;pieces=[]
            for e in edits:
                need(e["start"]>=cursor and old[e["start"]:e["end"]]==e["old"],"Original span")
                pieces.extend([old[cursor:e["start"]],e["new"]]);cursor=e["end"]
            pieces.append(old[cursor:]);need("".join(pieces)==new,"Untouched span drift")
    need(case["draft"]["id"]==result["draft"]["id"] and case["draft"]["relevance_days"]==result["draft"]["relevance_days"],"Identity drift")
    return True

def evaluate(case,b,response,observed_binding):
    decoded=None
    try:
        need(b.case_binding==prep.binding(case) and b.payload_sha256==sha(b.payload),"Binding integrity")
        need(b.binding_id==observed_binding==prep.digest({"version":VERSION,"case_binding":b.case_binding,"payload_sha256":b.payload_sha256,"model":MODEL}),"Request correlation")
        cs=response["candidates"];need(isinstance(cs,list) and len(cs)==1,"Candidate cardinality")
        c=cs[0];need(c.get("finishReason")=="STOP","Incomplete response")
        decoded=contract.strict_json("".join(p.get("text","") for p in c["content"]["parts"] if not p.get("thought")))
        need(isinstance(decoded,dict) and set(decoded)=={"event_identity","edits","notes"},"Review schema")
        need(isinstance(decoded["edits"],list) and isinstance(decoded["notes"],list),"Review lists")
        result=prep.apply(case,decoded,b.case_binding)
        untouched=inspect_untouched(case,result)
        return {"outcome":result["review_status"],"review":decoded,"result":result,"untouched_spans_verified":untouched}
    except (ValueError,TypeError,KeyError,IndexError,AttributeError) as err:
        return {"outcome":"invalid_response","review":decoded,"error_type":type(err).__name__,
                "semantic_evaluation_complete":False,"publication_authorized":False}

def prepare(acquisition,plan,results):
    cases=prep.load_cases(acquisition,plan,results)
    scope=next(c["task"] for c in held.load_cases(acquisition,plan) if c["task"]["event"]=="M07")
    need([c["arm"] for c in cases]==list(ORDER) and len(scope["units"])==35,"Frozen census")
    need([len(c["writer_unit_ids"]) for c in cases]==[9,35],"Writer view census")
    left,right=[model_view(c,scope) for c in cases]
    need({k:v for k,v in left.items() if k!="draft"}=={k:v for k,v in right.items() if k!="draft"},"Unequal source scope")
    bindings={c["arm"]:build(c,scope) for c in cases}
    original=json.loads((Path(results)/"paired-live-review.json").read_bytes())
    totals={a:sum(r["usage"]["totalTokenCount"] for r in original["rows"] if r["stage"] in ([a,"A_research"] if a=="A_proxy" else [a])) for a in ORDER}
    need(totals==BASE_TOTAL,"Prior cost drift")
    return cases,bindings

def execute(cases,bindings,request,save,attempts):
    need([c["arm"] for c in cases]==list(ORDER),"Call order")
    rows=[];stop="complete";strikes=0
    for case in cases:
        if stop!="complete":break
        if len(rows)>=LIMIT or attempts()>=LIMIT:stop="request_ceiling";break
        arm=case["arm"];b=bindings[arm]
        row={"arm":arm,"model":MODEL,"binding_id":b.binding_id,"payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload)}
        start=time.monotonic();before=attempts()
        try:
            response=request(MODEL,b.payload,"fidelity_"+arm)
            row["response"]=response
            row["usage"]={k:v for k,v in response.get("usageMetadata",{}).items() if k in held.live.USAGE and type(v) is int}
            row.update(evaluate(case,b,response,b.binding_id));strikes=0
        except HTTPError as err:
            row.update(outcome="http",status=err.code)
            if err.code==503:
                strikes+=1
                if strikes>=2:stop="two_consecutive_503"
            else:stop="http_"+str(err.code)
        except (URLError,TimeoutError):row["outcome"]="transport_failure";stop="transport_failure"
        except Exception as err:row.update(outcome="local_error",error_type=type(err).__name__);stop="local_error"
        finally:
            row["seconds"]=round(time.monotonic()-start,2);row["request_attempts"]=attempts()-before;rows.append(row);save(rows,stop)
    return rows,stop

def run(args,cases,bindings):
    need(args.free_tier_confirmed,"Explicit free tier confirmation required")
    key=os.environ.get("GEMINI_API_KEY");need(bool(key),"Missing key")
    out=Path(args.output);out.mkdir(parents=True,exist_ok=False)
    engine.CACHE=out/"budget";engine.load_budget();need(sum(engine.ATTEMPTS.values())==0,"Existing attempts")
    engine.BUDGET[MODEL]=LIMIT
    engine.log_error=lambda model,e,stage,size,started,key:print(json.dumps({"model":model,"stage":stage,"http":e.code,"bytes":size}),flush=True)
    labels=list(ORDER)
    if secrets.randbelow(2):labels.reverse()
    engine.atomic_json(out/"fidelity-label-key.json",{"version":VERSION,"mapping":dict(zip(("甲","乙"),labels))})
    def save(rows,stop):
        common={"version":VERSION,"source_run":"50457088484","model":MODEL,"request_ceiling":LIMIT,"attempts":dict(engine.ATTEMPTS),
                "stop":stop,"publication_authorized":False,"semantic_evaluation_complete":False}
        engine.atomic_json(out/"fidelity-live-review.json",{**common,"rows":rows,
                           "bindings":{a:{"binding_id":b.binding_id,"payload_sha256":b.payload_sha256} for a,b in bindings.items()}})
        by={r["arm"]:r for r in rows};drafts={c["arm"]:c["draft"] for c in cases}
        engine.atomic_json(out/"fidelity-blind-pairs.json",{"version":VERSION,"publication_authorized":False,
            "pairs":[{"label":label,"original":drafts[a],"candidate":by.get(a,{}).get("result",{}).get("draft"),
                      "review":by.get(a,{}).get("review"),"outcome":by.get(a,{}).get("outcome","not_started")} for label,a in zip(("甲","乙"),labels)]})
        brief=[]
        for a in ORDER:
            r=by.get(a,{});usage=r.get("usage",{});n=usage.get("totalTokenCount")
            brief.append({"arm":a,"outcome":r.get("outcome","not_started"),"usage":usage,
                "proposed_edits":len(r["review"]["edits"]) if isinstance(r.get("review"),dict) and isinstance(r["review"].get("edits"),list) else None,
                "applied_edits":len(r.get("result",{}).get("applied",[])),"untouched_spans_verified":r.get("untouched_spans_verified",False),
                "prior_tokens":BASE_TOTAL[a],"prior_calls":BASE_CALLS[a],"combined_tokens":BASE_TOTAL[a]+n if type(n) is int else None,
                "combined_calls":BASE_CALLS[a]+r.get("request_attempts",0),"seconds":r.get("seconds")})
        engine.atomic_json(out/"fidelity-live-summary.json",{**common,"gemini_api_requests":sum(engine.ATTEMPTS.values()),"rows":brief})
    save([],"started")
    rows,stop=execute(cases,bindings,lambda m,p,n:engine.request_model(m,p,key,n),save,lambda:sum(engine.ATTEMPTS.values()))
    save(rows,stop)
    print("Fidelity pilot:",len(rows),"attempts",sum(engine.ATTEMPTS.values()),"stop",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def cases(self):
        c=prep.Tests().fixture();c["arm"]="A_proxy"
        d=copy.deepcopy(c);d["arm"]="D_star";d["writer_unit_ids"]=[u["unit_id"] for u in d["evidence"]];d["draft"]["summary"]="The harbor was planned in June."
        scope={"event":"X","title":"Harbor plans","sources":[{"source_id":"X-S1","publisher":"One","title":"Harbor plans","published_at":"2026-12-19"},{"source_id":"X-S2","publisher":"Two","title":"Harbor plans","published_at":"2026-12-19"}],"units":c["evidence"],"claims":["PRIVATE GOLD"]}
        return [c,d],scope
    def response(self,v=None,finish="STOP",raw=None):
        return {"candidates":[{"finishReason":finish,"content":{"parts":[{"text":raw if raw is not None else json.dumps(v if v is not None else {"event_identity":"aligned","edits":[],"notes":[]})}]}}]}
    def test_scope_isolated(self):
        cs,s=self.cases()
        views=[model_view(c,s) for c in cs]
        self.assertEqual({k:v for k,v in views[0].items() if k!="draft"},{k:v for k,v in views[1].items() if k!="draft"})
        for c in cs:
            b=build(c,s);payload=json.loads(b.payload)["contents"][0]["parts"][0]["text"]
            for x in ("PRIVATE GOLD","A_proxy","D_star","writer_unit_ids","relevance_days"):
                self.assertNotIn(x,payload)
    def assess(self,response=None):
        cs,s=self.cases();c=cs[0];b=build(c,s);return evaluate(c,b,response or self.response(),b.binding_id)
    def test_valid_no_edit(self):
        r=self.assess();self.assertEqual(r["outcome"],"no_edits_proposed");self.assertFalse(r["result"]["publication_authorized"])
    def test_valid_edit(self):
        r=self.assess(self.response({"event_identity":"aligned","edits":[prep.Tests().edit()],"notes":[]}));self.assertEqual(r["outcome"],"proposed_local_edits");self.assertTrue(r["untouched_spans_verified"])
    def test_invalid_duplicate(self):self.assertEqual(self.assess(self.response(raw='{"event_identity":"aligned","edits":[],"notes":[],"notes":[]}'))["outcome"],"invalid_response")
    def test_invalid_shape(self):self.assertEqual(self.assess(self.response([]))["outcome"],"invalid_response")
    def test_incomplete(self):self.assertEqual(self.assess(self.response(finish="MAX_TOKENS"))["outcome"],"invalid_response")
    def test_wrong_binding(self):
        cs,s=self.cases();a,b=[build(c,s) for c in cs];self.assertEqual(evaluate(cs[0],a,self.response(),b.binding_id)["outcome"],"invalid_response")
    def test_atomic_guard(self):
        bad=prep.Tests().edit(old="wrong")
        r=self.assess(self.response({"event_identity":"aligned","edits":[prep.Tests().edit(),bad],"notes":[]}));self.assertEqual(r["outcome"],"held");self.assertEqual(r["result"]["applied"],[])
    def test_uncertain_hold(self):self.assertEqual(self.assess(self.response({"event_identity":"uncertain","edits":[],"notes":["Uncertain"]}))["outcome"],"held")
    def test_budget_order(self):
        cs,s=self.cases();bs={c["arm"]:build(c,s) for c in cs};calls=[]
        def request(m,p,n):calls.append(n);return self.response()
        rows,stop=execute(cs,bs,request,lambda *a:None,lambda:len(calls))
        self.assertEqual(calls,["fidelity_A_proxy","fidelity_D_star"]);self.assertEqual(len(rows),2);self.assertEqual(stop,"complete")
    def test_no_retry_503(self):
        cs,s=self.cases();bs={c["arm"]:build(c,s) for c in cs};calls=[]
        def request(m,p,n):calls.append(n);raise HTTPError("https://example.invalid",503,"unavailable",None,None)
        rows,stop=execute(cs,bs,request,lambda *a:None,lambda:len(calls));self.assertEqual(len(calls),2);self.assertEqual(stop,"two_consecutive_503")
    def test_stop_429(self):
        cs,s=self.cases();bs={c["arm"]:build(c,s) for c in cs};calls=[]
        def request(m,p,n):calls.append(n);raise HTTPError("https://example.invalid",429,"limited",None,None)
        rows,stop=execute(cs,bs,request,lambda *a:None,lambda:len(calls));self.assertEqual(len(calls),1);self.assertEqual(stop,"http_429")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--acquisition");p.add_argument("--plan");p.add_argument("--results");p.add_argument("--output");p.add_argument("--free-tier-confirmed",action="store_true");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:
            cases,bindings=prepare(args.acquisition,args.plan,args.results)
            if args.preflight:print("Two immutable original drafts, same 35 units, no API.")
            else:run(args,cases,bindings)
        except Exception as err:print("Fidelity pilot failed:",type(err).__name__,flush=True);raise SystemExit(1)
