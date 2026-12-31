import json,unittest,copy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import test_editorial_composition_union as s
from test_editorial_composition_pilot_cases import draft,material,response
from test_editorial_composition_diagnostic_cases import envelope
from test_editorial_evidence_handoff_cases import ARGS
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases,cls.prior=s.freeze(*ARGS,Path(".v6029-actual"),Path(".v6030-actual"),Path(".v6030b-actual"),Path(".v6030c-actual"))
    def test_frozen(self):self.assertEqual(tuple(self.prior),s.h.IDS)
    def test_schema_only(self):
        raw=s.w.payload([material(i) for i in s.h.IDS])
        with patch.object(s.d,"PAYLOAD_SHA",s.p.digest(raw)),patch.object(s.d,"PAYLOAD_BYTES",len(raw)):
            wire=s.transform(raw)
        x=json.loads(wire);self.assertEqual(x["generationConfig"].pop("responseJsonSchema"),s.SCHEMA);self.assertEqual(s.p.encoded(x),raw);self.assertEqual(len(wire)-len(raw),s.schema_delta())
        self.assertEqual(s.SCHEMA["required"],["drafts"]);self.assertFalse(s.SCHEMA["additionalProperties"])
    def test_disjoint_union(self):
        items=s.SCHEMA["properties"]["drafts"]["items"];self.assertEqual(set(items),{"anyOf"})
        draft_branch,hold_branch=items["anyOf"]
        self.assertEqual(set(draft_branch["required"]),{"id","decision","headline","lead","sections"})
        self.assertEqual(set(hold_branch["required"]),{"id","decision","reason"})
        for b in items["anyOf"]:self.assertEqual(set(b["required"]),set(b["properties"]));self.assertFalse(b["additionalProperties"])
        self.assertEqual(draft_branch["properties"]["decision"]["enum"],["draft"]);self.assertEqual(hold_branch["properties"]["decision"]["enum"],["hold"])
    def test_row_shapes(self):
        obj={"drafts":[{"id":"H01","decision":"hold","reason":"PRIVATE_TEXT"},{"id":"B01","decision":"draft","headline":{},"UNKNOWN_PRIVATE_KEY":"PRIVATE_TEXT"},{"id":"PRIVATE_ID","decision":"PRIVATE_DECISION"},1]}
        r=s.row_shapes(envelope([{"text":json.dumps(obj)}]));s.validate_rows(r)
        self.assertEqual(r["items"][0]["known_field_types"],{"id":"string","decision":"string","reason":"string"})
        self.assertEqual(r["items"][1]["unknown_key_count"],1);self.assertEqual(r["items"][2]["id"],"other_or_unknown");self.assertEqual(r["items"][3],{"item_type":"integer"});self.assertNotIn("PRIVATE",json.dumps(r))
        bad=copy.deepcopy(r);bad["items"][0]["raw"]="secret"
        with self.assertRaises(s.p.net.Hold):s.validate_rows(bad)
    def test_row_shapes_bounded(self):
        r=s.row_shapes(envelope([{"text":json.dumps({"drafts":[{}]*10})}]))
        self.assertTrue(r["truncated"]);self.assertEqual(len(r["items"]),8);s.validate_rows(r)
        self.assertIsNone(s.row_shapes(envelope([{"text":"{"}])))
    def fake(self,drift=False):
        rows=[];materials=[]
        for i,old in self.prior.items():
            r={k:v for k,v in old.items() if k not in ("review","review_status")};rows.append(r);materials.append(material(i,old["body_paragraphs"]))
        if drift:rows[0]["body_sha256"]="0"*64
        return rows,materials
    def run_exact(self,request):
        raw=s.w.payload([material(i) for i in s.h.IDS])
        with patch.object(s.h,"acquire",return_value=self.fake()),patch.object(s.w,"payload",return_value=raw),patch.object(s.d,"PAYLOAD_SHA",s.p.digest(raw)),patch.object(s.d,"PAYLOAD_BYTES",len(raw)):
            r=s.observe(self.cases,self.prior,None,request,"fake","fake");s.validate(r,self.cases,self.prior)
            bad=copy.deepcopy(r);bad["wire_payload_bytes"]+=1
            with self.assertRaises(s.p.net.Hold):s.validate(bad,self.cases,self.prior)
        return r,raw
    def test_success_same_decoder(self):
        seen=[]
        def request(wire):
            seen.append(wire);return response([draft(i) for i in s.h.IDS])
        r,raw=self.run_exact(request);self.assertEqual(len(seen),1);x=json.loads(seen[0]);self.assertEqual(x["generationConfig"].pop("responseJsonSchema"),s.SCHEMA);self.assertEqual(s.p.encoded(x),raw)
        self.assertEqual(r["model_status"],"response_reviewed");self.assertEqual(r["root_shape"]["drafts_count"],4);self.assertEqual(r["row_shapes"]["items"][0]["decision"],"draft");self.assertEqual(r["wire_payload_sha256"],s.p.digest(seen[0]));self.assertEqual(s.summary(r)["draft_statuses"],{"research_draft_candidate":4})
    def test_valid_sibling_and_hold(self):
        items=[draft(i) for i in s.h.IDS];items[0]["lead"]["refs"]=[999];items[1]={"id":"H01","decision":"hold","reason":"資料不足"}
        r,_=self.run_exact(lambda _:response(items));self.assertEqual([x["draft_status"] for x in r["cases"]],["draft_contract_held","editorial_hold","research_draft_candidate","research_draft_candidate"])
    def test_schema_failure_details(self):
        r,_=self.run_exact(lambda _:envelope([{"text":'[{"unknown":"private"}]'}]));self.assertEqual(r["diagnostics"]["stage"],"inner_schema");self.assertEqual(r["root_shape"],{"root_type":"array","root_array_count":1});self.assertNotIn("private",json.dumps(r))
    def test_invalid_fields_diagnostics(self):
        items=[draft(i) for i in s.h.IDS];items[0]["reason"]="unexpected";del items[1]["sections"]
        r,_=self.run_exact(lambda _:response(items))
        self.assertEqual(r["diagnostics"]["row_reasons"]["B01"],"invalid_fields");self.assertEqual(r["diagnostics"]["row_reasons"]["H01"],"invalid_fields")
        self.assertIn("reason",r["row_shapes"]["items"][0]["known_field_types"]);self.assertNotIn("sections",r["row_shapes"]["items"][1]["known_field_types"]);self.assertNotIn("unexpected",json.dumps(r))
    def test_400_no_retry(self):
        seen=[]
        def request(wire):seen.append(wire);raise HTTPError("https://example.com",400,"error",None,None)
        r,_=self.run_exact(request);self.assertEqual(r["model_reason"],"http_400");self.assertEqual(len(seen),1);self.assertNotIn("root_shape",r)
    def test_mismatch_no_call(self):
        with patch.object(s.h,"acquire",return_value=self.fake()):
            r=s.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"payload_mismatch");self.assertEqual(r["model_calls"],0);self.assertNotIn("wire_payload_sha256",r)
    def test_incomplete_no_call(self):
        with patch.object(s.h,"acquire",return_value=self.fake(True)):
            r=s.observe(self.cases,self.prior,None,lambda _:self.fail("unexpected call"),"fake","fake")
        self.assertEqual(r["replay_status"],"cohort_incomplete");self.assertEqual(r["model_calls"],0)
if __name__=="__main__":unittest.main()
