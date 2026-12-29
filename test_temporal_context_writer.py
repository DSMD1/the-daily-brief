"""V59.7.7d: matched offline Writer temporal declaration candidate.
No model calls, source acquisition or production/publication changes.
"""
from dataclasses import replace
import copy
import json
import unittest
import test_editorial_incremental_value as iv
import test_temporal_context_contract as temporal

VERSION="59.7.7d"
current=iv.current
need,sha,canonical=iv.need,iv.sha,iv.canonical
OLD_SCHEMA='若連一個準確核心短訊也無法寫成，五個欄位全部為空（watch 為空陣列）。\n只輸出一個 JSON 物件，固定五個欄位：{"title":"","summary":"","full_story":"","importance":"","watch":[]}。不要輸出來源研究表、證據清單、評分或事件ID。'
NEW_SCHEMA='若連一個準確核心短訊也無法寫成，所有欄位留空（watch、temporal_context 為空陣列）。\n只輸出一個 JSON 物件：{"title":"","summary":"","full_story":"","importance":"","watch":[],"temporal_context":[]}。前五個欄位規則不變。temporal_context 不是讀者文字，只在事件狀態或日期對核心或 Watch 有重要影響且原文有據時填寫，核心最多兩項，每個 Watch 最多一項，總共最多五項；不必為每句標記，沒有便留空。每項固定欄位 target（core 或 watch:0 至 watch:2，按 Watch 陣列索引）、subject_id（同一事項用相同簡短英數識別）、role（reported_occurred、reported_ongoing、reported_cancelled、announced_plan、not_before、deadline、conditional 或 unknown）、source_id、unit_id、span（source_material 中唯一且逐字的相關短摘錄）、date_literal（摘錄中的原樣日期字串，沒有則 null）。區分報道日期、事件日期、計劃與結果；不要補全相對或不完整日期，不把期限已過當作完成。不要輸出其他研究表、評分或事件ID。'
need(iv.REVISED_PROMPT.count(OLD_SCHEMA)==1,"Schema drift")
PROMPT=iv.REVISED_PROMPT.replace(OLD_SCHEMA,NEW_SCHEMA)
OBS_FIELDS={"subject_id","role","source_id","unit_id","span","date_literal"}
FLAGS={"semantic_evaluation_complete":False,"publication_authorized":False,"rank_authorized":False,"relevance_authorized":False}

def prepare(view,metadata_ids,view_pin,*,completion_cap=None):
    _,a=iv.prepare(view,metadata_ids,view_pin)
    cfg,data=iv.payload_parts(a,iv.REVISED_PROMPT)
    if completion_cap is not None:
        need(completion_cap==10000 and cfg["max_completion_tokens"]==12000,"Unsupported experimental cap")
        cfg["max_completion_tokens"]=completion_cap
        control=canonical({**cfg,"messages":[{"role":"user","content":iv.REVISED_PROMPT+iv.DELIMITER+data}]})
        d=sha(control)
        a=replace(a,payload=control,payload_sha256=d,binding_id=current.identity(a.event,a.lane,d))
    payload=canonical({**cfg,"messages":[{"role":"user","content":PROMPT+iv.DELIMITER+data}]})
    need(len(payload)<=12000,"Temporal prompt payload bound")
    digest=sha(payload)
    b=replace(a,payload=payload,payload_sha256=digest,binding_id=current.identity(a.event,a.lane,digest))
    verify(a,b)
    return a,b

def verify(a,b):
    ac,av=iv.payload_parts(a,iv.REVISED_PROMPT)
    bc,bv=iv.payload_parts(b,PROMPT)
    need((a.event,a.lane)==(b.event,b.lane) and a.lane=="original_narrative","Binding scope")
    need(ac==bc and av==bv and a.binding_id!=b.binding_id,"Matched input drift")
    need(len(a.payload)<=12000 and len(b.payload)<=12000,"Payload bound")
    return {"version":VERSION,"source_input_sha256":sha(av.encode()),"payload_bytes":[len(a.payload),len(b.payload)],"payload_sha256":[a.payload_sha256,b.payload_sha256],**FLAGS}

