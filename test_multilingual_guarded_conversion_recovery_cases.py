import copy,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_guarded_conversion_recovery as r
import test_multilingual_guarded_conversion_cases as fixture
class Cases(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Cases();self.f.setUp()
        self.w,self.d,self.l=self.f.w,self.f.old,self.f.ledger
        def failed(raw):raise HTTPError("https://example.invalid",503,"",None,None)
        self.prior=r.x.observe(self.w,self.d,self.l,failed,"failed","old-head")
        self.seen=[]
    def request(self,raw):
        self.seen.append(raw);return self.f.response()
    def observe(self,request=None):return r.observe(self.w,self.d,self.l,self.prior,request or self.request,"new","new-head")
    def test_same_wire_one_call(self):
        z=self.observe();self.assertEqual(len(self.seen),1);self.assertEqual(self.seen[0],r.x.wire(self.w,self.l));self.assertEqual(z["result"]["status"],"response_reviewed");self.assertTrue(z["failed_usage_unknown"])
    def test_repeat_503_no_retry(self):
        def fail(raw):self.seen.append(raw);raise HTTPError("https://example.invalid",503,"",None,None)
        z=self.observe(fail);self.assertEqual(z["result"]["reason"],"http_503");self.assertEqual(len(self.seen),1);self.assertEqual(z["result"]["usage"],{})
    def test_wrong_parent_status(self):
        self.prior["reason"]="http_429";self.assertRaises(r.q.net.Hold,self.observe);self.assertEqual(self.seen,[])
    def test_parent_usage_not_empty(self):
        self.prior["usage"]={"totalTokenCount":1};self.assertRaises(r.q.net.Hold,self.observe);self.assertEqual(self.seen,[])
    def test_wire_tamper(self):
        self.prior["payload"]["payload_sha256"]="a"*64;self.assertRaises(r.q.net.Hold,self.observe);self.assertEqual(self.seen,[])
    def test_same_run_held(self):
        self.assertRaises(r.q.net.Hold,r.observe,self.w,self.d,self.l,self.prior,self.request,"failed","new-head");self.assertEqual(self.seen,[])
    def test_new_result_tamper(self):
        z=self.observe();z["result"]["rows"]["K02"]["draft"]["headline"]["text"]="changed";self.assertRaises(r.q.net.Hold,r.validate,z,self.w,self.d,self.l,self.prior)
    def test_unknown_prior_usage_required(self):
        z=self.observe();z["failed_usage_unknown"]=False;self.assertRaises(r.q.net.Hold,r.validate,z,self.w,self.d,self.l,self.prior)
    def test_manifest(self):
        z=self.observe()
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/"out";r.write(out,z,self.w,self.d);self.assertEqual(r.verify(out,self.w,self.d,self.l,self.prior),z);(out/"summary.json").write_text("{}");self.assertRaises(r.q.net.Hold,r.verify,out,self.w,self.d,self.l,self.prior)
if __name__=="__main__":unittest.main()
