"""V59.5.1 offline canonical lead contract preparation. No request or publication path."""
import argparse
import copy
import html
import json
import re
import unittest
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
import test_fidelity_reader_critical_writer as writer
import test_fidelity_focused_verification as focused

NEED,SHA,CANON,strict_json=writer.NEED,writer.SHA,writer.CANON,writer.strict_json
VERSION="59.5.1"
FIELDS={"title","lead","body_continuation","importance","watch","relevance_days"}
LEAD="lead：寫一段同時適合首頁快速閱讀及完整文章開首的獨立導言，交代核心事實、關鍵範圍、必要限定條件與有價值的資訊；保留消息歸因及確定程度。約80–150字只作參考，不為字數犧牲重要資訊或加入重複文字。不使用小標題或多段，不預告讀者點擊。這段會原樣用於首頁及文章開首，不另寫 summary。"
CONTINUATION="body_continuation：從 lead 之後接續撰寫完整原創綜合解說，不另寫導言、不重複 lead 的整段或單純改寫其資訊。lead 與續文合計約500–1200字或更長只作參考，非最低或最高字數；不要刪除重要的有據細節或為字數加入空泛句子。按事件需要自然分段，以兩個換行符分隔；較複雜事件可使用獨立小段介紹事件經過、原因、背景、數據、各方立場及已知與未知部分。各來源說法不一時明確歸因。來源有限時提供實際可支持的內容，明確說明缺失，不假裝有全文。若沒有值得補充的有據資訊，可用空字串，不為完整形式而虛構或重複。"
OLD_SHAPE='{"title":"標題","summary":"摘要","full_story":"詳細內容","importance":"分析","watch":["後續"],"relevance_days":7}'
NEW_SHAPE='{"title":"標題","lead":"共用導言","body_continuation":"接續的正文","importance":"分析","watch":["後續"],"relevance_days":7}'
PAYLOAD_SHA="feef69088b0d8e90003813e69654d102ddd9888c8818e9e993e0baf5074aa7c3"
BINDING="dd4e67ccab33373d85ed3321a1240abe89bb10b524ad7418368c070d4da33386"
PAYLOAD_BYTES=12593
PRIOR_MANIFEST="772fb120c1ae1f4d93cc487dac8ad8357b167c8fc7451315fa3550751c2cc8cc"
PRIOR_FILES={"lead-private.json":("7a43f5592463830b3850b34926fb22a909d4c96b103b5e927fc7530d4788c9d4",38400),
             "lead-summary.json":("78a03440ab3e22e777a44b0532b0be35834e0eb632ac5ded3142cff3f102b011",2346)}
PINS={"test_fidelity_shared_lead.py":"1387de7ee80085a0da25be16e415725f0262c7b2",
      "test_fidelity_focused_verification.py":"5aefba65ba2a7b750041ece1c35405da64d08691"}
MARKER="\n資料：\n"
@dataclass(frozen=True)
class Candidate:
    event:str
    baseline_binding_id:str
    baseline_payload_sha256:str
    payload:bytes
    payload_sha256:str
    binding_id:str

def transform(base):
    writer.exact_binding(base)
    req=strict_json(base.payload.decode())
    prompt,sep,source=req["messages"][0]["content"].partition(MARKER)
    NEED(sep==MARKER and source and len(req["messages"])==1,"Original source separator")
    lines=prompt.split("\n")
    NEED(sum(x.startswith("summary：") for x in lines)==sum(x.startswith("full_story：") for x in lines)==1 and prompt.count(OLD_SHAPE)==1,"Original writing contract drift")
    new="\n".join(LEAD if x.startswith("summary：") else CONTINUATION if x.startswith("full_story：") else x for x in lines).replace(OLD_SHAPE,NEW_SHAPE)
    req["messages"][0]["content"]=new+sep+source
    payload=CANON(req);digest=SHA(payload)
    binding=SHA(CANON({"version":VERSION,"event":base.original.event,"baseline_binding_id":base.binding_id,"payload_sha256":digest}))
    return Candidate(base.original.event,base.binding_id,base.payload_sha256,payload,digest,binding)

def exact(b):
    NEED(isinstance(b,Candidate) and b.event==writer.EVENT and b.baseline_binding_id==writer.BINDING and b.baseline_payload_sha256==writer.PAYLOAD_SHA and
         len(b.payload)==PAYLOAD_BYTES and SHA(b.payload)==b.payload_sha256==PAYLOAD_SHA and b.binding_id==BINDING,"Frozen canonical lead binding")
    return b

