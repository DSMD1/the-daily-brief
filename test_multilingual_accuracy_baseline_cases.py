import copy,unittest
from unittest.mock import patch
import test_multilingual_accuracy_baseline as b
class Cases(unittest.TestCase):
    def setUp(self):
        self.cases=[({"id":i},{},{}) for i in b.v.IDS]
        self.writer={"run_id":"w","cases":[{"id":i,"block_hashes":["a"*64,"b"*64]} for i in b.v.IDS],"arm":{"rows":{}}}
        self.converted={"run_id":"c","rows":{}}
        self.visible={i:[{"block":1,"web_line":1,"match":True,"observed_sha256":"a"*64},{"block":2,"web_line":3,"match":True,"observed_sha256":"b"*64}] for i in b.v.IDS}
        self.m={"version":b.VERSION,"writer_run":"w","conversion_run":"c","conversion_review_blob":b.CONVERSION_PINS["review.json"],"visible_blocks_blob":b.VISIBLE_PIN,"cases":{}}
        for i in b.v.IDS:
            d={"id":i,"decision":"draft","headline":{"text":"Example 虛構新聞","refs":[1]},"lead":{"text":"Example 虛構研究文字","refs":[2]},"sections":[]}
            self.writer["arm"]["rows"][i]={"draft":copy.deepcopy(d)}
            self.converted["rows"][i]={"draft":copy.deepcopy(d)}
            self.m["cases"][i]={"draft_sha256":b.p.digest(b.p.encoded(d)),"writer_sha256":b.p.digest(b.p.encoded(d)),"claims":[{"id":i+"-C01","field":"headline","claim":"synthetic claim","source_status":"supported","origin":"writer","required":[1,2],"related":[],"note":"fixture"},{"id":i+"-C02","field":"lead","claim":"synthetic uncertain claim","source_status":"unsupported","origin":"writer","required":[],"related":[2],"note":"fixture"}],"identities":[{"id":i+"-I01","fields":["headline","lead"],"role":"artist","native_or_verified":"Example","converted":"Example","status":"exact","evidence":[1]}]}
    def verify(self):
        with patch.object(b.v,"expected_hashes",return_value=["a"*64,"b"*64]):return b.verify(self.cases,self.writer,self.converted,self.visible,self.m)
    def test_coverage(self):
        for required,refs,state in [([],[],"no_support_identified"),([1],[1],"all_required"),([1,2],[1],"some_required"),([1],[2],"none_required")]:self.assertEqual(b.coverage(required,refs),state)
    def test_supported_not_same_as_citation(self):
        r=self.verify();z=r["cases"]["K02"];self.assertEqual(z["source_status"]["supported"],1);self.assertEqual(z["reference_coverage"]["some_required"],1);self.assertFalse(r["automatic_semantic_proof"])
    def test_changed_hash(self):
        self.visible["K02"][0]["observed_sha256"]="c"*64;self.assertRaises(b.q.net.Hold,self.verify)
    def test_changed_order(self):
        self.visible["K02"][1]["web_line"]=1;self.assertRaises(b.q.net.Hold,self.verify)
    def test_changed_draft(self):
        self.converted["rows"]["K02"]["draft"]["lead"]["text"]="changed";self.assertRaises(b.q.net.Hold,self.verify)
    def test_wrong_ref_range(self):
        self.m["cases"]["K02"]["claims"][0]["required"]=[3];self.assertRaises(b.q.net.Hold,self.verify)
    def test_fabricated_identity_occurrence(self):
        self.m["cases"]["K02"]["identities"][0]["converted"]="Not in draft";self.assertRaises(b.q.net.Hold,self.verify)
    def test_missing_field(self):
        self.m["cases"]["K02"]["claims"].pop();self.assertRaises(b.q.net.Hold,self.verify)
if __name__=="__main__":unittest.main()
