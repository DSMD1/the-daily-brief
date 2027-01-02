import copy,json,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_writer_conversion as c
class Cases(unittest.TestCase):
    def setUp(self):
        self.writer={"run_id":"synthetic-writer","head_sha":"synthetic-head","model":c.h.provider.MODEL,"cases":[{"id":i,"block_count":5} for i in c.v.IDS],"arm":{"usage":{"totalTokenCount":100},"rows":{i:{"draft_status":"research_draft_candidate","draft":{"id":i,"decision":"draft","headline":{"text":"새로운 음악 소식","refs":[2,1]},"lead":{"text":"가상의 음악가가 새로운 앨범을 발표했다.","refs":[2,3]},"sections":[{"heading":"","text":"가상의 작품에 대한 설명이다.","refs":[4,3]},{"heading":"음악적 지향점","text":"새로운 음악에 관한 가상의 예제이다.","refs":[2,5]}]}} for i in c.v.IDS}}}
        self.seen=[]
    def obj(self):
        z={"cases":c.input_fields(self.writer)}
        for row in z["cases"]:
            for field in row["fields"]:
                if field["text"]:field["text"]="虛構音樂作品測試文字"
        return z
    def response(self,obj=None,finish="STOP"):
        return json.dumps({"candidates":[{"finishReason":finish,"content":{"parts":[{"text":json.dumps(self.obj() if obj is None else obj,ensure_ascii=False)}]}}],"usageMetadata":{"totalTokenCount":42}}).encode()
    def observe(self,request=None):
        def call(raw):self.seen.append(raw);return self.response()
        return c.observe(self.writer,request or call,"new-run","new-head")
    def test_complete_and_exact_refs(self):
        r=self.observe();self.assertEqual(r["status"],"response_reviewed");self.assertEqual(len(self.seen),1);self.assertEqual(r["new_writer_calls"],0);self.assertEqual(r["page_requests"],0)
        self.assertEqual(r["screen"]["K02"]["status"],"zh_script_candidate")
        self.assertEqual(r["rows"]["K02"]["draft"]["headline"]["refs"],[2,1]);self.assertEqual(r["rows"]["K02"]["draft"]["sections"][0]["refs"],[4,3])
        self.assertEqual(r["rows"]["K02"]["draft"]["sections"][0]["heading"],"")
        self.assertEqual(c.skeleton(r["rows"]["K02"]["draft"]),c.skeleton(self.writer["arm"]["rows"]["K02"]["draft"]))
        x=json.loads(self.seen[0]);self.assertEqual(x["generationConfig"]["maxOutputTokens"],4096)
        self.assertNotIn("refs",x["contents"][0]["parts"][0]["text"])
    def test_duplicate_or_reordered_cases(self):
        for mode in ("duplicate","reordered","missing"):
            z=self.obj()
            if mode=="duplicate":z["cases"][1]["id"]="K02"
            if mode=="reordered":z["cases"].reverse()
            if mode=="missing":z["cases"].pop()
            self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_reordered_or_missing_fields(self):
        for mode in ("reordered","missing","foreign"):
            z=self.obj();fields=z["cases"][0]["fields"]
            if mode=="reordered":fields.reverse()
            if mode=="missing":fields.pop()
            if mode=="foreign":fields[0]["field"]="other"
            self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_ref_injection(self):
        z=self.obj();z["cases"][0]["fields"][0]["refs"]=[1]
        self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_decision_change(self):
        z=self.obj();z["cases"][0]["decision"]="hold"
        self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_blank_and_empty_heading(self):
        for i,t in ((0,""),(2,"新增標題")):
            z=self.obj();z["cases"][0]["fields"][i]["text"]=t
            self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_wrong_language_detected(self):
        z={"cases":c.input_fields(self.writer)};r=self.observe(lambda raw:self.response(z))
        self.assertEqual(r["status"],"response_reviewed");self.assertEqual(r["screen"]["K02"]["status"],"wrong_language")
    def test_output_too_long(self):
        z=self.obj();z["cases"][0]["fields"][0]["text"]="中文"*60
        self.assertEqual(self.observe(lambda raw:self.response(z))["status"],"response_held")
    def test_finish_hold(self):
        self.assertEqual(self.observe(lambda raw:self.response(finish="MAX_TOKENS"))["status"],"response_held")
    def test_503_no_retry(self):
        def call(raw):self.seen.append(raw);raise HTTPError("https://example.com",503,"",None,None)
        r=self.observe(call);self.assertEqual(r["status"],"response_held");self.assertEqual(r["reason"],"http_503");self.assertEqual(len(self.seen),1)
    def test_tamper(self):
        r=self.observe();bad=copy.deepcopy(r);bad["rows"]["K02"]["draft"]["headline"]["refs"]=[1,2]
        self.assertRaises(c.q.net.Hold,c.validate,bad,self.writer)
        bad=copy.deepcopy(r);bad["source_draft_hashes"]["K02"]="0"*64;self.assertRaises(c.q.net.Hold,c.validate,bad,self.writer)
    def test_manifest(self):
        r=self.observe()
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"out";c.write(f,r,self.writer);self.assertEqual(c.verify(f,self.writer),r)
            (f/"summary.json").write_text("{}");self.assertRaises(c.q.net.Hold,c.verify,f,self.writer)
if __name__=="__main__":unittest.main()