def preflight(root,source,prepared,actual,assessment,prior,replay):
    NEED(all(writer.anchors.capture.discovery.git_blob(root/p)==v for p,v in PINS.items()),"Prior reviewed dependency drift")
    m,files=writer.pinned(prior,PRIOR_MANIFEST,PRIOR_FILES)
    NEED(m["run_id"]=="51794908261" and m["head_sha"]=="d776bc4de300ffb9496db3aa096ab63e516dc4a3" and m["publication_authorized"] is False and (prior/"run-id.txt").read_text()==m["run_id"]+"\n","Prior actual identity")
    NEED(all((prior/f).read_bytes()==(replay/f).read_bytes() for f in PRIOR_FILES),"Exact comparison replay")
    NEED(files["lead-summary.json"]["originals_unchanged"] is True and not files["lead-summary.json"]["automatic_replacement_authorized"],"Existing negative result")
    focused.preflight(root,source,prepared,actual,assessment)
    base,scope=writer.preflight(root,source,prepared)
    b=exact(transform(base))
    old=strict_json(base.payload.decode());new=strict_json(b.payload.decode())
    NEED({k:v for k,v in old.items() if k!="messages"}=={k:v for k,v in new.items() if k!="messages"},"Provider configuration drift")
    NEED(old["messages"][0]["content"].partition(MARKER)[2]==new["messages"][0]["content"].partition(MARKER)[2],"Source unchanged")
    NEED(all(x not in b.payload.decode() for x in ("critical_anchors","supported_controls","assessment_scope","support_unit_ids","critical_fact_reference","expected_private","manual_disposition","literal_body_opening")),"Private assessment leakage")
    return b,scope

def project(b,parsed):
    """Lossless legacy-shaped projection, not permission to publish or rank."""
    exact(b)
    NEED(isinstance(parsed,dict) and set(parsed)==FIELDS,"Wrong canonical fields")
    lead,continuation=parsed["lead"],parsed["body_continuation"]
    NEED(isinstance(lead,str) and lead.strip() and lead==lead.strip() and not re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]",lead),"Lead must be one exact nonempty paragraph")
    NEED(isinstance(continuation,str) and continuation==continuation.strip() and not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029]",continuation),"Continuation separators")
    NEED(not continuation or all(p.strip() for p in continuation.split("\n\n")),"Empty continuation paragraph")
    # Conservative exact-duplication signal only; no automatic deletion or semantic judgment.
    repeat=bool(continuation and lead in continuation)
    full=lead+("\n\n"+continuation if continuation else "")
    legacy={"id":b.event,"title":parsed["title"],"summary":lead,"full_story":full,"importance":parsed["importance"],
            "watch":copy.deepcopy(parsed["watch"]),"relevance_days":parsed["relevance_days"]}
    validated=writer.anchors.contract.live.writer.validate({"stories":[legacy]},b.event)
    NEED(validated["summary"]==validated["full_story"].split("\n\n",1)[0]==lead,"Shared identity")
    return {"draft":validated,"lead_sha256":SHA(lead.encode()),"continuation_sha256":SHA(continuation.encode()),
            "exact_lead_repeated_in_continuation":repeat,"continuation_present":bool(continuation),
            "disposition":"held_exact_duplicate" if repeat else "held_lead_only" if not continuation else "held_pending_semantic_review",
            "semantic_evaluation_complete":False,"rank_authorized":False,"catchup_authorized":False,"publication_authorized":False}

def assess(b,response,observed_binding):
    """Native response plus one exact JSON-labelled fence; never invoke an API."""
    exact(b)
    normalization="none"
    try:
        NEED(observed_binding==b.binding_id and response.get("model")==writer.adapter.MODEL,"Model/request correlation")
        choices=response["choices"];NEED(isinstance(choices,list) and len(choices)==1,"Response cardinality")
        c=choices[0];NEED(c.get("finish_reason")=="stop","Incomplete response")
        msg=c["message"];NEED(msg.get("role")=="assistant" and not msg.get("tool_calls") and not msg.get("function_call") and not msg.get("refusal"),"Unexpected message")
        content=msg["content"];NEED(isinstance(content,str),"Missing text")
        try:parsed=strict_json(content)
        except json.JSONDecodeError:
            m=writer.compat.FENCE.fullmatch(content);NEED(m is not None,"Unexpected JSON envelope")
            parsed=strict_json(m.group(1));normalization="single_json_markdown_fence"
        return {"outcome":"structurally_accepted","normalization":normalization,"decoded":parsed,**project(b,parsed)}
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,UnicodeError) as e:
        return {"outcome":"invalid_response","error_type":type(e).__name__,"normalization":normalization,"semantic_evaluation_complete":False,"publication_authorized":False}