def sidecar(view,items,draft,edition_day,view_pin):
    need(isinstance(items,list) and len(items)<=5,"Declaration count")
    need(draft is not None or not items,"Declaration without core")
    counts={};observations=[];mapping=[]
    for item in items:
        need(isinstance(item,dict) and set(item)==OBS_FIELDS|{"target"},"Declaration schema")
        target=item["target"]
        options={"core":2,**{"watch:"+str(i):1 for i in range(len(draft["watch"]))}}
        need(isinstance(target,str) and target in options,"Declaration target")
        counts[target]=counts.get(target,0)+1
        need(counts[target]<=options[target],"Target count")
        obs={k:item[k] for k in OBS_FIELDS}
        # A single declaration may reference different reader surfaces.
        # Deduplicate exact anchors for the existing sidecar, retaining links.
        if obs not in observations:observations.append(obs)
        link={"target":target,"observation_index":observations.index(obs)}
        need(link not in mapping,"Duplicate target declaration")
        mapping.append(link)
    result=temporal.project(view,observations,edition_day,view_pin)
    return {"target_links":mapping,"projection":result}

def assess(view,metadata_ids,view_pin,edition_day,b,expected_payload_sha,response,observed_binding_id,*,completion_cap=None):
    # Bad request correlation / core schema invalidates the response.
    # Bad optional declarations leave the reader draft for review, not approval.
    try:
        _,expected=prepare(view,metadata_ids,view_pin,completion_cap=completion_cap)
        need(expected==b and b.payload_sha256==expected_payload_sha and b.binding_id==observed_binding_id,"Frozen request drift")
        need(response.get("model")==current.MODEL,"Returned model mismatch")
        choices=response["choices"];need(isinstance(choices,list) and len(choices)==1,"Wrong candidate count")
        c=choices[0];need(c.get("finish_reason")=="stop","Incomplete response")
        msg=c["message"];need(msg.get("role")=="assistant" and not msg.get("tool_calls") and not msg.get("function_call") and not msg.get("refusal"),"Unexpected message")
        content=msg["content"];need(isinstance(content,str),"Missing final text")
        normalization="none"
        try:decoded=current.contract.strict_json(content)
        except json.JSONDecodeError:
            match=current.compat.FENCE.fullmatch(content)
            if match is None:raise
            decoded=current.contract.strict_json(match.group(1));normalization="single_json_markdown_fence"
        need(isinstance(decoded,dict) and set(decoded)==current.FIELDS|{"temporal_context"},"Wrong output fields")
        core=current.validate({k:decoded[k] for k in current.FIELDS},b.event)
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {"outcome":"invalid_response","error_type":type(e).__name__,**FLAGS}
    result={**core,"decoded":decoded,"normalization":normalization,**FLAGS}
    try:
        context=sidecar(view,decoded["temporal_context"],core["draft"],edition_day,view_pin)
        return {**result,"context_status":"declared_bound" if decoded["temporal_context"] else "none_declared","context":context}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {**result,"context_status":"held_invalid","context_error_type":type(e).__name__,"context":None}

