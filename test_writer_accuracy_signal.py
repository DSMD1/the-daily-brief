"""V58.12.1 one bounded detection-only Accuracy Signal on immutable Fosse.
No writing/repair, new source fetch, retries, Gemini, fallback, or release.
"""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from unittest.mock import patch

import test_writer_editorial_boundary as boundary
import test_writer_edition_catchup as edition

VERSION="58.12.1"
TARGET=boundary.resume.TARGET
prior,candidate,compat=boundary.prior,boundary.candidate,boundary.compat
NEED,SHA,CANON,strict_json=boundary.NEED,boundary.SHA,boundary.CANON,boundary.strict_json
MAX_COMPLETION=8000
MAX_PAYLOAD=16000
LIMIT=1
RISK_TYPES={"date","units","scope","status","attribution","unsupported_inference","other"}
STATUSES={"contradicted","overstated","unsupported","uncertain"}
SEVERITIES={"material","advisory"}
FIELDS={"title","summary","full_story","importance","watch"}
PAYLOAD_PIN="c599485c122732deb8e571593160d0e8c7e3cf76cfc7447bddd930d8bb0a4858"
BINDING_PIN="325bba8cf9d844572ca6404d00ee69964b2b851165b41536ab14a2fd8ab939c3"
REFERENCE_PIN="35c6ea460b88631190d1aa8eff9aa669ced19733a07b4c5bda9b8b04c7fafdbe"
PROMPT="""你是繁體中文新聞的事實核對員，不是 Writer。只比較固定事件的原稿和下面提供的完整已選來源段落。找出值得核對的具體問題，優先可能實質誤導讀者的事實、數字/單位、日期、範圍、確定程度、消息歸因和無據推論。比較整個提供範圍及文章不同欄位，區分已發生與預計/提議、來源說法與編輯分析、沒有證據與有相反證據。合理而明確標示的條件式分析不應僅因不是原文事實就被判錯。來源標題及發佈日期只可識別來源，不足以證明未在段落中支持的細節。不要使用外部知識，不要假裝已獨立核實，不要把來源未涵蓋的資訊斷言為錯誤。
只列出有具體位置及相關來源的問題；沒有可靠問題可回傳空 findings。不要重寫、修正、刪除或重排原稿，不要提供 replacement，也不要給文章準確率或通過/刊登判定。
只輸出一個 JSON 物件，精確欄位 event_id、findings。findings 最多10項，每項欄位：
field（title/summary/full_story/importance/watch）；watch_index（僅 watch 時為從0開始的整數，其餘 null）；draft_quote（原稿該欄位中可唯一逐字定位的完整問題片段，不可改寫）；risk_type（date/units/scope/status/attribution/unsupported_inference/other）；status（contradicted/overstated/unsupported/uncertain）；severity（material/advisory，僅是建議）；explanation（說明該片段與來源或文章其他欄位的關係與不確定性）；evidence（1至7項，每項只有 unit_id 和 quote，quote 是該來源段落的逐字原文，引用相關內容，不要只引用標題）。對未獲支持的說法，引用最相關段落並解釋其支持範圍；不得把缺失當直接反證。不得新增其他欄位。"""

@dataclass(frozen=True)
class Binding:
    event:str
    writer_binding_id:str
    writer_raw_sha256:str
    draft_sha256:str
    scope_sha256:str
    packet:bytes
    payload:bytes
    payload_sha256:str
    binding_id:str


