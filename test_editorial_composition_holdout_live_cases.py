import copy,json,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_editorial_composition_holdout_live as l
from test_editorial_evidence_handoff_cases import ARGS
from test_editorial_composition_pilot_cases import draft,response
from test_editorial_identity_recovery_cases import markup
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=l.freeze(Path(".v6033-input/holdout-plan.json"),*ARGS,*[Path(".v"+v+"-actual") for v in ("6029","6030","6030b","6030c","6030d","6031","6032")])
    def source(self,fail=None):
        calls=[]
        def get(url):
            calls.append(url)
            if url.endswith("/robots.txt"):
                return b"User-agent: *\nDisallow: /\n" if fail=="robots" else b"User-agent: *\nAllow: /\n"
            c=next(c for c in self.plan["cases"] if c["url"]==url)
            if c["id"]==fail:raise OSError("fixture failure")
            fixture=dict(c,id="E7" if c["route"]=="hypebeast_fashion" else "B02")
            return markup(fixture,brand=c["source"],og=c["title"]).replace(b"2026-12-17",c.get("declared_date_utc",c.get("declared_calendar_date")).encode())
        return calls,get
    def valid(self):
        return response([draft("J01"),draft("J02"),{"id":"J03","decision":"hold","reason":"內容價值不足"}])
    def test_complete_same_body_one_acquisition(self):
        calls,get=self.source();wire=[]
        def request(raw):
            wire.append(raw);return self.valid()
        r=l.observe(self.plan,get,request,"fake","fake");self.assertEqual(len(calls),6);self.assertEqual(len(set(calls)),6)
        self.assertEqual(len(wire),2);self.assertEqual(r["pair_status"],"complete")
        a,b=[json.loads(x) for x in wire];self.assertEqual(a["generationConfig"],b["generationConfig"])
        ma,mb=[json.loads(x["contents"][0]["parts"][0]["text"][len(l.s.COMMON)+1:]) for x in (a,b)]
        for x in mb:del x["editorial_brief"]
        self.assertEqual(ma,mb);self.assertEqual(r["arms"]["with_brief"]["rows"]["J03"]["draft_status"],"editorial_hold")
        self.assertNotIn("reported product announcement",json.dumps(r));self.assertEqual(r["model_calls"],2)
        bad=copy.deepcopy(r);bad["writer_authorized"]=True
        with self.assertRaises(l.p.net.Hold):l.validate(bad,self.plan)
    def test_one_source_failed_no_calls(self):
        calls,get=self.source("J02");r=l.observe(self.plan,get,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["model_calls"],0);self.assertEqual(r["pair_status"],"cohort_incomplete");self.assertEqual(len(calls),6)
    def test_robots_denied(self):
        calls,get=self.source("robots");r=l.observe(self.plan,get,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(len(calls),3);self.assertEqual(r["page_requests"],0)
    def test_first_503_stops_second(self):
        calls,get=self.source();attempt=[]
        def req(raw):attempt.append(raw);raise HTTPError("https://example.com",503,"error",None,None)
        r=l.observe(self.plan,get,req,"fake","fake");self.assertEqual(len(attempt),1);self.assertEqual(r["pair_status"],"first_arm_held")
    def test_first_bad_row_stops_second(self):
        calls,get=self.source();attempt=[]
        def req(raw):
            attempt.append(raw);x=draft("J01");x["lead"]["refs"]=[999];return response([x,draft("J02"),draft("J03")])
        r=l.observe(self.plan,get,req,"fake","fake");self.assertEqual(len(attempt),1);self.assertEqual(r["arms"]["without_brief"]["status"],"row_contract_held")
    def test_second_error_no_comparison(self):
        calls,get=self.source();attempt=[]
        def req(raw):
            attempt.append(raw)
            if len(attempt)==1:return self.valid()
            raise HTTPError("https://example.com",429,"error",None,None)
        r=l.observe(self.plan,get,req,"fake","fake");self.assertEqual(r["pair_status"],"second_arm_held");self.assertEqual(len(attempt),2)
        masked,key=l.mask(r);self.assertFalse(masked["cases"]);self.assertFalse(key["cases"])
    def test_foreign_id_held(self):
        calls,get=self.source();r=l.observe(self.plan,get,lambda _:response([draft("H01")]),"fake","fake")
        self.assertEqual(r["arms"]["without_brief"]["diagnostics"]["stage"],"foreign_id");self.assertEqual(r["model_calls"],1)
    def test_mask_and_manifest(self):
        calls,get=self.source();r=l.observe(self.plan,get,lambda _:self.valid(),"fake","fake")
        masked,key=l.mask(r,lambda x:x.reverse());self.assertNotIn("with_brief",json.dumps(masked));self.assertEqual(key["cases"]["J01"]["X"],"with_brief")
        docs={"drafts.json":l.p.encoded(r),"summary.json":l.p.encoded(l.summary(r)),"masked-drafts.json":l.p.encoded(masked),"arm-key.json":l.p.encoded(key)}
        docs["manifest.json"]=l.p.encoded(dict(version=l.VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":l.p.digest(v)} for k,v in docs.items()}))
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for n,b in docs.items():(folder/n).write_bytes(b)
            self.assertEqual(l.verify(folder,self.plan),r)
            (folder/"arm-key.json").write_text("{}")
            with self.assertRaises(l.p.net.Hold):l.verify(folder,self.plan)
if __name__=="__main__":unittest.main()
