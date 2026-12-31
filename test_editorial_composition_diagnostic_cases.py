import json,unittest,copy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_composition_diagnostic as d
from test_editorial_composition_pilot_cases import draft,material,response
from test_editorial_evidence_handoff_cases import ARGS
def envelope(part,finish="STOP",usage=None):
    return json.dumps({"candidates":[{"finishReason":finish,"content":{"parts":part}}],"usageMetadata":usage if usage is not None else {"totalTokenCount":123}},ensure_ascii=False).encode()
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases,cls.prior=d.freeze(*ARGS,Path(".v6029-actual"),Path(".v6030-actual"))
    def test_frozen(self):self.assertEqual(tuple(self.prior),d.h.IDS)
    def test_finish_and_usage(self):
        r,u,o=d.diagnose(envelope([{"text":"PRIVATE TEXT"}],"MAX_TOKENS"),[material("H01")]);self.assertEqual(r["stage"],"finish_reason");self.assertEqual(r["finish_reason"],"MAX_TOKENS");self.assertEqual(u["totalTokenCount"],123);self.assertFalse(o);self.assertNotIn("PRIVATE TEXT",json.dumps(r))
    def test_parts_thought_counts(self):
        r,u,o=d.diagnose(envelope([{"text":"secret reasoning","thought":True},{"text":"{}"}]),[material("H01")]);self.assertEqual(r["stage"],"parts_count");self.assertEqual(r["thought_part_count"],1);self.assertEqual(r["text_part_count"],2);self.assertNotIn("secret",json.dumps(r))
    def test_distinct_json_failures(self):
        for raw,stage,issue in [(b"{","outer_json","invalid_json"),(envelope([{"text":"{"}]),"inner_json","invalid_json"),(envelope([{"text":'{"drafts":[],"drafts":[]}'}]),"inner_json","duplicate_key")]:
            r,u,o=d.diagnose(raw,[material("H01")]);self.assertEqual((r["stage"],r["json_issue"]),(stage,issue))
    def test_schema_and_ids(self):
        for raw,stage in [(envelope([{"text":"{}"}]),"inner_schema"),(response([draft("H02")]),"foreign_id"),(response([draft("H01"),draft("H01")]),"duplicate_id")]:
            r,u,o=d.diagnose(raw,[material("H01")]);self.assertEqual(r["stage"],stage)
    def test_original_acceptance_parity(self):
        m=[material("H01"),material("H02")];x=draft("H01");x["lead"]["refs"]=[99];raw=response([x,draft("H02")])
        r,u,o=d.diagnose(raw,m);self.assertEqual(r["stage"],"accepted");self.assertEqual(r["row_reasons"],{"H01":"invalid_references","H02":"accepted"});self.assertEqual((o,u),d.w.decode(raw,m))
    def test_usage_invalid(self):
        r,u,o=d.diagnose(envelope([{"text":json.dumps({"drafts":[draft("H01")]})}],usage=[]),[material("H01")]);self.assertEqual(r["stage"],"usage_shape");self.assertFalse(o)
    def fake(self,drift=False):
        rows=[];materials=[]
        for i,old in self.prior.items():
            r={k:v for k,v in old.items() if k not in ("review","review_status")};rows.append(r);materials.append(material(i,old["body_paragraphs"]))
        if drift:rows[0]["body_sha256"]="0"*64
        return rows,materials
    def test_payload_mismatch_no_call(self):
        with patch.object(d.h,"acquire",return_value=self.fake()):
            r=d.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"payload_mismatch");self.assertEqual(r["model_calls"],0)
    def test_incomplete_no_call(self):
        with patch.object(d.h,"acquire",return_value=self.fake(True)):
            r=d.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"cohort_incomplete");self.assertEqual(r["model_calls"],0)
    def test_exact_request_diagnostic(self):
        seen=[];fake=b"synthetic exact payload"
        def request(raw):seen.append(raw);return envelope([{"text":"not json"}])
        with patch.object(d.h,"acquire",return_value=self.fake()),patch.object(d.w,"payload",return_value=fake),patch.object(d,"PAYLOAD_SHA",d.p.digest(fake)),patch.object(d,"PAYLOAD_BYTES",len(fake)):
            r=d.observe(self.cases,self.prior,None,request,"fake","fake");self.assertEqual(r["model_calls"],1);self.assertEqual(r["diagnostics"]["stage"],"inner_json");self.assertEqual(r["usage"]["totalTokenCount"],123);self.assertEqual(seen,[fake]);self.assertNotIn("not json",json.dumps(r))
            bad=copy.deepcopy(r);bad["diagnostics"]["raw_text"]="forbidden"
            with self.assertRaises(d.p.net.Hold):d.validate(bad,self.cases,self.prior)
    def test_503_once(self):
        fake=b"synthetic exact payload";calls=[]
        def request(raw):calls.append(raw);raise HTTPError("https://example.com",503,"error",None,None)
        with patch.object(d.h,"acquire",return_value=self.fake()),patch.object(d.w,"payload",return_value=fake),patch.object(d,"PAYLOAD_SHA",d.p.digest(fake)),patch.object(d,"PAYLOAD_BYTES",len(fake)):
            r=d.observe(self.cases,self.prior,None,request,"fake","fake");self.assertEqual(r["model_reason"],"http_503");self.assertEqual(len(calls),1)
    def test_valid_drafts(self):
        fake=b"synthetic exact payload"
        with patch.object(d.h,"acquire",return_value=self.fake()),patch.object(d.w,"payload",return_value=fake),patch.object(d,"PAYLOAD_SHA",d.p.digest(fake)),patch.object(d,"PAYLOAD_BYTES",len(fake)):
            r=d.observe(self.cases,self.prior,None,lambda _:response([draft(i) for i in d.h.IDS]),"fake","fake");self.assertEqual(r["model_status"],"response_reviewed");self.assertEqual(r["diagnostics"]["stage"],"accepted");self.assertEqual(d.summary(r)["draft_statuses"],{"research_draft_candidate":4})
if __name__=="__main__":unittest.main()