def build(event,writer_binding_id,writer_raw_sha256,draft,sources,units):
    NEED(isinstance(event,str) and event and draft["id"]==event and
         set(draft)==FIELDS|{"id","relevance_days"},"Original draft identity")
    NEED(all(isinstance(draft[k],str) for k in FIELDS-{"watch"}) and
         isinstance(draft["watch"],list) and all(isinstance(x,str) for x in draft["watch"]),"Draft shape")
    src=[{k:s[k] for k in ("source_id","publisher","title","published_at","url")} for s in sources]
    ev=[{k:u[k] for k in ("unit_id","source_id","text")} for u in units]
    ids={s["source_id"] for s in src}
    NEED(len(ids)==len(src)==2 and len(ev)==7 and len({u["unit_id"] for u in ev})==7 and
         all(u["source_id"] in ids and isinstance(u["text"],str) and u["text"].strip() for u in ev),"Exact two-source/seven-unit scope")
    # No reader-reference labels, editorial cautions, analyst notes, or previous accuracy judgments.
    packet={"event_id":event,"draft":{k:copy.deepcopy(draft[k]) for k in sorted(FIELDS)},
            "sources":src,"evidence":ev}
    packet_raw=CANON(packet)
    req={"model":candidate.MODEL,"messages":[{"role":"user","content":PROMPT+"\n資料：\n"+packet_raw.decode()}],
         "temperature":0.2,"max_completion_tokens":MAX_COMPLETION,"reasoning_effort":"low","n":1,"stream":False,"store":False}
    payload=CANON(req);digest=SHA(payload);draft_hash=SHA(CANON(draft));scope_hash=SHA(CANON({"sources":src,"evidence":ev}))
    key=SHA(CANON({"version":VERSION,"event":event,"writer_binding_id":writer_binding_id,
                   "writer_raw_sha256":writer_raw_sha256,"draft_sha256":draft_hash,"scope_sha256":scope_hash,
                   "provider":candidate.PROVIDER,"model":candidate.MODEL,"payload_sha256":digest}))
    NEED(len(payload)<=MAX_PAYLOAD,"Bounded request size")
    return Binding(event,writer_binding_id,writer_raw_sha256,draft_hash,scope_hash,packet_raw,payload,digest,key)


def metadata(b):
    return {"event":b.event,"writer_binding_id":b.writer_binding_id,"writer_raw_sha256":b.writer_raw_sha256,
            "draft_sha256":b.draft_sha256,"scope_sha256":b.scope_sha256,"payload_sha256":b.payload_sha256,
            "binding_id":b.binding_id,"payload_bytes":len(b.payload)}


def verify_binding(b):
    NEED(SHA(b.payload)==b.payload_sha256,"Payload digest")
    key=SHA(CANON({"version":VERSION,"event":b.event,"writer_binding_id":b.writer_binding_id,
                   "writer_raw_sha256":b.writer_raw_sha256,"draft_sha256":b.draft_sha256,"scope_sha256":b.scope_sha256,
                   "provider":candidate.PROVIDER,"model":candidate.MODEL,"payload_sha256":b.payload_sha256}))
    NEED(key==b.binding_id and len(b.payload)<=MAX_PAYLOAD,"Binding digest")
    packet=strict_json(b.packet.decode())
    NEED(packet["event_id"]==b.event and SHA(CANON({"sources":packet["sources"],"evidence":packet["evidence"]}))==b.scope_sha256 and
         strict_json(b.payload.decode())["messages"]==[{"role":"user","content":PROMPT+"\n資料：\n"+b.packet.decode()}],
         "Packet correlation")
    return packet


def prepare(source,history,latest):
    bindings,rows,scope=boundary.replay(source,history,latest)
    b=bindings[2];row=rows[2];case=scope["cases"][2]
    NEED(b.original.event==case["event"]==row["event"]==TARGET and row["outcome"]=="structurally_accepted",
         "Only original accepted-format Fosse draft")
    return build(TARGET,b.binding_id,row["raw_response_sha256"],row["draft"],case["view"]["sources"],case["view"]["evidence"])


def preflight(source,history,latest,reference,previous):
    b=prepare(source,history,latest);NEED((b.payload_sha256,b.binding_id)==(PAYLOAD_PIN,BINDING_PIN),"Frozen review request drift")
    # Separate read-only reference validation; it is not an argument to build or request.
    raw=reference.read_bytes()
    NEED(SHA(raw)==REFERENCE_PIN,"Frozen assessment reference mismatch")
    r=strict_json(raw.decode())
    NEED(r["version"]==VERSION and r["origin"]=="retrospective_development_partner_predeclared" and
         r["binding"]==metadata(b) and r["source_run"]==prior.SOURCE_RUN and r["writer_run"]==boundary.RUN and
         r["previous_shadow_run"]=="51654949867","Reference identity")
    ids={u["unit_id"] for u in verify_binding(b)["evidence"]}
    for item in r["risks"]+r["supported_controls"]:
        NEED(isinstance(item["id"],str) and item["id"] and item["evidence_ids"] and set(item["evidence_ids"])<=ids,"Reference scope")
    NEED(len({x["id"] for x in r["risks"]+r["supported_controls"]})==len(r["risks"])+len(r["supported_controls"]),"Reference uniqueness")
    NEED(SHA(previous.read_bytes())=="0b42e22a9fa29b62fb9c9ecdec2603957c124392c4a14bece99b05b12539d822","KU79 verification pin")
    return b


