import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_multilingual_writer_recovery as r
import test_multilingual_writer_comparison_cases as fx
class Cases(unittest.TestCase):
    def setUp(self):
        self.f=fx.Cases();self.f.setUp();self.plan=self.f.plan
        def prior_request(raw):
            if self.f.calls:raise HTTPError("https://example.com",503,"",None,None)
            return self.f.request(raw)
        self.old=self.f.observe(prior_request);self.assertEqual(self.old["pair_status"],"translation_held")
        self.f.calls=[];self.f.f.calls=[]
    def request(self,raw):
        # Fixture provider expects translation as its second request, so seed one
        # inert local list entry; no direct request is ever made in recovery.
        if not self.f.calls:self.f.calls.append(b"synthetic prior")
        return self.f.request(raw)
    def observe(self,request=None,get=None):
        return r.observe(self.plan,self.old,get or self.f.f.get,request or self.request,"new-run","new-head")
    def test_complete(self):
        x=self.observe();self.assertEqual(x["pair_status"],"complete");self.assertEqual(x["new_model_calls"],2)
        self.assertEqual(x["reused_direct_calls"],1);self.assertEqual(len(self.f.calls),3);self.assertEqual(len(self.f.f.calls),4)
        self.assertNotIn("direct",x["stages"])
        self.assertEqual(r.composite(x,self.old)["stages"]["direct"],self.old["stages"]["direct"])
        self.assertEqual(r.fingerprint(self.f.calls[1]),r.prior_wire(self.old)["translation"])
        m,k=r.mask(x,self.old);r.verify_mask(x,self.old,m,k)
        self.assertEqual(m["parent_run"],self.old["run_id"]);self.assertEqual(len(m["cases"]),2)
    def test_changed_source(self):
        c=self.f.f.k2;self.f.f.pages[c["url"]]=self.f.f.pages[c["url"]].replace(fx.PAR.encode(),(fx.PAR+" 추가").encode(),1)
        x=self.observe();self.assertEqual(x["new_model_calls"],0);self.assertEqual(x["pair_status"],"cohort_incomplete");self.assertFalse(self.f.calls)
    def test_robots(self):
        x=self.observe(get=lambda u:b"User-agent: *\nDisallow: /\n");self.assertEqual(x["new_model_calls"],0);self.assertFalse(self.f.calls)
    def test_direct_wire_drift(self):
        original=r.v.writer
        with patch.object(r.v,"writer",lambda m:original(m)+b" "):
            x=self.observe()
        self.assertEqual(x["pair_status"],"payload_mismatch");self.assertEqual(x["new_model_calls"],0);self.assertFalse(self.f.calls)
    def test_translation_wire_drift(self):
        original=r.v.translate
        with patch.object(r.v,"translate",lambda m:original(m)+b" "):
            x=self.observe()
        self.assertEqual(x["pair_status"],"payload_mismatch");self.assertEqual(x["new_model_calls"],0)
    def test_503(self):
        seen=[]
        def request(raw):seen.append(raw);raise HTTPError("https://example.com",503,"",None,None)
        x=self.observe(request);self.assertEqual(x["pair_status"],"translation_held");self.assertEqual(len(seen),1);self.assertEqual(x["new_model_calls"],1);self.assertFalse(r.mask(x,self.old)[0]["cases"])
    def test_translation_invalid(self):
        x=self.observe(lambda raw:b'{}');self.assertEqual(x["new_model_calls"],1);self.assertEqual(x["pair_status"],"translation_held")
    def test_writer_held(self):
        def request(raw):
            if self.f.calls:raise HTTPError("https://example.com",503,"",None,None)
            return self.request(raw)
        x=self.observe(request);self.assertEqual(x["new_model_calls"],2);self.assertEqual(x["pair_status"],"translated_held")
    def test_tamper(self):
        x=self.observe();bad=copy.deepcopy(x);bad["wire"]["direct"]["payload_sha256"]="0"*64
        self.assertRaises(r.q.net.Hold,r.validate,bad,self.plan,self.old)
        m,k=r.mask(x,self.old);k["parent_run"]="other"
        self.assertRaises(r.q.net.Hold,r.verify_mask,x,self.old,m,k)
    def test_manifest(self):
        x=self.observe()
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"out";r.write(f,x,self.old);self.assertEqual(r.verify(f,self.plan,self.old),x)
            (f/"summary.json").write_text("{}");self.assertRaises(r.q.net.Hold,r.verify,f,self.plan,self.old)
if __name__=="__main__":unittest.main()
