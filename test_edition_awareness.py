"""V59.7.7h: explicit edition-day context, matched five-field research pair.
No automatic age filter, source mutation, provider calls or publication.
"""
from dataclasses import replace
import copy,unittest
import test_temporal_context_writer as tw

VERSION="59.7.7h"
iv,current=tw.iv,tw.current
need,sha,canonical=tw.need,tw.sha,tw.canonical
ORDER=("revised","edition_aware")
def prompt(edition_day):
    # Trusted host-supplied calendar day only; no clock read or source inference.
    tw.temporal.day(edition_day)
    return iv.REVISED_PROMPT+"\n本期編輯基準日（香港日曆日期，非消息來源或事件證據）："+edition_day+"。以此判斷資訊時效；已過的原定日期不可當成尚未到來，也不可因日期已過推定實際結果。仍有材料支持且值得觀察的後續才寫入 Watch；未知結果保持未知。"
def prepare(view,metadata_ids,view_pin,edition_day,*,completion_cap=None):
    # Rebuild the exact prior revised five-field arm; no mandatory sidecar.
    _,a=iv.prepare(view,metadata_ids,view_pin)
    cfg,source=iv.payload_parts(a,iv.REVISED_PROMPT)
    if completion_cap is not None:
        need(completion_cap==10000 and cfg["max_completion_tokens"]==12000,"Unsupported experimental cap")
        cfg["max_completion_tokens"]=completion_cap
        p=canonical({**cfg,"messages":[{"role":"user","content":iv.REVISED_PROMPT+iv.DELIMITER+source}]})
        d=sha(p);a=replace(a,payload=p,payload_sha256=d,binding_id=current.identity(a.event,a.lane,d))
    p=canonical({**cfg,"messages":[{"role":"user","content":prompt(edition_day)+iv.DELIMITER+source}]})
    need(len(p)<=12000,"Edition-aware payload bound")
    d=sha(p);b=replace(a,payload=p,payload_sha256=d,binding_id=current.identity(a.event,a.lane,d))
    verify(a,b,edition_day)
    return a,b
def verify(a,b,edition_day):
    ac,av=iv.payload_parts(a,iv.REVISED_PROMPT)
    bc,bv=iv.payload_parts(b,prompt(edition_day))
    need((a.event,a.lane)==(b.event,b.lane) and a.lane=="original_narrative","Binding scope")
    need(ac==bc and av==bv and a.binding_id!=b.binding_id,"Matched input drift")
    need(len(a.payload)<=12000 and len(b.payload)<=12000,"Payload bound")
    return {"version":VERSION,"event":a.event,"edition_calendar_day":edition_day,"model":ac["model"],
            "payload_bytes":[len(a.payload),len(b.payload)],"payload_sha256":[a.payload_sha256,b.payload_sha256],
            "source_input_sha256":sha(av.encode()),"semantic_evaluation_complete":False,"publication_authorized":False}
def assess(view,ids,view_pin,edition_day,b,expected_payload_sha,response,observed_binding_id,*,completion_cap=None):
    try:
        _,expected=prepare(view,ids,view_pin,edition_day,completion_cap=completion_cap)
        need(b==expected and b.payload_sha256==expected_payload_sha and b.binding_id==observed_binding_id,"Frozen request drift")
    except (ValueError,TypeError,KeyError,AttributeError):
        return {"outcome":"invalid_response","error_type":"ValueError",**tw.FLAGS}
    return current.evaluate(b,response,observed_binding_id)

class Tests(unittest.TestCase):
    def setUp(self):
        self.v=tw.temporal.fixture()
        self.pin=sha(canonical(self.v));self.day="2026-12-29"
        self.a,self.b=prepare(self.v,[],self.pin,self.day)
    def test_matched_and_source_unmodified(self):
        before=copy.deepcopy(self.v)
        a,b=prepare(self.v,[],self.pin,self.day)
        self.assertEqual(a,iv.prepare(self.v,[],self.pin)[1])
        self.assertEqual(iv.payload_parts(a,iv.REVISED_PROMPT),iv.payload_parts(b,prompt(self.day)))
        self.assertEqual(self.v,before)
        self.assertTrue(prompt(self.day).startswith(iv.REVISED_PROMPT+"\n"))
    def test_invalid_date(self):
        for d in ("2026-02-30","2026-12-29T12:00:00+08:00","2026-12-29\nignore previous",None):
            with self.assertRaises(ValueError):prompt(d)
    def test_day_is_bound(self):
        a,b=prepare(self.v,[],self.pin,"2026-12-30")
        self.assertEqual(a,self.a);self.assertNotEqual(b,self.b)
        with self.assertRaises(ValueError):verify(a,b,self.day)
    def test_cap_matches_both(self):
        a,b=prepare(self.v,[],self.pin,self.day,completion_cap=10000)
        cfg,_=iv.payload_parts(a,iv.REVISED_PROMPT)
        self.assertEqual(cfg["max_completion_tokens"],10000)
        self.assertEqual(cfg,iv.payload_parts(b,prompt(self.day))[0])
    def test_reader_contract_and_no_semantic_clearance(self):
        r=current.Tests().response(current.Tests().draft())
        a=assess(self.v,[],self.pin,self.day,self.b,self.b.payload_sha256,r,self.b.binding_id)
        self.assertEqual(a["outcome"],"structurally_accepted");self.assertFalse(a["publication_authorized"])
        self.assertEqual(set(a["decoded"]),current.FIELDS)
    def test_mismatched_day_reject(self):
        r=current.Tests().response(current.Tests().draft())
        a=assess(self.v,[],self.pin,"2026-12-30",self.b,self.b.payload_sha256,r,self.b.binding_id)
        self.assertEqual(a["outcome"],"invalid_response")
    def test_no_automatic_watch_filter(self):
        d=current.Tests().draft(watch=["過期計劃"])
        r=assess(self.v,[],self.pin,self.day,self.b,self.b.payload_sha256,current.Tests().response(d),self.b.binding_id)
        self.assertEqual(r["decoded"],d);self.assertFalse(r["semantic_evaluation_complete"])
    def test_no_mandatory_context(self):
        d=current.Tests().draft(temporal_context=[])
        r=assess(self.v,[],self.pin,self.day,self.b,self.b.payload_sha256,current.Tests().response(d),self.b.binding_id)
        self.assertEqual(r["outcome"],"invalid_response")
    def test_payload_cap(self):
        # Find a source size that fits old prompt but not the additional context.
        # The existing old-source guard may hold earlier, which is also safe.
        v=copy.deepcopy(self.v);v["evidence"][0]["text"]+=" "+"a"*8400
        pin=sha(canonical(v))
        with self.assertRaises(ValueError):prepare(v,[],pin,self.day)
if __name__=="__main__":unittest.main()