class Tests(unittest.TestCase):
    def setUp(self):
        self.v=temporal.fixture()
        self.pin=sha(canonical(self.v))
        self.a,self.b=prepare(self.v,[],self.pin)
        self.original=copy.deepcopy(self.v)
        self.o={"target":"core",**temporal.obs(self.v["evidence"][0]["text"],"announced_plan","14 January 2027")}
    def run_case(self,items=(),**kwargs):
        draft=current.Tests().draft(temporal_context=list(items),**kwargs)
        return self.response(current.Tests().response(draft))
    def response(self,response,b=None,binding_id=None,pin=None):
        return assess(self.v,[],self.pin,"2026-12-29",b or self.b,pin or self.b.payload_sha256,response,binding_id or self.b.binding_id)
    def test_matched(self):
        self.assertEqual(PROMPT.replace(NEW_SCHEMA,OLD_SCHEMA),iv.REVISED_PROMPT)
        self.assertEqual(self.a,iv.prepare(self.v,[],self.pin)[1])
        self.assertEqual(verify(self.a,self.b)["source_input_sha256"],sha(iv.payload_parts(self.a,iv.REVISED_PROMPT)[1].encode()))
        self.assertEqual(self.v,self.original)
    def test_empty_context(self):
        r=self.run_case();self.assertEqual(r["context_status"],"none_declared");self.assertEqual(r["outcome"],"structurally_accepted")
    def test_valid_context_no_semantic_authority(self):
        r=self.run_case([self.o]);p=r["context"]["projection"]
        self.assertEqual(r["context_status"],"declared_bound")
        self.assertEqual(p["observations"][0]["candidate_status"],"source_declared_future_plan")
        self.assertFalse(p["observations"][0]["semantic_verified"]);self.assertFalse(r["publication_authorized"])
        self.assertEqual(r["draft"]["summary"],current.Tests().draft()["summary"])
        self.assertEqual(self.v,self.original)
    def test_duplicate_across_surfaces(self):
        r=self.run_case([self.o,{**self.o,"target":"watch:0"}],watch=["待觀察"])
        self.assertEqual(len(r["context"]["projection"]["observations"]),1)
        self.assertEqual(len(r["context"]["target_links"]),2)
    def test_invalid_anchor_held(self):
        r=self.run_case([{**self.o,"span":"fabricated"}])
        self.assertEqual(r["context_status"],"held_invalid");self.assertEqual(r["outcome"],"structurally_accepted");self.assertFalse(r["publication_authorized"])
    def test_missing_watch(self):
        self.assertEqual(self.run_case([{**self.o,"target":"watch:0"}])["context_status"],"held_invalid")
    def test_wrong_target(self):
        self.assertEqual(self.run_case([{**self.o,"target":"summary"}])["context_status"],"held_invalid")
    def test_duplicate_target(self):
        self.assertEqual(self.run_case([self.o,self.o])["context_status"],"held_invalid")
    def test_target_cap(self):
        self.assertEqual(self.run_case([self.o,{**self.o,"role":"deadline"},{**self.o,"role":"not_before"}])["context_status"],"held_invalid")
    def test_conflict(self):
        r=self.run_case([self.o,{**self.o,"role":"reported_occurred"}])
        self.assertEqual(r["context"]["projection"]["conflicting_subjects"],["workshop"])
    def test_incomplete_date(self):
        r=self.run_case([{**self.o,"date_literal":"January 2027"}])
        self.assertEqual(r["context"]["projection"]["observations"][0]["date_resolution"],"unresolved")
    def test_foreign_source(self):
        self.assertEqual(self.run_case([{**self.o,"source_id":"foreign"}])["context_status"],"held_invalid")
    def test_abstention(self):
        args={"title":"","summary":"","full_story":"","importance":"","watch":[]}
        self.assertEqual(self.run_case([],**args)["outcome"],"writer_abstained")
        self.assertEqual(self.run_case([self.o],**args)["context_status"],"held_invalid")
    def test_missing_context(self):
        self.assertEqual(self.response(current.Tests().response())["outcome"],"invalid_response")
    def test_wrong_core(self):
        self.assertEqual(self.run_case(title="")["outcome"],"invalid_response")
    def test_model_finish_and_correlation(self):
        r=current.Tests().response(current.Tests().draft(temporal_context=[]))
        self.assertEqual(self.response(r,binding_id="wrong")["outcome"],"invalid_response")
        self.assertEqual(self.response(r,pin="wrong")["outcome"],"invalid_response")
        self.assertEqual(self.response({**r,"model":"other"})["outcome"],"invalid_response")
        r["choices"][0]["finish_reason"]="length"
        self.assertEqual(self.response(r)["outcome"],"invalid_response")
    def test_metadata_anchor_rejected(self):
        v=current.Tests().fixture()
        pin=sha(canonical(v))
        ids=["SYN-S1-P2"]
        _,b=prepare(v,ids,pin)
        item={"target":"core",**temporal.obs("Official release","unknown",sid="SYN-S1",uid="SYN-S1-P2")}
        r=current.Tests().response(current.Tests().draft(temporal_context=[item]))
        self.assertEqual(assess(v,ids,pin,"2026-12-29",b,b.payload_sha256,r,b.binding_id)["context_status"],"held_invalid")
    def test_payload_bound_no_truncation(self):
        v=copy.deepcopy(self.v)
        v["evidence"][0]["text"] += " " + "a"*7700
        pin=sha(canonical(v))
        _,a=iv.prepare(v,[],pin)
        self.assertLessEqual(len(a.payload),12000)
        with self.assertRaisesRegex(ValueError,"Temporal prompt payload bound"):
            prepare(v,[],pin)
    def test_fenced_and_large_context(self):
        r=current.Tests().response(current.Tests().draft(temporal_context=[]))
        m=r["choices"][0]["message"]
        m["content"]="```json\n"+m["content"]+"\n```"
        self.assertEqual(self.response(r)["normalization"],"single_json_markdown_fence")
        self.assertEqual(self.run_case([self.o]*6)["context_status"],"held_invalid")
    def test_bad_type(self):
        r=self.response(current.Tests().response(current.Tests().draft(temporal_context={})))
        self.assertEqual(r["context_status"],"held_invalid")

if __name__=="__main__":
    unittest.main()