def render_shadow(result):
    """Synthetic private rendering contract only; not production UI integration."""
    d=result["draft"]
    NEED(result["publication_authorized"] is False and d["summary"]==d["full_story"].split("\n\n",1)[0] and SHA(d["summary"].encode())==result["lead_sha256"],"Shadow-only identity")
    esc=lambda x:html.escape(x,quote=True)
    home='<article><h2>'+esc(d["title"])+'</h2><p data-field="lead">'+esc(d["summary"])+'</p></article>'
    story='<article><h1>'+esc(d["title"])+'</h1>'+''.join('<p data-field="'+('lead' if i==0 else 'continuation')+'">'+esc(p)+'</p>' for i,p in enumerate(d["full_story"].split("\n\n")))+'</article>'
    return home,story

class ReadLead(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True);self.leads=[];self.current=None;self.feed(text);self.close()
    def handle_starttag(self,tag,attrs):
        if tag=="p" and ("data-field","lead") in attrs:self.current=[]
    def handle_data(self,data):
        if self.current is not None:self.current.append(data)
    def handle_endtag(self,tag):
        if tag=="p" and self.current is not None:self.leads.append("".join(self.current));self.current=None

def assemble(b,scope):
    return ({"version":VERSION,"event":b.event,"baseline_writer_run":focused.WRITER_RUN,"prior_comparison_run":"51794908261",
             "baseline_binding_id":b.baseline_binding_id,"baseline_payload_sha256":b.baseline_payload_sha256,
             "candidate_binding_id":b.binding_id,"candidate_payload_sha256":b.payload_sha256,"candidate_payload_bytes":len(b.payload),
             **scope,"model":writer.adapter.MODEL,"source_requests":0,"model_requests":0,"writer_authorized":False,
             "semantic_evaluation_complete":False,"publication_authorized":False,"production_changed":False,
             "scope":"matched_known_case_preparation_no_live_output"},
            {"version":VERSION,"candidate_payload":b.payload.decode(),"candidate_binding_id":b.binding_id,"candidate_payload_sha256":b.payload_sha256,
             "baseline_binding_id":b.baseline_binding_id,"baseline_payload_sha256":b.baseline_payload_sha256,"writer_authorized":False,"publication_authorized":False})

