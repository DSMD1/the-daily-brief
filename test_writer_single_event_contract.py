"""V58.4.4 offline single-event draft contract; no API calls or production adoption."""
import argparse
from pathlib import Path
import hashlib
import json
import re
import unittest
from dataclasses import dataclass
import test_writer_direct_source_live as live

VERSION="58.4.4"
FIELDS={"title","summary","full_story","importance","watch","relevance_days"}
OLD='每個輸入id恰好輸出一次，不新增事件。JSON格式 {"stories":[{"id":"1","title":"標題","summary":"摘要","full_story":"詳細內容","importance":"分析","watch":["後續"],"relevance_days":7}]}。'
NEW='只處理提供的單一固定事件，不新增或替換事件。只輸出一個 JSON 物件，不要輸出 id、stories、陣列或其他欄位。JSON格式 {"title":"標題","summary":"摘要","full_story":"詳細內容","importance":"分析","watch":["後續"],"relevance_days":7}。'
need=live.need
sha=lambda b:hashlib.sha256(b).hexdigest()
def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def prompt():
    need(live.PROMPT.count(OLD)==1,"Existing prompt contract drift")
    return live.PROMPT.replace(OLD,NEW)+live.writer.COMMON

@dataclass(frozen=True)
class Binding:
    event:str
    arm:str
    payload:bytes
    payload_sha256:str
    binding_id:str

def build(event,arm,view):
    need(isinstance(event,str) and bool(event.strip()) and arm in live.ARMS,"Invalid host identity")
    need(isinstance(view,dict) and set(view)=={"id","original_event","sources","evidence","editorial_cautions"} and view.get("id")==event,"View belongs to another event or has unexpected fields")
    need(isinstance(view["editorial_cautions"],list) and all(isinstance(x,str) for x in view["editorial_cautions"]),"Invalid cautions")
    need(isinstance(view.get("original_event"),str) and bool(view["original_event"].strip()),"Missing event identity")
    need(isinstance(view.get("sources"),list) and isinstance(view.get("evidence"),list),"Missing source/evidence lists")
    sources=view["sources"];units=view["evidence"]
    need(bool(sources) and bool(units),"Empty evidence")
    need(all(isinstance(s,dict) and set(s)=={"source_id","publisher","title","published_at","url"} and all(isinstance(v,str) and v for v in s.values()) for s in sources),"Unexpected source metadata")
    ids=[s["source_id"] for s in sources]
    need(all(isinstance(sid,str) and sid for sid in ids) and len(ids)==len(set(ids)),"Source identity")
    need(all(isinstance(u,dict) and set(u)=={"unit_id","source_id","text","candidate_roles","qualifications"} and all(isinstance(u[k],list) and all(isinstance(x,str) for x in u[k]) for k in ("candidate_roles","qualifications")) for u in units),"Unexpected evidence fields")
    unit_ids=[u["unit_id"] for u in units]
    need(len(unit_ids)==len(set(unit_ids)),"Duplicate evidence")
    for u in units:
        need(u["source_id"] in ids and isinstance(u["text"],str) and bool(u["text"].strip()),"Foreign/empty evidence")
        need(isinstance(u["unit_id"],str) and re.fullmatch(re.escape(u["source_id"])+r"-P[1-9][0-9]*",u["unit_id"]),"Invalid unit identity")
    model_view={k:v for k,v in view.items() if k!="id"}
    payload=canonical({"contents":[{"parts":[{"text":prompt()+"\n資料：\n"+json.dumps(model_view,ensure_ascii=False)}]}],
        "generationConfig":{"responseMimeType":"application/json","temperature":0.2,"maxOutputTokens":12000}})
    digest=sha(payload)
    bid=sha(canonical({"contract":VERSION,"event":event,"arm":arm,"payload_sha256":digest,"model":live.MODEL}))
    return Binding(event,arm,payload,digest,bid)

def strict_json(raw):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("Duplicate JSON key")
            d[k]=v
        return d
    def bad_constant(value):raise ValueError("Non-JSON constant")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad_constant)

def evaluate(binding,response,observed_binding_id):
    """Caller must retain binding from the actual synchronous request.
    Correlation is host bookkeeping, not proof of semantic identity or provider provenance.
    """
    decoded=None
    try:
        need(isinstance(binding,Binding),"Missing host binding")
        digest=sha(binding.payload)
        need(digest==binding.payload_sha256,"Payload integrity")
        bid=sha(canonical({"contract":VERSION,"event":binding.event,"arm":binding.arm,"payload_sha256":digest,"model":live.MODEL}))
        need(bid==binding.binding_id==observed_binding_id,"Request correlation mismatch")
        candidates=response["candidates"]
        need(isinstance(candidates,list) and len(candidates)==1,"Wrong candidate cardinality")
        c=candidates[0];need(c.get("finishReason")=="STOP","Incomplete response")
        decoded=strict_json("".join(p.get("text","") for p in c["content"]["parts"] if not p.get("thought")))
        need(isinstance(decoded,dict) and set(decoded)==FIELDS,"Wrong single-event output fields")
        # Host attaches the event only after exact response schema validation.
        # Delegated validator preserves all existing editorial field checks.
        draft=live.writer.validate({"stories":[{"id":binding.event,**decoded}]},binding.event)
        return {"outcome":"structurally_accepted","draft":draft,"decoded":decoded,"binding_id":binding.binding_id,
                "semantic_evaluation_complete":False,"publication_authorized":False}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as err:
        return {"outcome":"invalid_response","decoded":decoded,"error_type":type(err).__name__,
                "semantic_evaluation_complete":False,"publication_authorized":False}

