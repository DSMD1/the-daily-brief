import json,unittest,copy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_composition_refinement as s
from test_editorial_composition_pilot_cases import draft,material,response
from test_editorial_evidence_handoff_cases import ARGS
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases,cls.prior=s.freeze(*ARGS,Path(".v6029-actual"),Path(".v6030-actual"),Path(".v6030b-actual"),Path(".v6030c-actual"),Path(".v6030d-actual"))
    def test_frozen(self):self.assertEqual(tuple(self.prior),s.h.IDS)
    def synthetic(self):
        raw=s.w.payload([material(i) for i in s.h.IDS])
        with patch.object(s.d,"PAYLOAD_SHA",s.p.digest(raw)),patch.object(s.d,"PAYLOAD_BYTES",len(raw)):
            wire=s.u.transform(raw)
        return raw,wire
    def test_prompt_only(self):
        _,wire=self.synthetic()
        with patch.object(s,"BASE_WIRE_SHA",s.p.digest(wire)),patch.object(s,"BASE_WIRE_BYTES",len(wire)):
            variant=s.transform(wire)
        a=json.loads(wire);b=json.loads(variant);old=a["contents"][0]["parts"][0]["text"];new=b["contents"][0]["parts"][0]["text"]
        self.assertEqual(new,s.w.PROMPT+s.REFINEMENT+old[len(s.w.PROMPT):])
        b["contents"][0]["parts"][0]["text"]=old
        self.assertEqual(s.p.encoded(b),wire);self.assertEqual(len(variant)-len(wire),s.prompt_delta())
    def test_wrong_wire_stops(self):
        with self.assertRaises(s.p.net.Hold):s.transform(b"wrong")
    def fake(self,drift=False):
        rows=[];materials=[]
        for i,old in self.prior.items():
            r={k:v for k,v in old.items() if k not in ("review","review_status")};rows.append(r);materials.append(material(i,old["body_paragraphs"]))
        if drift:rows[0]["body_sha256"]="0"*64
        return rows,materials
    def run_exact(self,request):
        raw,wire=self.synthetic()
        with patch.object(s.h,"acquire",return_value=self.fake()),patch.object(s.w,"payload",return_value=raw),patch.object(s.d,"PAYLOAD_SHA",s.p.digest(raw)),patch.object(s.d,"PAYLOAD_BYTES",len(raw)),patch.object(s,"BASE_WIRE_SHA",s.p.digest(wire)),patch.object(s,"BASE_WIRE_BYTES",len(wire)):
            r=s.observe(self.cases,self.prior,None,request,"fake","fake");s.validate(r,self.cases,self.prior)
            bad=copy.deepcopy(r);bad["refined_wire_bytes"]+=1
            with self.assertRaises(s.p.net.Hold):s.validate(bad,self.cases,self.prior)
        return r,wire
    def test_valid_output_and_no_forced_draft(self):
        seen=[];items=[draft(i) for i in s.h.IDS];items[1]={"id":"H01","decision":"hold","reason":"資料不足"}
        def request(variant):seen.append(variant);return response(items)
        r,wire=self.run_exact(request);self.assertEqual(len(seen),1)
        x=json.loads(seen[0]);self.assertEqual(x["generationConfig"],json.loads(wire)["generationConfig"])
        self.assertEqual(r["refined_wire_sha256"],s.p.digest(seen[0]));self.assertEqual(r["model_status"],"response_reviewed")
        self.assertEqual(s.summary(r)["decision_comparison"]["H01"],{"baseline":"hold","refined":"hold"})
        self.assertEqual(s.summary(r)["draft_statuses"],{"research_draft_candidate":3,"editorial_hold":1})
    def test_invalid_stays_held(self):
        items=[draft(i) for i in s.h.IDS];items[0]["lead"]["refs"]=[999]
        r,_=self.run_exact(lambda _:response(items));self.assertEqual(r["cases"][0]["draft_status"],"draft_contract_held");self.assertFalse(r["cases"][0]["writer_authorized"])
    def test_503_once(self):
        seen=[]
        def request(variant):seen.append(variant);raise HTTPError("https://example.com",503,"error",None,None)
        r,_=self.run_exact(request);self.assertEqual(r["model_reason"],"http_503");self.assertEqual(len(seen),1)
    def test_mismatch_no_call(self):
        with patch.object(s.h,"acquire",return_value=self.fake()):
            r=s.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"payload_mismatch");self.assertEqual(r["model_calls"],0);self.assertNotIn("refined_wire_sha256",r)
    def test_incomplete_no_call(self):
        with patch.object(s.h,"acquire",return_value=self.fake(True)):
            r=s.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"cohort_incomplete");self.assertEqual(r["model_calls"],0)
if __name__=="__main__":unittest.main()