class Tests(unittest.TestCase):
    b=None
    def fixture(self):
        return {"title":"Fixture","lead":"測試導言 & <script>內容</script>。","body_continuation":"接續第一段。\n\n接續第二段。","importance":"條件式分析。","watch":["觀察"],"relevance_days":7}
    def response(self,parsed=None,raw=None):
        return {"model":writer.adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":raw if raw is not None else json.dumps(self.fixture() if parsed is None else parsed,ensure_ascii=False)}}]}
    def check(self,p=None,raw=None):return assess(self.b,self.response(p,raw),self.b.binding_id)
    def test_exact_binding(self):self.assertEqual(exact(self.b),self.b)
    def test_native_projection(self):
        p=self.fixture();r=self.check(p);self.assertEqual(r["outcome"],"structurally_accepted");self.assertEqual(r["draft"]["summary"],p["lead"]);self.assertEqual(r["draft"]["full_story"],p["lead"]+"\n\n"+p["body_continuation"])
    def test_exact_render(self):
        p=self.fixture();home,story=render_shadow(self.check(p))
        self.assertEqual(ReadLead(home).leads,ReadLead(story).leads);self.assertEqual(ReadLead(home).leads,[p["lead"]]);self.assertNotIn("<script>",home)
    def test_tampered_shadow_not_rendered(self):
        r=self.check();r["draft"]["summary"]="changed";r["draft"]["full_story"]="changed"
        with self.assertRaises(ValueError):render_shadow(r)
    def test_fence(self):self.assertEqual(self.check(raw="\x60\x60\x60json\n"+json.dumps(self.fixture())+"\n\x60\x60\x60")["normalization"],"single_json_markdown_fence")
    def test_reject_prose_fence(self):self.assertEqual(self.check(raw="draft\n\x60\x60\x60json\n"+json.dumps(self.fixture())+"\n\x60\x60\x60")["outcome"],"invalid_response")
    def test_legacy_output_rejected(self):
        p=self.fixture();p["summary"]=p.pop("lead");p["full_story"]=p.pop("body_continuation");self.assertEqual(self.check(p)["outcome"],"invalid_response")
    def test_extra_fields(self):
        for k in ("id","summary","full_story","sources","publication_authorized"):
            self.assertEqual(self.check({**self.fixture(),k:"x"})["outcome"],"invalid_response")
    def test_missing_fields(self):
        for k in FIELDS:
            p=self.fixture();del p[k];self.assertEqual(self.check(p)["outcome"],"invalid_response")
    def test_duplicate_json(self):self.assertEqual(self.check(raw=json.dumps(self.fixture())[:-1]+',"lead":"other"}')["outcome"],"invalid_response")
    def test_lead_boundaries(self):
        for t in ("","  "," lead","lead ","a\nb","a\r\nb","a\u2028b","a\u2029b","a\x00b","a\tb",123):
            self.assertEqual(self.check({**self.fixture(),"lead":t})["outcome"],"invalid_response")
    def test_body_boundaries(self):
        for t in (" "," x","x ","a\r\nb","a\n\n\n\nb","a\x00b","a\tb",123):
            self.assertEqual(self.check({**self.fixture(),"body_continuation":t})["outcome"],"invalid_response")
    def test_empty_body_hold(self):
        p={**self.fixture(),"body_continuation":""};r=self.check(p);self.assertEqual(r["disposition"],"held_lead_only");self.assertEqual(r["draft"]["summary"],r["draft"]["full_story"])
    def test_exact_repeat_held_without_rewrite(self):
        p=self.fixture();p["body_continuation"]="背景。\n\n"+p["lead"];r=self.check(p)
        self.assertEqual(r["disposition"],"held_exact_duplicate");self.assertTrue(r["draft"]["full_story"].endswith(p["lead"]))
    def test_no_semantic_duplicate_claim(self):
        p={**self.fixture(),"lead":"甲開幕。","body_continuation":"甲正式開幕。"};r=self.check(p)
        self.assertFalse(r["exact_lead_repeated_in_continuation"]);self.assertFalse(r["semantic_evaluation_complete"])
    def test_legacy_metadata_validation(self):
        for delta in ({"relevance_days":True},{"relevance_days":90},{"watch":[""]},{"watch":["a","b","c","d"]},{"title":" "},{"importance":None}):
            self.assertEqual(self.check({**self.fixture(),**delta})["outcome"],"invalid_response")
    def test_no_authority(self):
        r=self.check();self.assertEqual(r["disposition"],"held_pending_semantic_review")
        self.assertFalse(any(r[k] for k in ("semantic_evaluation_complete","rank_authorized","catchup_authorized","publication_authorized")))
    def test_no_mutation(self):
        p=self.fixture();q=copy.deepcopy(p);r=self.check(p);r["draft"]["watch"].append("x");self.assertEqual(p,q)
    def test_wrong_model_or_binding(self):
        response=self.response();response["model"]="other";self.assertEqual(assess(self.b,response,self.b.binding_id)["outcome"],"invalid_response")
        self.assertEqual(assess(self.b,self.response(),"0"*64)["outcome"],"invalid_response")
    def test_truncated_or_tool(self):
        r=self.response();r["choices"][0]["finish_reason"]="length";self.assertEqual(assess(self.b,r,self.b.binding_id)["outcome"],"invalid_response")
        r=self.response();r["choices"][0]["message"]["tool_calls"]=[{}];self.assertEqual(assess(self.b,r,self.b.binding_id)["outcome"],"invalid_response")
    def test_multiple_choices(self):
        r=self.response();r["choices"]*=2;self.assertEqual(assess(self.b,r,self.b.binding_id)["outcome"],"invalid_response")
    def test_preserve_nonlead_fields(self):
        p=self.fixture();d=self.check(p)["draft"]
        for k in ("title","importance","watch","relevance_days"):self.assertEqual(d[k],p[k])
    def test_payload_tamper(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):exact(replace(self.b,payload=b"changed"))
    def test_no_answer_leakage(self):
        for x in ("critical_anchors","supported_controls","literal_body_opening","expected_private","manual_disposition"):
            self.assertNotIn(x,self.b.payload.decode())

def main():
    p=argparse.ArgumentParser()
    for name in ("source","prepared","actual","assessment","prior","replay","output"):
        p.add_argument("--"+name,type=Path,required=name!="output")
    p.add_argument("--self-test",action="store_true");a=p.parse_args()
    b,scope=preflight(Path("."),a.source,a.prepared,a.actual,a.assessment,a.prior,a.replay)
    if a.self_test:
        Tests.b=b
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        if not result.wasSuccessful():raise SystemExit(1)
    s,private=assemble(b,scope)
    if a.output:
        a.output.mkdir(parents=True,exist_ok=False)
        for name,obj in (("canonical-summary.json",s),("canonical-packet-private.json",private)):
            (a.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(s,ensure_ascii=False))
if __name__=="__main__":main()