class Tests(unittest.TestCase):
    def view(self,e="X01"):
        return {"id":e,"original_event":"Harbor opening","sources":[{"source_id":e+"-S1","publisher":"Example","title":"Harbor opening","published_at":"2026-12-18","url":"https://example.invalid"}],"editorial_cautions":[],
                "evidence":[{"source_id":e+"-S1","unit_id":e+"-S1-P1","text":"Harbor opened on Monday.","candidate_roles":["source_candidate"],"qualifications":[]}]}
    def binding(self,e="X01",arm="A_proxy"):return build(e,arm,self.view(e))
    def draft(self):
        return {"title":"Harbor opens","summary":"Opened Monday.","full_story":"The harbor opened on Monday.",
                "importance":"","watch":[],"relevance_days":1}
    def response(self,v=None,finish="STOP",raw=None):
        return {"candidates":[{"finishReason":finish,"content":{"parts":[{"text":raw if raw is not None else json.dumps(self.draft() if v is None else v)}]}}]}
    def assess(self,v=None,**kwargs):
        b=self.binding();return evaluate(b,self.response(v,**kwargs),b.binding_id)
    def test_host_id(self):
        x=self.assess();self.assertEqual(x["draft"]["id"],"X01");self.assertNotIn("id",x["decoded"]);self.assertFalse(x["publication_authorized"])
    def test_prompt_no_example_id(self):
        b=self.binding();txt=json.loads(b.payload)["contents"][0]["parts"][0]["text"]
        self.assertNotIn('"id":"1"',txt);self.assertNotIn('"stories":[',txt)
        self.assertNotIn('"id":',txt.split("\n資料：\n")[-1])
        self.assertEqual(json.loads(b.payload)["generationConfig"],json.loads(live.writer.payload(live.PROMPT,{"A_proxy":self.view()},"A_proxy"))["generationConfig"])
    def test_old_shape_rejected(self):
        self.assertEqual(self.assess({"stories":[{"id":"1",**self.draft()}]})["outcome"],"invalid_response")
    def test_extra_id_rejected(self):
        self.assertEqual(self.assess({"id":"X01",**self.draft()})["outcome"],"invalid_response")
    def test_list_rejected(self):
        self.assertEqual(self.assess([self.draft()])["outcome"],"invalid_response")
    def test_duplicate_key_rejected(self):
        raw=json.dumps(self.draft())[:-1]+',"title":"Other"}'
        self.assertEqual(self.assess(raw=raw)["outcome"],"invalid_response")
    def test_bad_truncated(self):
        self.assertEqual(self.assess(finish="MAX_TOKENS")["outcome"],"invalid_response")
    def test_extra_candidate_rejected(self):
        b=self.binding();r=self.response();r["candidates"]*=2
        self.assertEqual(evaluate(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_invalid_relevance_and_watch(self):
        for change in ({"relevance_days":True},{"relevance_days":31},{"watch":[""]},{"watch":["a","b","c","d"]},{"full_story":" "}):
            self.assertEqual(self.assess({**self.draft(),**change})["outcome"],"invalid_response")
    def test_cross_binding_rejected(self):
        b=self.binding();other=self.binding("X02")
        self.assertEqual(evaluate(b,self.response(),other.binding_id)["outcome"],"invalid_response")
        self.assertNotEqual(b.binding_id,self.binding(arm="D_star").binding_id)
        self.assertEqual(b.payload,self.binding(arm="D_star").payload)
    def test_tampering_rejected(self):
        b=self.binding();tampered=Binding(b.event,b.arm,b.payload+b" ",b.payload_sha256,b.binding_id)
        self.assertEqual(evaluate(tampered,self.response(),b.binding_id)["outcome"],"invalid_response")
    def test_foreign_view(self):
        with self.assertRaises(ValueError):build("X02","D_star",self.view())
    def test_foreign_evidence(self):
        v=self.view();v["evidence"][0]["source_id"]="X02-S1"
        with self.assertRaises(ValueError):build("X01","D_star",v)
    def test_no_evidence(self):
        v=self.view();v["evidence"]=[]
        with self.assertRaises(ValueError):build("X01","D_star",v)
    def test_duplicate_evidence(self):
        v=self.view();v["evidence"]*=2
        with self.assertRaises(ValueError):build("X01","D_star",v)
    def test_no_gold_fields(self):
        v=self.view();v["questions"]=["gold question"]
        with self.assertRaises(ValueError):build("X01","A_proxy",v)
    def test_semantics_not_validated(self):
        d={**self.draft(),"full_story":"Unrelated unsupported event."}
        r=self.assess(d);self.assertEqual(r["outcome"],"structurally_accepted");self.assertFalse(r["semantic_evaluation_complete"])

def preflight(path):
    raw=Path(path).read_bytes()
    need(sha(raw)=="603651377edfa8eccd16c930e66c50bf0074dd56cd12b33705d0e79285e1d3c5","Archived view pin mismatch")
    d=json.loads(raw);need(d["version"]=="58.4.3-recovery" and d["publication_authorized"] is False,"Archive identity")
    need([c["event"] for c in d["cases"]]==live.EVENTS,"Archived case census")
    bindings=[build(c["event"],a,c["views"][a]) for c in d["cases"] for a in live.ARMS]
    need(len({b.binding_id for b in bindings})==8,"Archived binding uniqueness")
    print("Eight pinned archived views bind successfully; no live drafts.",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--preflight");args=p.parse_args()
    if args.preflight:
        try:preflight(args.preflight)
        except Exception as err:print("Single-event preflight failed:",type(err).__name__,flush=True);raise SystemExit(1)
    else:unittest.main(argv=[__file__])
