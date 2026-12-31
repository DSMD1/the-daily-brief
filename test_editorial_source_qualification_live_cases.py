import copy,json,unittest,tempfile
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_editorial_source_qualification_live as s
from test_editorial_source_qualification_refinement_cases import case,page

def fixture():
    slots=[]
    for slot,route,host,ids in (("society","techcrunch","techcrunch.com",("J01","Q01")),("fashion","hypebeast_fashion","hypebeast.com",("Q02","Q03")),("korean_music","thekmeal_hiphop","thekmeal.com",("J03","Q04"))):
        slots.append(dict(slot=slot,category=route,region="test-region",cases=[case(i,route,host,"Synthetic headline "+i) for i in ids]))
    return dict(slots=slots)
def run(plan,mutate=lambda c,u,b:b):
    calls=[];cs=s.cases(plan)
    def get(u):
        calls.append(u)
        if u.endswith("/robots.txt"):
            c=next(c for c in cs if s.urljoin(c["url"],"/robots.txt")==u)
            return mutate(c,u,b"User-agent: *\nAllow: /\n")
        c=next(c for c in cs if c["url"]==u)
        brand={"techcrunch":"TechCrunch","hypebeast_fashion":"Hypebeast","thekmeal_hiphop":"TheKMeal"}[c["route"]]
        return mutate(c,u,page(c,brand))
    return s.observe(plan,get,"fake","fake"),calls
class Cases(unittest.TestCase):
    def test_all_ready(self):
        p=fixture();r,calls=run(p);self.assertEqual(len(calls),12);self.assertEqual([x["id"] for x in r["cohort"]],["J01","Q02","J03"]);self.assertEqual(r["model_calls"],0);self.assertNotIn("Synthetic headline",json.dumps(r));self.assertFalse(r["writer_authorized"])
    def test_alternative_and_empty(self):
        p=fixture()
        def f(c,u,b):return b.replace(b"2026-12-17",b"2026-12-18") if c["id"]=="J01" and u==c["url"] else b
        r,_=run(p,f);self.assertEqual([x["id"] for x in r["cohort"]],["Q01","Q02","J03"])
        def g(c,u,b):return b.replace(b"2026-12-17",b"2026-12-18") if c["id"] in ("J01","Q01") and u==c["url"] else b
        r,_=run(p,g);self.assertEqual(r["cohort"],[]);self.assertEqual(r["status"],"cohort_held")
    def test_robots_and_error(self):
        p=fixture()
        def f(c,u,b):
            if c["route"]=="techcrunch" and u.endswith("/robots.txt"):return b"User-agent: *\nDisallow: /\n"
            if c["id"]=="Q02" and u==c["url"]:raise HTTPError(u,503,"private untrusted",None,None)
            if c["id"]=="J03" and u==c["url"]:raise URLError("private error")
            return b
        r,calls=run(p,f);self.assertEqual(len(calls),10);self.assertEqual(r["transport"]["J01"]["page_requests"],0);self.assertEqual(r["transport"]["Q02"]["http_status"],503);self.assertEqual(r["transport"]["J03"]["reason"],"network_failure");self.assertNotIn("private error",json.dumps(r))
    def test_tamper(self):
        p=fixture();r,_=run(p)
        for field,value in (("writer_authorized",True),("cohort",[]),("robots_requests",7),("plan_blob","bad")):
            x=copy.deepcopy(r);x[field]=value
            with self.assertRaises(s.p.net.Hold):s.validate(x,p)
        x=copy.deepcopy(r);x["audit"][0]["body_sha256"]="bad"
        with self.assertRaises(s.p.net.Hold):s.validate(x,p)
    def test_manifest(self):
        p=fixture();r,_=run(p)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);files={"review.json":s.p.encoded(r),"summary.json":s.p.encoded(s.summary(r))}
            for k,v in files.items():(path/k).write_bytes(v)
            (path/"manifest.json").write_bytes(s.p.encoded(dict(version=s.VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:dict(bytes=len(v),sha256=s.p.digest(v)) for k,v in files.items()})))
            self.assertEqual(s.verify(path,p),r)
            (path/"summary.json").write_bytes(b"{}")
            with self.assertRaises(s.p.net.Hold):s.verify(path,p)
if __name__=="__main__":unittest.main()