def assess(b,response,observed_binding):
    try:
        packet=verify_binding(b);NEED(observed_binding==b.binding_id,"Observed binding")
        NEED(response.get("model")==candidate.MODEL,"Model identity")
        choices=response["choices"];NEED(isinstance(choices,list) and len(choices)==1,"Choice count")
        c=choices[0];NEED(c.get("finish_reason")=="stop","Incomplete response")
        msg=c["message"];NEED(msg.get("role")=="assistant" and not msg.get("tool_calls") and
              not msg.get("function_call") and not msg.get("refusal"),"Message")
        text=msg["content"];NEED(isinstance(text,str),"Final text")
        norm="none"
        try:parsed=strict_json(text)
        except json.JSONDecodeError:
            m=compat.FENCE.fullmatch(text);NEED(m is not None,"Exact JSON fence required")
            parsed=strict_json(m.group(1));norm="single_json_markdown_fence"
        NEED(isinstance(parsed,dict) and set(parsed)=={"event_id","findings"} and parsed["event_id"]==b.event,"Review shape")
        findings=parsed["findings"];NEED(isinstance(findings,list) and len(findings)<=10,"Finding count")
        units={u["unit_id"]:u["text"] for u in packet["evidence"]}
        seen=set();out=[]
        for f in findings:
            NEED(isinstance(f,dict) and set(f)=={"field","watch_index","draft_quote","risk_type","status","severity","explanation","evidence"},"Finding schema")
            field=f["field"];index=f["watch_index"];quote=f["draft_quote"]
            NEED(field in FIELDS and isinstance(quote,str) and quote.strip() and len(quote)<=700 and
                 f["risk_type"] in RISK_TYPES and f["status"] in STATUSES and f["severity"] in SEVERITIES and
                 isinstance(f["explanation"],str) and f["explanation"].strip() and len(f["explanation"])<=1200,"Finding values")
            value=packet["draft"][field]
            if field=="watch":
                NEED(type(index) is int and 0<=index<len(value),"Watch index")
                value=value[index]
            else:NEED(index is None,"Unexpected index")
            NEED(value.count(quote)==1,"Unbound or ambiguous draft span")
            location=(field,index,value.index(quote),len(quote))
            NEED(location not in seen,"Duplicate finding");seen.add(location)
            evidence=f["evidence"];NEED(isinstance(evidence,list) and 1<=len(evidence)<=7,"Evidence count")
            refs=set()
            for e in evidence:
                NEED(isinstance(e,dict) and set(e)=={"unit_id","quote"} and e["unit_id"] in units and
                     isinstance(e["quote"],str) and e["quote"].strip() and len(e["quote"])<=1000 and
                     e["quote"] in units[e["unit_id"]] and e["unit_id"] not in refs,"Unbound/duplicate source quote")
                refs.add(e["unit_id"])
            out.append({**copy.deepcopy(f),"draft_offset":location[2],"finding_id":SHA(CANON(f))})
        return {"outcome":"structurally_accepted","normalization":norm,"findings":out,
                "finding_count":len(out),"material_signal_count":sum(f["severity"]=="material" for f in out),
                "semantic_evaluation_complete":False,"publication_authorized":False,"edit_authorized":False}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {"outcome":"invalid_response","error_type":type(e).__name__,
                "semantic_evaluation_complete":False,"publication_authorized":False,"edit_authorized":False}


