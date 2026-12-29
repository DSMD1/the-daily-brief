"""V59.7.5a: isolated current-vs-revised five-field Writer prompt trial.
Offline only: no acquisition, provider request, retries, archive or publication.
"""
from dataclasses import replace
import copy
import json
import unittest

import test_autonomous_editorial_contract as current
import test_autonomous_editorial_pair as prior

VERSION="59.7.5a"
ORDER=("current","revised")
need,sha,canonical=current.need,current.sha,current.canonical
DELIMITER="\n資料：\n"
# Replace only two localized clauses; retain the whole original contract and schema.
OLD_CORE="以實際有據的資訊為準，不需要逐項套用固定措辭。"
NEW_CORE="以實際有據的資訊為準，不需要逐項套用固定措辭。摘要須說清楚事件真正涉及的對象、行動和結果或狀態；若省略某項身份、適用範圍或條件會令只讀摘要的人誤解，便把它寫進摘要，不要留待內文才澄清。"
OLD_VALUE="最後獨立重讀標題、摘要及各可選段落；刪除無法從本次材料支持的內容，而非用背景知識填空。"
NEW_VALUE="最後獨立重讀標題和摘要，再把各可選段落當作同一篇文章檢查：每段應提供尚未交代而又值得讀的資訊或理解；如果 Why 只是重述已說過的事實或背景，便留空。保留有用而有據的詳細背景及實際安排，不為縮短而刪除；Watch 只寫具體可觀察的發展，準確區分意向、已發生的事、條件或期限。刪除無法從本次材料支持的內容，而非用背景知識填空。"
need(current.PROMPT.count(OLD_CORE)==current.PROMPT.count(OLD_VALUE)==1,"Original prompt drift")
REVISED_PROMPT=current.PROMPT.replace(OLD_CORE,NEW_CORE).replace(OLD_VALUE,NEW_VALUE)

def payload_parts(binding,prompt):
    need(isinstance(binding,current.Binding) and sha(binding.payload)==binding.payload_sha256 and
         current.identity(binding.event,binding.lane,binding.payload_sha256)==binding.binding_id,"Binding drift")
    cfg=current.contract.strict_json(binding.payload.decode())
    messages=cfg.pop("messages")
    need(isinstance(messages,list) and len(messages)==1 and set(messages[0])=={"role","content"} and messages[0]["role"]=="user","Prompt message drift")
    content=messages[0]["content"]
    prefix=prompt+DELIMITER
    need(content.startswith(prefix),"Unexpected prompt")
    return cfg,content[len(prefix):]

def prepare(view,metadata_ids,expected_view_sha):
    # Historical D_star is not an experimental arm here. Reuse prior validated
    # original-reading input build and take its unchanged five-field candidate.
    _,control=prior.prepare(view,metadata_ids,expected_view_sha)
    cfg,source_bytes=payload_parts(control,current.PROMPT)
    revised_payload=canonical({**cfg,"messages":[{"role":"user","content":REVISED_PROMPT+DELIMITER+source_bytes}]})
    need(len(revised_payload)<=12000,"Revised payload bound")
    digest=sha(revised_payload)
    revised=replace(control,payload=revised_payload,payload_sha256=digest,
                    binding_id=current.identity(control.event,control.lane,digest))
    verify((control,revised))
    return control,revised

def verify(bindings):
    need(len(bindings)==2,"Two arms required")
    a,b=bindings
    need((a.event,a.lane)==(b.event,b.lane) and a.lane=="original_narrative","Event or lane drift")
    need(a.binding_id!=b.binding_id and a.payload_sha256!=b.payload_sha256,"Identical arms")
    need(all(len(x.payload)<=12000 for x in bindings),"Payload bound")
    ac,av=payload_parts(a,current.PROMPT);bc,bv=payload_parts(b,REVISED_PROMPT)
    need(ac==bc and av==bv,"Non-prompt input/config changed")
    # Same byte-exact serialized source material, metadata and qualifications.
    return {"version":VERSION,"event":a.event,"order":list(ORDER),
            "payload_sha256":[x.payload_sha256 for x in bindings],"payload_bytes":[len(x.payload) for x in bindings],
            "source_input_sha256":sha(av.encode()),"model":ac["model"],"prompt_sha256":[sha(x.encode()) for x in (current.PROMPT,REVISED_PROMPT)],
            "semantic_evaluation_complete":False,"publication_authorized":False}

