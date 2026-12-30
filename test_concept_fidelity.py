"""V59.7.8a — isolated matched Writer concept fidelity experiment.
Offline preparation/assessment only. No source fetching, model calls, publication.
"""
from dataclasses import replace
import copy
import unittest

import test_edition_awareness as ea

VERSION="59.7.8a"
ORDER=("edition_aware","concept_fidelity")
iv,current=ea.iv,ea.current
need,sha,canonical=ea.need,ea.sha,ea.canonical
GUIDANCE="\n專業、制度及程序用語須保留原本概念，不要以看似相近但含義不同的詞替代。若不確定適切譯名，而該概念對理解事件重要，可保留原文名稱，並僅用材料已交代的事實作簡短、易懂的說明；避免自行補充定義。不重要的術語可省略，毋須每個名詞都保留外文。"

def prompt(day):
    return ea.prompt(day)+GUIDANCE

def prepare(view,ids,view_pin,day,*,completion_cap=10000):
    _,control=ea.prepare(view,ids,view_pin,day,completion_cap=completion_cap)
    cfg,source=iv.payload_parts(control,ea.prompt(day))
    payload=canonical({**cfg,"messages":[{"role":"user","content":prompt(day)+iv.DELIMITER+source}]})
    need(len(payload)<=12000,"Concept candidate payload bound")
    digest=sha(payload)
    candidate=replace(control,payload=payload,payload_sha256=digest,
                      binding_id=current.identity(control.event,control.lane,digest))
    verify((control,candidate),day)
    return control,candidate

def verify(bindings,day):
    need(len(bindings)==2,"Two arms required")
    a,b=bindings
    need((a.event,a.lane)==(b.event,b.lane) and a.lane=="original_narrative","Binding scope")
    ac,av=iv.payload_parts(a,ea.prompt(day))
    bc,bv=iv.payload_parts(b,prompt(day))
    need(ac==bc and av==bv and a.binding_id!=b.binding_id,"Matched input drift")
    need(ac["max_completion_tokens"]==10000,"Experimental cap drift")
    need(all(len(x.payload)<=12000 for x in bindings),"Payload bound")
    return {"version":VERSION,"event":a.event,"edition_calendar_day":day,
            "order":list(ORDER),"model":ac["model"],
            "payload_sha256":[a.payload_sha256,b.payload_sha256],
            "payload_bytes":[len(a.payload),len(b.payload)],
            "source_input_sha256":sha(av.encode()),
            "semantic_evaluation_complete":False,"publication_authorized":False}

def assess(view,ids,view_pin,day,bindings,expected_pins,arm,response,observed_binding_id):
    need(tuple(bindings)==prepare(view,ids,view_pin,day),"Frozen bindings drift")
    verify(bindings,day)
    need(tuple(x.payload_sha256 for x in bindings)==tuple(expected_pins),"Frozen pair drift")
    need(arm in ORDER,"Unknown arm")
    return current.evaluate(bindings[ORDER.index(arm)],response,observed_binding_id)

class Tests(unittest.TestCase):
    def setUp(self):
        self.v=ea.tw.temporal.fixture()
        self.pin=sha(canonical(self.v))
        self.day="2026-12-30"
        self.bindings=prepare(self.v,[],self.pin,self.day)
    def remake(self,b,mutate):
        d=current.contract.strict_json(b.payload.decode());mutate(d)
        p=canonical(d);digest=sha(p)
        return replace(b,payload=p,payload_sha256=digest,binding_id=current.identity(b.event,b.lane,digest))
    def assess(self,arm,draft,*,binding=None,pins=None):
        i=ORDER.index(arm)
        return assess(self.v,[],self.pin,self.day,self.bindings,
                      pins if pins is not None else [b.payload_sha256 for b in self.bindings],
                      arm,current.Tests().response(draft),
                      binding if binding is not None else self.bindings[i].binding_id)
    def test_only_localized_clause(self):
        a,b=self.bindings
        self.assertEqual(prompt(self.day),ea.prompt(self.day)+GUIDANCE)
        self.assertEqual(a,ea.prepare(self.v,[],self.pin,self.day,completion_cap=10000)[1])
        self.assertEqual(iv.payload_parts(a,ea.prompt(self.day)),iv.payload_parts(b,prompt(self.day)))
    def test_no_mutation(self):
        before=copy.deepcopy(self.v)
        prepare(self.v,[],self.pin,self.day)
        self.assertEqual(self.v,before)
    def test_wrong_day(self):
        with self.assertRaises(ValueError):verify(self.bindings,"2026-12-31")
    def test_config_drift(self):
        a,b=self.bindings
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d.update(temperature=0.9))),self.day)
    def test_source_drift(self):
        a,b=self.bindings
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d["messages"][0].update(content=d["messages"][0]["content"]+" extra"))),self.day)
    def test_wrong_cap(self):
        with self.assertRaises(ValueError):prepare(self.v,[],self.pin,self.day,completion_cap=None)
    def test_arms_and_pins(self):
        a,b=self.bindings
        for x in ((b,a),(a,a)):
            with self.assertRaises(ValueError):verify(x,self.day)
        with self.assertRaises(ValueError):self.assess(ORDER[1],current.Tests().draft(),pins=["0"*64,b.payload_sha256])
        r=self.assess(ORDER[1],current.Tests().draft(),binding=a.binding_id)
        self.assertEqual(r["outcome"],"invalid_response")
    def test_optional_fields_unchanged(self):
        for arm in ORDER:
            for draft in (current.Tests().draft(),current.Tests().draft(full_story="有據內容",importance="有據額外理解",watch=["可觀察發展"])):
                r=self.assess(arm,draft)
                self.assertEqual(r["outcome"],"structurally_accepted")
                self.assertFalse(r["publication_authorized"])
    def test_wrong_semantics_not_certified(self):
        r=self.assess(ORDER[1],current.Tests().draft(title="錯誤職務",summary="錯誤定義"))
        self.assertEqual(r["outcome"],"structurally_accepted")
        self.assertFalse(r["semantic_evaluation_complete"])
    def test_abstention(self):
        for arm in ORDER:
            self.assertEqual(self.assess(arm,current.Tests().draft(title="",summary=""))["outcome"],"writer_abstained")
    def test_payload_bound(self):
        v=copy.deepcopy(self.v)
        v["evidence"][0]["text"]+=" "+"a"*8400
        with self.assertRaises(ValueError):prepare(v,[],sha(canonical(v)),self.day)

if __name__=="__main__":unittest.main()
