import copy,json,unittest,tempfile
from pathlib import Path
from urllib.error import HTTPError
import test_editorial_paired_qualification as e
from test_editorial_source_qualification_refinement_cases import case,page
from test_editorial_composition_pilot_cases import draft,response
class Cases(unittest.TestCase):
    def setUp(self):
        self.cases=[case("J01","techcrunch","techcrunch.com"),case("Q02","hypebeast_fashion","hypebeast.com","Example show")]
        self.pages={}
        for c,brand in zip(self.cases,("TechCrunch","Hypebeast")):
            raw=page(c,brand);self.pages[c["url"]]=raw
            a=e.q.qualify(c,raw);self.assertEqual(a["status"],"qualification_candidate")
            c["binding"]={k:a[k] for k in e.parent.BIND};c["brief"]={"role":"reported_event","reader_question":"What happened?","task":"Report"}
        self.plan={"cases":self.cases};self.calls=[];self.wires=[]
    def get(self,url):
        self.calls.append(url)
        return b"User-agent: *\nAllow: /\n" if url.endswith("/robots.txt") else self.pages[url]
    def request(self,raw):
        self.wires.append(raw);return response([draft("J01"),draft("Q02")])
    def run_pair(self):return e.observe(self.plan,self.get,self.request,"fake","fake")
    def test_complete(self):
        r=self.run_pair();self.assertEqual(r["pair_status"],"complete");self.assertEqual(len(self.calls),4);self.assertEqual(len(self.wires),2)
        a,b=map(json.loads,self.wires);self.assertEqual(a["generationConfig"],b["generationConfig"])
        a,b=[json.loads(x["contents"][0]["parts"][0]["text"][len(e.COMMON)+1:]) for x in (a,b)]
        for x in b:del x["editorial_brief"]
        self.assertEqual(a,b)
        self.assertNotIn("reported product announcement",json.dumps(r))
    def test_changed_body(self):
        self.cases[1]["binding"]["body_sha256"]="0"*64
        r=self.run_pair();self.assertEqual(r["model_calls"],0);self.assertEqual(len(self.wires),0)
    def test_denied(self):
        r=e.observe(self.plan,lambda _:b"User-agent: *\nDisallow: /\n",self.request,"fake","fake")
        self.assertEqual(r["model_calls"],0);self.assertEqual(r["page_requests"],0)
    def test_first_503(self):
        def req(raw):self.wires.append(raw);raise HTTPError("https://example.com",503,"",None,None)
        r=e.observe(self.plan,self.get,req,"fake","fake");self.assertEqual(r["pair_status"],"first_arm_held");self.assertEqual(len(self.wires),1)
    def test_foreign(self):
        r=e.observe(self.plan,self.get,lambda _:response([draft("J03")]),"fake","fake");self.assertEqual(r["model_calls"],1);self.assertEqual(r["pair_status"],"first_arm_held")
    def test_second_held(self):
        def req(raw):
            if self.wires:raise HTTPError("https://example.com",429,"",None,None)
            return self.request(raw)
        r=e.observe(self.plan,self.get,req,"fake","fake");self.assertEqual(r["pair_status"],"second_arm_held");self.assertEqual(e.mask(r)[0]["cases"],{})
    def test_evidence_and_mask_tamper(self):
        r=self.run_pair();masked,key=e.mask(r,lambda x:x.reverse())
        self.assertNotIn("with_brief",json.dumps(masked));self.assertEqual(key["cases"]["J01"]["X"],"with_brief")
        bad=copy.deepcopy(r);bad["cases"][0]["body_sha256"]="0"*64
        with self.assertRaises(e.p.net.Hold):e.validate(bad,self.plan)
        docs={k:e.p.encoded(v) for k,v in {"drafts.json":r,"summary.json":e.summary(r),"masked-drafts.json":masked,"arm-key.json":key}.items()}
        docs["manifest.json"]=e.p.encoded(dict(version=e.VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":e.p.digest(v)} for k,v in docs.items()}))
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)
            for n,b in docs.items():(f/n).write_bytes(b)
            self.assertEqual(e.verify(f,self.plan),r)
            (f/"arm-key.json").write_text("{}")
            with self.assertRaises(e.p.net.Hold):e.verify(f,self.plan)
if __name__=="__main__":unittest.main()
