import copy,json,unittest
from unittest.mock import patch
from urllib.error import HTTPError
import test_multilingual_accuracy_audit as a
class Cases(unittest.TestCase):
    def setUp(self):
        self.materials=[dict(id=i,publisher="Example",paragraphs=[dict(number=1,text="Fiction A"),dict(number=2,text="Fiction B")]) for i in a.v.IDS]
        self.rows=[dict(id=m["id"],status="bound",robots_requests=1,page_requests=1,robots_status="allowed",reason=None,block_count=2,block_hashes=[a.q.digest(b["text"].encode()) for b in m["paragraphs"]]) for m in self.materials]
        self.cases=[({"id":i},{},{}) for i in a.v.IDS]
        self.writer=dict(model=a.h.provider.MODEL,cases=self.rows)
        self.converted=dict(run_id="old",rows={i:{"draft":dict(id=i,decision="draft",headline={"text":"Example 研究結果","refs":[1]},lead={"text":"虛構研究","refs":[2]},sections=[])} for i in a.v.IDS})
        self.z={"cases":[dict(id=i,fields=[dict(field="headline",claims=[dict(span="研究結果",source_status="supported",support=[2],reason="測試")],identities=[dict(span="Example",status="exact",evidence=[],reason="媒體名稱")]),dict(field="lead",claims=[dict(span="虛構研究",source_status="unsupported",support=[],reason="測試")],identities=[])]) for i in a.v.IDS]}
    def verify(self):return a.validate_audit(self.z,self.writer,self.converted)
    def test_source_vs_local(self):
        self.verify();s=a.counts(self.z,self.converted)["K02"];self.assertEqual(s["source_status"]["supported"],1);self.assertEqual(s["reference_coverage"]["none_required"],1)
    def test_wire_blind(self):
        raw=a.wire(self.materials,self.writer,self.converted);self.assertNotIn(a.b.MAP_PIN.encode(),raw);self.assertNotIn(b"manual",raw);self.assertIn(b"Fiction A",raw);self.assertIn(b'"maxOutputTokens": 6144',raw)
    def test_changed_source(self):
        self.materials[0]["paragraphs"][0]["text"]="changed";self.assertRaises(a.q.net.Hold,a.wire,self.materials,self.writer,self.converted)
    def test_span_not_in_field(self):
        self.z["cases"][0]["fields"][0]["claims"][0]["span"]="invented";self.assertRaises(a.q.net.Hold,self.verify)
    def test_invalid_ref(self):
        self.z["cases"][0]["fields"][0]["claims"][0]["support"]=[3];self.assertRaises(a.q.net.Hold,self.verify)
    def test_unsupported_with_ref(self):
        self.z["cases"][0]["fields"][1]["claims"][0]["support"]=[1];self.assertRaises(a.q.net.Hold,self.verify)
    def test_missing_field(self):
        self.z["cases"][0]["fields"].pop();self.assertRaises(a.q.net.Hold,self.verify)
    def test_wrong_case(self):
        self.z["cases"].reverse();self.assertRaises(a.q.net.Hold,self.verify)
    def test_duplicate_span(self):
        f=self.z["cases"][0]["fields"][0];f["claims"].append(copy.deepcopy(f["claims"][0]));self.assertRaises(a.q.net.Hold,self.verify)
    def test_incomplete_finish(self):
        raw=a.p.encoded({"candidates":[{"finishReason":"MAX_TOKENS","content":{"parts":[{"text":json.dumps(self.z)}]}}]});self.assertRaises(a.q.net.Hold,a.decode,raw,self.writer,self.converted)
    def test_one_call(self):
        calls=[]
        def request(raw):
            calls.append(raw);return a.p.encoded({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps(self.z)}]}}],"usageMetadata":{"totalTokenCount":20}})
        with patch.object(a.v,"acquire",return_value=(self.rows,self.materials)),patch.object(a.v,"expected_hashes",side_effect=[x["block_hashes"] for x in self.rows]):
            r=a.observe(self.cases,self.writer,self.converted,None,request,"new","sha")
        self.assertEqual(len(calls),1);self.assertEqual(r["status"],"response_reviewed")
    def test_source_hold_zero_call(self):
        rows=copy.deepcopy(self.rows);rows[0].update(status="held",reason="qualification_or_exact_binding_held");rows[0].pop("block_count");rows[0].pop("block_hashes")
        with patch.object(a.v,"acquire",return_value=(rows,self.materials[1:])),patch.object(a.v,"expected_hashes",return_value=rows[1]["block_hashes"]):
            r=a.observe(self.cases,self.writer,self.converted,None,lambda _:self.fail("unexpected call"),"new","sha")
        self.assertEqual(r["new_model_calls"],0)
    def test_503_no_retry(self):
        calls=[]
        def request(raw):
            calls.append(raw);raise HTTPError("https://example.invalid",503,"test",{},None)
        with patch.object(a.v,"acquire",return_value=(self.rows,self.materials)),patch.object(a.v,"expected_hashes",side_effect=[x["block_hashes"] for x in self.rows]):
            r=a.observe(self.cases,self.writer,self.converted,None,request,"new","sha")
        self.assertEqual(len(calls),1);self.assertEqual(r["reason"],"http_503")
if __name__=="__main__":unittest.main()