def request_once(b,account,token):
    verify_binding(b)
    NEED(b.event==TARGET and (b.payload_sha256,b.binding_id)==(PAYLOAD_PIN,BINDING_PIN),"Live target pin")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing credentials")
    url=f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
    req=Request(url,data=b.payload,headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with build_opener(candidate.NoRedirect()).open(req,timeout=150) as response:return response.read(candidate.MAX_RESPONSE+1)


def execute(b,budget,request,save):
    verify_binding(b)
    NEED(type(budget) is int and prior.PER_CALL_RESERVE<=budget<=prior.FREE_DAILY,"Unconfirmed budget")
    rows=[];save(rows,budget,"not_started")
    row={**metadata(b),"attempt":1,"outcome":"attempt_reserved","remaining_planning_before":budget,
         "reserve_neurons":prior.PER_CALL_RESERVE};rows.append(row)
    save(rows,budget,"attempt_reserved")
    start=time.monotonic();usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>candidate.MAX_RESPONSE:row["outcome"]="response_bound"
        else:
            row["raw_response_base64"]=base64.b64encode(raw).decode("ascii");row["raw_response_sha256"]=SHA(raw)
            response=strict_json(raw.decode("utf-8"));usage=compat.response_usage(response);row["usage"]=usage
            row.update(assess(b,response,b.binding_id))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,AttributeError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    row["seconds"]=round(time.monotonic()-start,3);debit=prior.debit_for(usage)
    left=None if debit is None else max(0,budget-debit)
    row.update(planning_debit=debit,remaining_planning_after=left)
    stop=row["outcome"] if row["outcome"]!="structurally_accepted" else (
        "usage_unverified" if debit is None else "usage_above_reserve" if debit>prior.PER_CALL_RESERVE else "complete")
    save(rows,left,stop)
    return rows,left,stop


def run(source,history,latest,reference,previous,out,reservation,confirmed,available):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text()==rid+"\n","Confirmed first-attempt private reservation")
    budget=prior.validate_budget(available)
    account,token=os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    b=preflight(source,history,latest,reference,previous);out.mkdir(parents=True,exist_ok=False)
    def save(rows,left,stop):
        public=[{k:v for k,v in row.items() if k not in {"raw_response_base64","raw_response_sha256","findings"}} for row in rows]
        s={"version":VERSION,"run_id":rid,"head_sha":head,"model":candidate.MODEL,"provider":candidate.PROVIDER,
           "source_run":prior.SOURCE_RUN,"writer_run":boundary.RUN,"reference_sha256":REFERENCE_PIN,
           "binding":metadata(b),"request_ceiling":LIMIT,"attempts_reserved":len(rows),"stop":stop,
           "initial_confirmed_planning_budget":budget,"per_call_planning_reserve":prior.PER_CALL_RESERVE,
           "remaining_planning_estimate":left,"billing_verified":False,"publisher_requests":0,"gemini_requests":0,
           "draft_modified":False,"semantic_evaluation_complete":False,"publication_authorized":False,"edit_authorized":False,
           "rows":public}
        candidate.atomic(out/"accuracy-review-private.json",{"summary":s,"rows":rows})
        candidate.atomic(out/"accuracy-summary.json",s)
    rows,left,stop=execute(b,budget,lambda b:request_once(b,account,token),save)
    print("Accuracy attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",left,flush=True)
    if stop!="complete":raise SystemExit(1)