def assess(bindings,expected_pins,arm,response,observed_binding_id):
    verify(bindings)
    need(tuple(b.payload_sha256 for b in bindings)==tuple(expected_pins),"Frozen pair drift")
    need(arm in ORDER,"Unknown arm")
    b=bindings[ORDER.index(arm)]
    return current.evaluate(b,response,observed_binding_id)

class Tests(unittest.TestCase):
    def fixture(self):
        v=current.Tests().fixture()
        return v,["SYN-S1-P2"],sha(canonical(v))
    def pair(self):
        return prepare(*self.fixture())
    def remake(self,b,fn):
        data=current.contract.strict_json(b.payload.decode())
        fn(data)
        payload=canonical(data);digest=sha(payload)
        return replace(b,payload=payload,payload_sha256=digest,binding_id=current.identity(b.event,b.lane,digest))
    def result(self,arm,draft):
        p=self.pair()
        return assess(p,[b.payload_sha256 for b in p],arm,current.Tests().response(draft),p[ORDER.index(arm)].binding_id)
    def test_prompt_scope(self):
        self.assertEqual(REVISED_PROMPT.replace(NEW_CORE,OLD_CORE).replace(NEW_VALUE,OLD_VALUE),current.PROMPT)
        self.assertNotEqual(REVISED_PROMPT,current.PROMPT)
    def test_control_is_unchanged(self):
        v,ids,pin=self.fixture()
        self.assertEqual(self.pair()[0],current.build(v,"original_narrative",ids)[1])
    def test_matched_inputs(self):
        a,b=self.pair();ac,av=payload_parts(a,current.PROMPT);bc,bv=payload_parts(b,REVISED_PROMPT)
        self.assertEqual((ac,av),(bc,bv))
        self.assertEqual(verify((a,b))["source_input_sha256"],sha(av.encode()))
    def test_nonmutating(self):
        v,ids,pin=self.fixture();before=copy.deepcopy(v);prepare(v,ids,pin);self.assertEqual(v,before)
    def test_source_pin_drift(self):
        v,ids,pin=self.fixture();v["evidence"][0]["text"]+=" changed"
        with self.assertRaises(ValueError):prepare(v,ids,pin)
    def test_changed_config(self):
        a,b=self.pair()
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d.update(temperature=0.9))))
    def test_changed_data(self):
        a,b=self.pair()
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d["messages"][0].update(content=d["messages"][0]["content"]+" altered"))))
    def test_swapped_or_duplicate(self):
        a,b=self.pair()
        for p in ((b,a),(a,a)):
            with self.assertRaises(ValueError):verify(p)
    def test_wrong_pin_or_arm(self):
        a,b=self.pair();r=current.Tests().response()
        for pins,arm in ((["0"*64,b.payload_sha256],"current"),([a.payload_sha256,b.payload_sha256],"D_star")):
            with self.assertRaises(ValueError):assess((a,b),pins,arm,r,a.binding_id)
    def test_wrong_binding(self):
        a,b=self.pair()
        self.assertEqual(assess((a,b),[a.payload_sha256,b.payload_sha256],"revised",current.Tests().response(),a.binding_id)["outcome"],"invalid_response")
    def test_empty_and_rich_are_allowed(self):
        for arm in ORDER:
            for draft in (current.Tests().draft(),current.Tests().draft(full_story="有據細節",importance="有據額外理解",watch=["可觀察後續"])):
                result=self.result(arm,draft)
                self.assertEqual(result["outcome"],"structurally_accepted")
                self.assertFalse(result["publication_authorized"])
    def test_abstention_and_partial_core(self):
        for arm in ORDER:
            self.assertEqual(self.result(arm,current.Tests().draft(title="",summary=""))["outcome"],"writer_abstained")
            self.assertEqual(self.result(arm,current.Tests().draft(title=""))["outcome"],"invalid_response")
    def test_semantic_errors_not_auto_approved(self):
        for arm in ORDER:
            r=self.result(arm,current.Tests().draft(title="港口已開放",importance="港口已開放"))
            self.assertEqual(r["outcome"],"structurally_accepted")
            self.assertFalse(r["semantic_evaluation_complete"])
            self.assertFalse(r["publication_authorized"])
    def test_payload_bound(self):
        v,ids,pin=self.fixture();v["evidence"][0]["text"]+="x"*12000
        with self.assertRaises(ValueError):prepare(v,ids,sha(canonical(v)))

if __name__=="__main__":unittest.main()
