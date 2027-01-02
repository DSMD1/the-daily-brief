import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_multilingual_writer_language as l
import test_multilingual_writer_recovery_cases as fx
from test_editorial_composition_pilot_cases import draft,response
class Cases(unittest.TestCase):
    def setUp(self):
        self.f=fx.Cases();self.f.setUp();self.cases=self.f.plan;self.old=self.f.old
        self.comparison=self.f.observe()
        self.f.f.calls=[];self.f.f.f.calls=[];self.seen=[]
    def request(self,raw):
        self.seen.append(raw)
        return response([draft(i) for i in l.v.IDS])
    def observe(self,request=None,get=None):return l.observe(self.cases,self.old,self.comparison,get or self.f.f.f.get,request or self.request,"newer-run","newer-head")
    def test_language_positives(self):
        for t in ("韓國音樂人 김민수 發行新專輯《New Tape》","音樂評論：김도헌 與 AKMU","音樂人介紹新作品《개화》","創作過程","專輯發行"):
            self.assertEqual(l.field_screen(t)["status"],"zh_script_candidate",t)
    def test_korean_negative(self):
        for t in ("한국 음악가가 새로운 앨범을 발표했다.","새로운 앨범이 발매되었다","音樂 한국 음악가가 새로운 앨범을 발표했다. 새로운 음악을 소개했다."):
            self.assertEqual(l.field_screen(t)["status"],"wrong_language",t)
    def test_uncertain_and_simplified(self):
        for t in ("김민수","AKMU","新","韩国音乐人发表了新专辑","音樂專輯 발매된 앨범의 새로운 소식"):
            self.assertEqual(l.field_screen(t)["status"],"review_needed",t)
    def test_field_not_aggregate(self):
        x=draft("K02");x["sections"]=[{"heading":"創作歷程","text":"한국 음악가가 새로운 앨범을 발표했다.","refs":[1]}]
        y=l.screen_row({"draft_status":"research_draft_candidate","draft":x});self.assertEqual(y["status"],"wrong_language")
        self.assertEqual(y["fields"]["headline"]["status"],"zh_script_candidate")
    def test_hold_and_optional_heading(self):
        x={"id":"K02","decision":"hold","reason":"原文不足以支持重要事實"}
        self.assertEqual(l.screen_row({"draft_status":"editorial_hold","draft":x})["status"],"zh_script_candidate")
        x=draft("K02");x["sections"]=[{"heading":"","text":"補充資料","refs":[1]}]
        y=l.screen_row({"draft_status":"research_draft_candidate","draft":x});self.assertEqual(y["status"],"zh_script_candidate");self.assertNotIn("section_1_heading",y["fields"])
        self.assertEqual(l.screen_row({"draft_status":"draft_contract_held"})["status"],"structural_hold")
    def test_complete(self):
        r=self.observe();self.assertEqual(r["status"],"response_reviewed");self.assertEqual(r["new_model_calls"],1);self.assertEqual(len(self.seen),1)
        self.assertEqual(r["baseline_wire"],l.recovery.prior_wire(self.old)["direct"])
        self.assertNotEqual(r["baseline_wire"],r["treatment_wire"])
        self.assertEqual({x["status"] for x in r["screen"].values()},{"zh_script_candidate"})
        self.assertEqual(len(self.f.f.f.calls),4)
    def test_exact_only_language_schema(self):
        _,m=l.v.acquire(self.cases,self.f.f.f.get);a,b=l.treatment(m);x,y=l.h.unique_json(a),l.h.unique_json(b)
        self.assertEqual(x["generationConfig"]["temperature"],y["generationConfig"]["temperature"])
        self.assertEqual(x["generationConfig"]["maxOutputTokens"],y["generationConfig"]["maxOutputTokens"])
        self.assertEqual(x["contents"][0]["parts"][0]["text"][len(l.v.COMMON)+1:],y["contents"][0]["parts"][0]["text"][len(l.v.COMMON+l.ADDENDUM)+1:])
        self.assertNotEqual(x["generationConfig"]["responseJsonSchema"],y["generationConfig"]["responseJsonSchema"])
    def test_drift(self):
        c=self.f.f.f.k2;self.f.f.f.pages[c["url"]]=self.f.f.f.pages[c["url"]].replace(fx.fx.PAR.encode(),(fx.fx.PAR+" 추가").encode(),1)
        x=self.observe();self.assertEqual(x["new_model_calls"],0);self.assertFalse(self.seen)
    def test_wire_mismatch(self):
        original=l.treatment
        def mutate(m):
            a,b=original(m);return a+b" ",b
        with patch.object(l,"treatment",mutate):x=self.observe()
        self.assertEqual(x["status"],"payload_mismatch");self.assertEqual(x["new_model_calls"],0)
    def test_503(self):
        def call(raw):self.seen.append(raw);raise HTTPError("https://example.com",503,"",None,None)
        x=self.observe(call);self.assertEqual(x["status"],"response_held");self.assertEqual(x["new_model_calls"],1);self.assertEqual(len(self.seen),1)
    def test_wrong_language_structural_candidate(self):
        x=draft("K02");x["lead"]["text"]="한국 음악가가 새로운 앨범을 발표했다."
        r=self.observe(lambda raw:response([x,draft("K03")]))
        self.assertEqual(r["status"],"response_reviewed");self.assertEqual(r["screen"]["K02"]["status"],"wrong_language")
    def test_manifest(self):
        x=self.observe()
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"out";l.write(f,x);self.assertEqual(l.verify(f,self.cases,self.old,self.comparison),x)
            (f/"summary.json").write_text("{}");self.assertRaises(l.q.net.Hold,l.verify,f,self.cases,self.old,self.comparison)
        bad=copy.deepcopy(x);bad["screen"]["K02"]["status"]="wrong_language";self.assertRaises(l.q.net.Hold,l.validate,bad,self.cases,self.old,self.comparison)
if __name__=="__main__":unittest.main()