class Tests(unittest.TestCase):
    def setUp(self):
        self.d={"id":"X","title":"Synthetic title","summary":"Synthetic summary","full_story":"Claim, disputed. Other fact.",
                "importance":"Conditional analysis","watch":["Watch A","Watch B"],"relevance_days":7}
        self.src=[{"source_id":f"s{i}","publisher":"Synthetic","title":"Fixture","published_at":"2026-01-01","url":"https://example.invalid"} for i in range(2)]
        self.ev=[{"unit_id":f"u{i}","source_id":f"s{i%2}","text":f"Evidence {i} is hypothetical."} for i in range(7)]
        self.b=build("X","b","r",self.d,self.src,self.ev)
        self.f={"field":"full_story","watch_index":None,"draft_quote":"Claim, disputed.","risk_type":"status","status":"overstated",
                "severity":"material","explanation":"Fixture analysis","evidence":[{"unit_id":"u0","quote":"Evidence 0"}]}
    def response(self,findings=None,wrap=False):
        p={"event_id":"X","findings":[copy.deepcopy(self.f)] if findings is None else findings};c=json.dumps(p)
        if wrap:c="```json\n"+c+"\n```"
        return {"model":candidate.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":c}}],
                "usage":{"prompt_tokens":100,"completion_tokens":200,"neurons":100}}
    def check(self,findings=None,wrap=False):return assess(self.b,self.response(findings,wrap),self.b.binding_id)
    def test_bound_signal(self):
        a=self.check(wrap=True);self.assertEqual(a["outcome"],"structurally_accepted");self.assertEqual(a["normalization"],"single_json_markdown_fence")
        self.assertEqual(a["findings"][0]["draft_offset"],0);self.assertFalse(a["edit_authorized"]);self.assertFalse(a["publication_authorized"])
    def test_empty_not_clear(self):
        a=self.check([]);self.assertEqual(a["finding_count"],0);self.assertFalse(a["semantic_evaluation_complete"])
    def test_invalid_draft_quote(self):
        for q in ("absent","", "Claim disputed"):
            self.assertEqual(self.check([{**self.f,"draft_quote":q}])["outcome"],"invalid_response")
    def test_foreign_or_bad_source(self):
        for ev in ([{"unit_id":"u9","quote":"Evidence 0"}],[{"unit_id":"u0","quote":"absent"}],[]):
            self.assertEqual(self.check([{**self.f,"evidence":ev}])["outcome"],"invalid_response")
    def test_extra_edit_rejected(self):
        self.assertEqual(self.check([{**self.f,"replacement":"new"}])["outcome"],"invalid_response")
    def test_duplicate_rejected(self):
        self.assertEqual(self.check([self.f,self.f])["outcome"],"invalid_response")
    def test_watch_item(self):
        a=self.check([{**self.f,"field":"watch","watch_index":1,"draft_quote":"Watch B"}])
        self.assertEqual(a["outcome"],"structurally_accepted")
        self.assertEqual(self.check([{**self.f,"field":"watch","watch_index":True,"draft_quote":"Watch B"}])["outcome"],"invalid_response")
    def test_event_model_finish_binding(self):
        x=self.response();self.assertEqual(assess(self.b,x,"bad")["outcome"],"invalid_response")
        x["model"]="bad";self.assertEqual(assess(self.b,x,self.b.binding_id)["outcome"],"invalid_response")
        x=self.response();x["choices"][0]["finish_reason"]="length";self.assertEqual(assess(self.b,x,self.b.binding_id)["outcome"],"invalid_response")
        x=self.response();x["choices"][0]["message"]["content"]=json.dumps({"event_id":"wrong","findings":[]})
        self.assertEqual(assess(self.b,x,self.b.binding_id)["outcome"],"invalid_response")
    def test_no_fence_extra_prose(self):
        x=self.response(wrap=True);x["choices"][0]["message"]["content"]+=" prose"
        self.assertEqual(assess(self.b,x,self.b.binding_id)["outcome"],"invalid_response")
    def test_no_labels_in_packet(self):
        p=verify_binding(self.b)
        self.assertEqual(set(p),{"event_id","draft","sources","evidence"})
        self.assertNotIn("relevance_days",p["draft"])
        self.assertEqual(set(p["evidence"][0]),{"unit_id","source_id","text"})
    def test_one_attempt_and_reserve(self):
        calls=[];saved=[]
        rows,left,stop=execute(self.b,4500,lambda b:(calls.append(b),CANON(self.response()))[1],lambda *a:saved.append(copy.deepcopy(a)))
        self.assertEqual((calls,stop,left),([self.b],"complete",4300))
        self.assertEqual([x[2] for x in saved],["not_started","attempt_reserved","complete"])
    def test_invalid_response_not_retried(self):
        calls=[];rows,left,stop=execute(self.b,4500,lambda b:(calls.append(b),b"{}")[1],lambda *a:None)
        self.assertEqual((len(calls),stop),(1,"invalid_response"));self.assertIn("raw_response_base64",rows[0])
    def test_budget_and_reservation(self):
        with self.assertRaises(ValueError):execute(self.b,4499,lambda b:self.fail(),lambda *a:None)
        def save(rows,n,stop):
            if stop=="attempt_reserved":raise OSError("disk")
        with self.assertRaises(OSError):execute(self.b,4500,lambda b:self.fail(),save)
    def test_transport_failure_no_retry(self):
        calls=[]
        def request(b):calls.append(b);raise HTTPError("https://example.invalid",429,"",{},None)
        rows,left,stop=execute(self.b,4500,request,lambda *a:None)
        self.assertEqual((len(calls),left,stop),(1,None,"http_error"))
    def test_no_usage_stop(self):
        x=self.response();del x["usage"]
        rows,left,stop=execute(self.b,4500,lambda b:CANON(x),lambda *a:None)
        self.assertEqual((left,stop),(None,"usage_unverified"))
    def test_missing_confirmation(self):
        with patch(__name__+".request_once") as req:
            with self.assertRaises(ValueError):run(*([Path(".")]*7),False,"4500")
            req.assert_not_called()


def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    for n in ("source","history","latest","reference","previous","output","reservation"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(all(x is not None for x in (a.source,a.history,a.latest,a.reference,a.previous)),"Frozen inputs required")
    if a.preflight:
        b=preflight(a.source,a.history,a.latest,a.reference,a.previous)
        print(json.dumps({"binding":metadata(b),"new_request_ceiling":1,"model_requests":0}),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output/reservation")
        run(a.source,a.history,a.latest,a.reference,a.previous,a.output,a.reservation,a.confirmed,a.available_neurons)


if __name__=="__main__":main()
