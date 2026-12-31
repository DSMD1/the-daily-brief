import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_composition_pilot as w
from test_editorial_evidence_handoff_cases import ARGS
def response(items):
    return json.dumps({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps({"drafts":items},ensure_ascii=False)}]}}],"usageMetadata":{"totalTokenCount":111}}).encode()
def draft(i):
    return dict(id=i,decision="draft",headline={"text":"研究標題","refs":[1]},lead={"text":"測試導語","refs":[2]},sections=[])
def material(i,n=2):
    return dict(id=i,paragraphs=[{"number":j,"text":"Source material "+str(j)} for j in range(1,n+1)],questions=[])
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases,cls.prior=w.freeze(*ARGS,Path(".v6029-actual"))
    def test_frozen(self):self.assertEqual(tuple(self.prior),w.h.IDS)
    def test_short_and_sections(self):
        m=material("H01");x=draft("H01")
        for sections in ([],[{"heading":"","text":"額外細節","refs":[2]}]):
            x["sections"]=sections;r,_=w.decode(response([x]),[m]);self.assertEqual(r["H01"]["draft_status"],"research_draft_candidate")
    def test_hold(self):
        r,_=w.decode(response([{"id":"H01","decision":"hold","reason":"材料不足"}]),[material("H01")]);self.assertEqual(r["H01"]["draft_status"],"editorial_hold")
    def test_invalid_refs_held_locally(self):
        x=draft("H01");x["lead"]["refs"]=[3]
        r,_=w.decode(response([x,draft("H02")]),[material("H01"),material("H02")]);self.assertEqual(r["H01"]["draft_status"],"draft_contract_held");self.assertEqual(r["H02"]["draft_status"],"research_draft_candidate")
    def test_foreign_duplicate(self):
        for items in ([draft("H02")],[draft("H01"),draft("H01")]):
            with self.assertRaises(w.p.net.Hold):w.decode(response(items),[material("H01")])
    def test_verbatim(self):
        m=material("H01");s="one two three four five six seven eight nine ten eleven twelve thirteen";m["paragraphs"][0]["text"]=s;x=draft("H01");x["lead"]["text"]=s
        r,_=w.decode(response([x]),[m]);self.assertEqual(r["H01"]["draft_status"],"draft_contract_held")
    def test_network_denial(self):
        calls=[]
        def get(u):calls.append(u);return b"User-agent: *\nDisallow: /\n"
        def request(x):self.fail("unexpected request")
        r=w.observe(self.cases,self.prior,get,request,"fake","fake");self.assertEqual(len(calls),4);self.assertEqual(r["model_calls"],0)
    def fake_acquisition(self,drift=False):
        rows=[];m=[]
        for i,old in self.prior.items():
            r={k:v for k,v in old.items() if k not in ("review","review_status")};rows.append(r);m.append(material(i,old["body_paragraphs"]))
        if drift:rows[0]["body_sha256"]="0"*64
        return rows,m
    def test_drift_and_model_once(self):
        calls=[]
        def request(raw):
            calls.append(raw);return response([draft(i) for i in w.h.IDS[1:]])
        with patch.object(w.h,"acquire",return_value=self.fake_acquisition(True)):
            r=w.observe(self.cases,self.prior,None,request,"fake","fake")
        self.assertEqual(len(calls),1);self.assertEqual(r["cases"][0]["draft_status"],"changed_body_held");self.assertNotIn(b'"id":"B01"',calls[0]);self.assertEqual(w.summary(r)["same_body_count"],3)
        self.assertNotIn("Source material",json.dumps(r));self.assertTrue(all(not x["writer_authorized"] for x in r["cases"]))
        bad=copy.deepcopy(r);bad["cases"][1]["writer_authorized"]=True
        with self.assertRaises(w.p.net.Hold):w.validate(bad,self.cases,self.prior)
    def test_503_no_retry(self):
        calls=[]
        def request(raw):
            calls.append(raw);raise HTTPError("https://example.com",503,"error",None,None)
        with patch.object(w.h,"acquire",return_value=self.fake_acquisition()):
            r=w.observe(self.cases,self.prior,None,request,"fake","fake")
        self.assertEqual(len(calls),1);self.assertEqual(r["model_reason"],"http_503");self.assertTrue(all(x["draft_status"]=="model_held" for x in r["cases"]))
if __name__=="__main__":unittest.main()
