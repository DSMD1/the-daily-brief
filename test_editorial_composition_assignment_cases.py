import json,unittest,copy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_composition_assignment as s
from test_editorial_composition_pilot_cases import draft,material,response
from test_editorial_evidence_handoff_cases import ARGS
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases,cls.prior=s.freeze(*ARGS,*[Path(".v"+n+"-actual") for n in ("6029","6030","6030b","6030c","6030d","6031")])
    def fake(self,drift=False):
        rows=[];materials=[]
        for i,old in self.prior.items():
            rows.append({k:v for k,v in old.items() if k not in ("review","review_status")});materials.append(material(i,old["body_paragraphs"]))
        if drift:rows[0]["body_sha256"]="0"*64
        return rows,materials
    def observe(self,request,drift=False):
        with patch.object(s.h,"acquire",return_value=self.fake(drift)):
            return s.observe(self.cases,self.prior,None,request,"fake","fake")
    def test_frozen(self):self.assertEqual(tuple(self.prior),s.IDS)
    def test_hold_permitted_and_assignment(self):
        seen=[]
        def request(raw):
            seen.append(raw);return response([{"id":"H01","decision":"hold","reason":"材料不足"},draft("H03")])
        r=self.observe(request);self.assertEqual(len(seen),1)
        obj=json.loads(seen[0]);self.assertEqual(obj["generationConfig"]["responseJsonSchema"],s.u.SCHEMA)
        body=json.loads(obj["contents"][0]["parts"][0]["text"].split(s.ADDENDUM+"\n")[1])
        self.assertEqual([x["id"] for x in body],list(s.IDS));self.assertEqual(body[0]["editorial_brief"],s.BRIEFS["H01"])
        self.assertEqual(r["cases"][0]["draft_status"],"editorial_hold");self.assertEqual(r["cases"][1]["draft_status"],"research_draft_candidate")
        self.assertNotIn("Source material",json.dumps(r));self.assertFalse(r["cases"][1]["writer_authorized"])
        bad=copy.deepcopy(r);bad["cases"][1]["writer_authorized"]=True
        with self.assertRaises(s.p.net.Hold):s.validate(bad,self.cases,self.prior)
    def test_drift_no_call(self):
        r=self.observe(lambda _:self.fail("unexpected call"),True);self.assertEqual(r["model_calls"],0);self.assertEqual(r["cases"][1]["draft_status"],"assignment_held")
    def test_denial_no_call(self):
        r=s.observe(self.cases,self.prior,lambda _:b"User-agent: *\nDisallow: /\n",lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["page_requests"],0);self.assertEqual(r["model_calls"],0)
    def test_foreign_id(self):
        r=self.observe(lambda _:response([draft("B01"),draft("H03")]));self.assertEqual(r["diagnostics"]["stage"],"foreign_id");self.assertEqual(r["model_status"],"held")
    def test_invalid_ref(self):
        x=draft("H01");x["lead"]["refs"]=[999]
        r=self.observe(lambda _:response([x,draft("H03")]));self.assertEqual(r["cases"][0]["draft_status"],"draft_contract_held")
    def test_http_no_retry(self):
        calls=[]
        def request(raw):calls.append(raw);raise HTTPError("https://example.com",503,"error",None,None)
        r=self.observe(request);self.assertEqual(len(calls),1);self.assertEqual(r["model_reason"],"http_503")
if __name__=="__main__":unittest.main()
