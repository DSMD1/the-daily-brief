import copy,json,unittest,tempfile
from pathlib import Path
from urllib.error import HTTPError
import test_multilingual_writer_comparison as v
import test_multilingual_source_refinement_cases as fx
from test_multilingual_source_refinement_cases import PAR
from test_editorial_composition_pilot_cases import draft,response
class Cases(unittest.TestCase):
    def setUp(self):
        f=fx.Cases();f.setUp();self.f=f
        self.plan=[]
        for c,b in zip(f.cs[1:],f.parent["cases"][1:]):
            c.update(role="artist_interview" if c["id"]=="K02" else "editorial_criticism_list")
            self.plan.append((c,b,v.q.inspect(c,f.pages[c["url"]],b)))
        self.calls=[]
    def request(self,raw):
        self.calls.append(raw)
        if len(self.calls)!=2:return response([draft(i) for i in v.IDS])
        obj=json.loads(raw);m=json.loads(obj["contents"][0]["parts"][0]["text"][len(v.TRANSLATE)+1:])
        z={"cases":[{"id":x["id"],"blocks":[{"number":b["number"],"text":((str(b["rank"])+" ") if b["kind"]=="rank_heading" else "")+"繁體中文測試段落"} for b in x["paragraphs"]]} for x in m]}
        return json.dumps({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps(z,ensure_ascii=False)}]}}],"usageMetadata":{"totalTokenCount":42}}).encode()
    def observe(self,request=None,get=None):return v.observe(self.plan,get or self.f.get,request or self.request,"run","head")
    def test_complete(self):
        r=self.observe();self.assertEqual(r["pair_status"],"complete");self.assertEqual(r["model_calls"],3)
        self.assertEqual(len(self.f.calls),4)
        a,b=(json.loads(self.calls[n]) for n in (0,2));self.assertEqual(a["generationConfig"],b["generationConfig"])
        a,b=(json.loads(x["contents"][0]["parts"][0]["text"][len(v.COMMON)+1:]) for x in (a,b))
        self.assertEqual(a[1]["paragraphs"][1]["rank"],20);self.assertEqual(b[1]["paragraphs"][1]["rank"],20)
        for x,y in zip(a,b):
            for s,t in zip(x["paragraphs"],y["paragraphs"]):s.pop("text");t.pop("text")
        self.assertEqual(a,b)
        self.assertNotIn(PAR,json.dumps(r,ensure_ascii=False));self.assertNotIn("繁體中文測試段落",json.dumps(r,ensure_ascii=False))
        mask,key=v.mask(r);v.verify_mask(r,mask,key);mask["cases"]["K02"]={};self.assertRaises(v.q.net.Hold,v.verify_mask,r,mask,key)
    def test_body_drift(self):
        self.f.pages[self.f.k2["url"]]=self.f.pages[self.f.k2["url"]].replace(PAR.encode(),(PAR+" 추가").encode(),1);self.assertEqual(self.observe()["model_calls"],0)
    def test_heading_drift(self):
        self.f.pages[self.f.k3["url"]]=self.f.pages[self.f.k3["url"]].replace("20 가상 앨범 20".encode(),"20 다른 앨범 20".encode(),1);self.assertEqual(self.observe()["model_calls"],0)
    def test_disallow(self):
        self.assertEqual(self.observe(get=lambda u:b"User-agent: *\nDisallow: /\n")["model_calls"],0)
    def test_503(self):
        def request(raw):raise HTTPError("https://example.com",503,"",None,None)
        r=self.observe(request);self.assertEqual(r["model_calls"],1);self.assertEqual(r["pair_status"],"direct_held")
    def test_translation_missing(self):
        def request(raw):
            result=self.request(raw)
            if len(self.calls)==2:
                outer=json.loads(result);part=outer["candidates"][0]["content"]["parts"][0];x=json.loads(part["text"]);x["cases"][0]["blocks"].pop();part["text"]=json.dumps(x);return json.dumps(outer).encode()
            return result
        r=self.observe(request);self.assertEqual(r["model_calls"],2);self.assertEqual(r["pair_status"],"translation_held")
    def test_rank_changed(self):
        def request(raw):
            result=self.request(raw)
            if len(self.calls)==2:
                outer=json.loads(result);part=outer["candidates"][0]["content"]["parts"][0];x=json.loads(part["text"]);x["cases"][1]["blocks"][1]["text"]="19 測試";part["text"]=json.dumps(x);return json.dumps(outer).encode()
            return result
        self.assertEqual(self.observe(request)["pair_status"],"translation_held")
    def test_bad_ref(self):
        def request(raw):
            a=draft("K02");a["lead"]["refs"]=[999];return response([a,draft("K03")])
        self.assertEqual(self.observe(request)["pair_status"],"direct_held")
    def test_manifest(self):
        r=self.observe();masked,key=v.mask(r)
        docs={"drafts.json":v.p.encoded(r),"summary.json":v.p.encoded(v.summary(r)),"masked-drafts.json":v.p.encoded(masked),"arm-key.json":v.p.encoded(key)}
        docs["manifest.json"]=v.p.encoded(dict(version=v.VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(b),"sha256":v.p.digest(b)} for k,b in docs.items()}))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for k,b in docs.items():(root/k).write_bytes(b)
            self.assertEqual(v.verify(root,self.plan),r);(root/"summary.json").write_text("{}");self.assertRaises(v.q.net.Hold,v.verify,root,self.plan)
if __name__=="__main__":unittest.main()
