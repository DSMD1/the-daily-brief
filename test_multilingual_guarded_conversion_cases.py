import copy,json,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_guarded_conversion as x
class Cases(unittest.TestCase):
    def setUp(self):
        self.w=dict(run_id="writer",model=x.h.provider.MODEL,cases=[dict(id=i,block_count=3) for i in x.v.IDS],arm=dict(usage={"totalTokenCount":100},rows={}))
        self.old=dict(run_id="old",usage={"totalTokenCount":30})
        self.ledger={"cases":{}}
        for i in x.v.IDS:
            d=dict(id=i,decision="draft",headline={"text":"Alpha 소식","refs":[1]},lead={"text":"Alpha의 새 작품","refs":[2]},sections=[dict(heading="",text="Beta 작품에 대한 설명이다.",refs=[3])])
            self.w["arm"]["rows"][i]={"draft_status":"research_draft_candidate","draft":d}
            bindings=[]
            for n,(f,span,role) in enumerate([("headline","Alpha","artist"),("lead","Alpha","artist"),("section_1_text","Beta","work")],1):
                t=x.g.fields(d)[f];a=t.index(span);bindings.append(dict(id=str(n),field=f,role=role,span=span,canonical=span,start=a,end=a+len(span),basis="source_native",evidence=[1]))
            self.ledger["cases"][i]={"bindings":bindings}
        self.calls=[]
    def response_obj(self):
        z={"cases":x.input_fields(self.w,self.ledger)}
        for row in z["cases"]:
            for f in row["fields"]:
                if f["text"]:f["text"]="新聞測試內容 "+ " ".join(x.g.TOKEN.findall(f["text"]))
        return z
    def response(self,z=None,finish="STOP"):
        return x.p.encoded({"candidates":[{"finishReason":finish,"content":{"parts":[{"text":json.dumps(z or self.response_obj(),ensure_ascii=False)}]}}],"usageMetadata":{"totalTokenCount":42}})
    def observe(self,z=None):
        def request(raw):self.calls.append(raw);return self.response(z)
        return x.observe(self.w,self.old,self.ledger,request,"new","sha")
    def test_success(self):
        r=self.observe();self.assertEqual(r["status"],"response_reviewed");self.assertEqual(r["marker_counts"],{"K02":3,"K03":3});self.assertEqual(len(self.calls),1);self.assertEqual(r["narrative_screen"]["K02"]["status"],"zh_script_candidate");self.assertIn("Alpha",r["rows"]["K02"]["draft"]["headline"]["text"]);self.assertEqual(r["rows"]["K02"]["draft"]["lead"]["refs"],[2])
    def test_wire_no_names_or_refs(self):
        raw=x.wire(self.w,self.ledger);obj=json.loads(raw);prompt=obj["contents"][0]["parts"][0]["text"]
        self.assertNotIn("Alpha",prompt);self.assertNotIn("Beta",prompt);self.assertNotIn('"refs"',prompt);self.assertIn("__DBID_1001__",prompt);self.assertEqual(obj["generationConfig"]["maxOutputTokens"],4096)
    def test_missing(self):
        z=self.response_obj();z["cases"][0]["fields"][0]["text"]="新聞測試";self.assertEqual(self.observe(z)["status"],"response_held")
    def test_duplicate(self):
        z=self.response_obj();z["cases"][0]["fields"][0]["text"]+="__DBID_0001__";self.assertEqual(self.observe(z)["status"],"response_held")
    def test_cross_case(self):
        z=self.response_obj();z["cases"][0]["fields"][0]["text"]=z["cases"][1]["fields"][0]["text"];self.assertEqual(self.observe(z)["status"],"response_held")
    def test_cross_field(self):
        z=self.response_obj();z["cases"][0]["fields"][0]["text"]=z["cases"][0]["fields"][1]["text"];self.assertEqual(self.observe(z)["status"],"response_held")
    def test_empty_heading(self):
        z=self.response_obj();z["cases"][0]["fields"][2]["text"]="新增標題";self.assertEqual(self.observe(z)["status"],"response_held")
    def test_injected_refs(self):
        z=self.response_obj();z["cases"][0]["fields"][0]["refs"]=[99];self.assertEqual(self.observe(z)["status"],"response_held")
    def test_case_order(self):
        z=self.response_obj();z["cases"].reverse();self.assertEqual(self.observe(z)["status"],"response_held")
    def test_wrong_language_heuristic(self):
        z={"cases":x.input_fields(self.w,self.ledger)};r=self.observe(z);self.assertEqual(r["status"],"response_reviewed");self.assertNotEqual(r["narrative_screen"]["K02"]["status"],"zh_script_candidate")
    def test_503(self):
        def req(raw):self.calls.append(raw);raise HTTPError("https://example.invalid",503,"",None,None)
        r=x.observe(self.w,self.old,self.ledger,req,"new","sha");self.assertEqual(r["reason"],"http_503");self.assertEqual(len(self.calls),1)
    def test_incomplete(self):
        self.assertRaises(x.q.net.Hold,x.decode,self.response(finish="MAX_TOKENS"),self.w,self.ledger)
    def test_tamper(self):
        r=self.observe();r["rows"]["K02"]["draft"]["lead"]["text"]="changed";self.assertRaises(x.q.net.Hold,x.validate,r,self.w,self.old,self.ledger)
    def test_manifest(self):
        r=self.observe()
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)/"out";x.write(folder,r,self.w,self.old);self.assertEqual(x.verify(folder,self.w,self.old,self.ledger),r);(folder/"summary.json").write_text("{}");self.assertRaises(x.q.net.Hold,x.verify,folder,self.w,self.old,self.ledger)
if __name__=="__main__":unittest.main()
