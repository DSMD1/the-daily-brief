import copy,json,unittest
from pathlib import Path
from urllib.error import HTTPError
import test_editorial_judgment_evaluation as p
def fixture():
    return [dict(id=f"B{i:02}",body="" if i==2 else "A test article with an attributed report.",publisher="Fixture",title="Fixture",published_at="2026-01-01",evidence_level="headline_only" if i==2 else "archived_extraction_unverified") for i in range(1,6)]
def response(rows):
    return {"reviews":[dict(id=r["id"],role="reported_event" if r["body"] else "uncertain",time="reported_development" if r["body"] else "unknown",scope="body_supports_narrow_attribution" if r["body"] else "insufficient_material",importance="medium" if r["body"] else "uncertain",reader_value="Reader value",limitation="Attribution required",quote="attributed report" if r["body"] else "") for r in rows]}
def raw(rows):
    return json.dumps({"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":json.dumps(response(rows))}]}}],"usageMetadata":{"totalTokenCount":123}}).encode()
class Cases(unittest.TestCase):
    def test_valid(self):
        r=fixture();self.assertEqual(p.validate(response(r),r),response(r))
    def test_missing_body(self):
        r=fixture();x=response(r);x["reviews"][1]["role"]="review_or_roundup"
        with self.assertRaises(ValueError):p.validate(x,r)
    def test_bad_quote(self):
        r=fixture();x=response(r);x["reviews"][0]["quote"]="Invented evidence."
        with self.assertRaises(ValueError):p.validate(x,r)
    def test_wrong_case(self):
        r=fixture();x=response(r);x["reviews"][0]["id"]="B06"
        with self.assertRaises(ValueError):p.validate(x,r)
    def test_missing_case(self):
        r=fixture();x=response(r);x["reviews"].pop()
        with self.assertRaises(ValueError):p.validate(x,r)
    def test_placement_forbidden(self):
        r=fixture();x=response(r);x["reviews"][0]["placement"]="essential"
        with self.assertRaises(ValueError):p.validate(x,r)
    def test_single_call(self):
        rows=fixture();calls=[]
        def req(body):calls.append(body);return raw(rows)
        r=p.run(rows,req);self.assertEqual(len(calls),1);self.assertEqual(r["status"],"structural_candidate")
        self.assertFalse(r["writer_authorized"]);self.assertFalse(p.summary(r)["semantic_evaluation_complete"])
    def test_429_no_retry(self):
        calls=[]
        def req(body):calls.append(body);raise HTTPError("https://example.test",429,"rate",{},None)
        r=p.run(fixture(),req);self.assertEqual(len(calls),1);self.assertEqual(r["reason"],"http_429")
    def test_malformed_no_retry(self):
        calls=[]
        def req(body):calls.append(body);return b"{}"
        r=p.run(fixture(),req);self.assertEqual(len(calls),1);self.assertEqual(r["reason"],"response_or_contract_hold")
    def test_no_raw_in_summary(self):
        r=p.run(fixture(),lambda _:raw(fixture()));self.assertNotIn("quote",str(p.summary(r)))
    def test_payload_no_reference(self):
        s=p.payload(fixture()).decode();self.assertNotIn("N09-S1",s);self.assertNotIn("expected_role",s)
    def test_frozen_actual(self):
        path=Path(".v5843-private")
        if not path.exists(): self.skipTest("private input absent")
        r=p.prepare(path);self.assertEqual(sum(bool(x["body"]) for x in r),4);self.assertEqual(p.sha(p.payload(r)),"ddbeb0726c2e92af07a91b2062f164c6f28db18f32c218e98c638dfe9ac164a8")
if __name__=="__main__":unittest.main()
