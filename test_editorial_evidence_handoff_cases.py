import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
import test_editorial_evidence_handoff as h
from test_editorial_identity_recovery_cases import markup
ARGS=tuple(map(Path,(".v6024-input/evidence-plan.json",".v6024-input/offline-routing.json",".v6024-actual",".v6025-actual",".v6026-input/holdout-plan.json",".v6026-actual",".v6027-actual",".v6025-actual/b01-scope-desk.json",".v6028-actual")))
def review(m):
    return dict(id=m["id"],role="interview",time="mixed_or_uncertain",reader_value="了解受訪者觀點",limitation="並非獨立確認",
        checks=[dict(key=q["key"],status="partial_or_context",paragraphs=[1],note="僅支持歸因描述") for q in m["questions"]])
def response(items):
    return json.dumps({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps({"reviews":items},ensure_ascii=False)}]}}],"usageMetadata":{"totalTokenCount":123}}).encode()
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases=h.freeze(*ARGS)
    def material(self,case):
        c,x=case
        return dict(id=c["id"],title=c["title"],publisher=c["source"],publication="2026-12-28",questions=[dict(key=k,question=h.QUESTIONS[k]) for k in x["role_scope_requirements"]],paragraphs=[{"number":1,"text":"Sample paragraph for advisory evidence only."},{"number":2,"text":"Another paragraph on the research subject."}])
    def test_sealed_census(self):
        self.assertEqual(tuple(c["id"] for c,x in self.cases),h.IDS)
    def test_bind_actual_parser_synthetic(self):
        c,x=copy.deepcopy(self.cases[2]);fake=dict(c,id="E7",declared_calendar_date="2026-12-17")
        raw=markup(fake)
        c["declared_calendar_date"]="2026-12-17"
        r,m=h.bind(c,x,raw)
        self.assertEqual(r["acquisition_status"],"evidence_review_candidate")
        self.assertEqual(r["body_relation"],"changed")
        self.assertEqual(r["body_sha256"],h.p.digest("\n".join(y["text"] for y in m["paragraphs"]).encode()))
        self.assertEqual(r["paragraph_fingerprints"],[h.p.digest(y["text"].encode()) for y in m["paragraphs"]])
    def test_valid_review(self):
        m=self.material(self.cases[0]);r,u=h.decode(response([review(m)]),[m])
        self.assertEqual(r[m["id"]]["status"],"advisory_review_candidate");self.assertEqual(u["totalTokenCount"],123)
    def test_invalid_row_independent(self):
        m,n=map(self.material,self.cases[:2]);x=review(m);x["checks"][0]["paragraphs"]=[999]
        r,_=h.decode(response([x,review(n)]),[m,n])
        self.assertEqual(r[m["id"]]["status"],"review_contract_held")
        self.assertEqual(r[n["id"]]["status"],"advisory_review_candidate")
    def test_duplicate_and_unknown_hold(self):
        m=self.material(self.cases[0]);x=review(m)
        for y in (x,dict(x,id="other")):
            with self.assertRaises(h.p.net.Hold):h.decode(response([x,y]),[m])
    def test_missing_check_and_missing_paragraph(self):
        m=self.material(self.cases[0])
        for change in ("missing","empty"):
            x=review(m)
            if change=="missing":x["checks"].pop()
            else:x["checks"][0]["paragraphs"]=[]
            r,_=h.decode(response([x]),[m]);self.assertEqual(r[m["id"]]["status"],"review_contract_held")
    def test_no_copy(self):
        m=self.material(self.cases[0]);s="one two three four five six seven eight nine ten eleven twelve thirteen";m["paragraphs"][0]["text"]=s
        x=review(m);x["reader_value"]=s
        r,_=h.decode(response([x]),[m]);self.assertEqual(r[m["id"]]["status"],"review_contract_held")
    def test_network_denial_no_model(self):
        calls=[]
        def get(u):calls.append(u);return b"User-agent: *\nDisallow: /\n"
        def request(x):self.fail("unexpected request")
        r=h.observe(self.cases,get,request,"fake","fake");self.assertEqual(len(calls),4);self.assertEqual(r["model_calls"],0)
    def test_mixed_actual_observe_and_manifest_contract(self):
        cases=copy.deepcopy(self.cases);by={c["url"]:(c,x) for c,x in cases};calls=[];model=[]
        # Only H02 receives a valid synthetic page; other cases retain failure.
        c,x=cases[2];c["declared_calendar_date"]="2026-12-17"
        def get(u):
            calls.append(u)
            if u.endswith("/robots.txt"):return b"User-agent: *\nAllow: /\n"
            if u!=c["url"]:raise OSError("fake failure")
            return markup(dict(c,id="E7"))
        def request(raw):
            model.append(raw)
            return response([review(self.material(cases[2]))])
        r=h.observe(cases,get,request,"fake","fake")
        self.assertEqual(len(calls),8);self.assertEqual(len(model),1);self.assertEqual(r["cases"][2]["review_status"],"advisory_review_candidate")
        self.assertTrue(all(x["body_available_to_writer"] is False for x in r["cases"]))
        self.assertNotIn("reported product announcement",json.dumps(r));self.assertIn(b"reported product announcement",model[0])
        bad=copy.deepcopy(r);bad["cases"][2]["writer_authorized"]=True
        with self.assertRaises(h.p.net.Hold):h.validate(bad,cases)
    def test_model_error_holds_no_retry(self):
        from urllib.error import HTTPError
        cases=copy.deepcopy(self.cases);c,x=cases[2];c["declared_calendar_date"]="2026-12-17";attempt=[]
        def get(u):
            if u.endswith("/robots.txt"):return b"User-agent: *\nAllow: /\n"
            if u!=c["url"]:raise OSError("fake failure")
            return markup(dict(c,id="E7"))
        def request(raw):attempt.append(raw);raise HTTPError("https://example.com",503,"error",None,None)
        r=h.observe(cases,get,request,"fake","fake");self.assertEqual(len(attempt),1);self.assertEqual(r["model_reason"],"http_503");self.assertEqual(r["cases"][2]["review_status"],"model_held")
if __name__=="__main__":unittest.main()
