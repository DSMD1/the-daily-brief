import copy,unittest
import test_multilingual_identity_guard as g
class Cases(unittest.TestCase):
    def setUp(self):
        self.d={"id":"S01","decision":"draft","headline":{"text":"원본發表","refs":[1]},"lead":{"text":"Echo與Echo作品[Echo Song]","refs":[2]},"sections":[{"heading":"簡介","text":"內容","refs":[3]}]}
        def bind(k,f,role,s,start,canonical,basis):
            return dict(id=k,field=f,role=role,span=s,start=start,end=start+len(s),canonical=canonical,basis=basis,evidence=[1])
        lead=self.d["lead"]["text"]
        self.b=[bind("p","headline","publisher","원본",0,"ORIGINAL","publisher_metadata"),bind("a","lead","artist","Echo",0,"Echo","source_native"),bind("b","lead","artist","Echo",lead.index("Echo",1),"Echo","source_native"),bind("w","lead","work","Echo Song",lead.index("Echo Song"),"Echo Song","source_native")]
        self.mask=g.plan(self.d,self.b)["fields"]
    def test_roundtrip(self):
        r=g.restore(self.d,self.b,self.mask)
        self.assertEqual(r["headline"],"ORIGINAL發表");self.assertEqual(r["lead"],self.d["lead"]["text"])
    def test_role_bound_nested_name(self):
        self.assertEqual(self.mask["lead"].count("__DBID_"),3);self.assertNotIn("Echo",self.mask["lead"])
    def test_missing(self):
        x=dict(self.mask);x["lead"]=x["lead"].replace("__DBID_0002__","",1);self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_duplicate(self):
        x=dict(self.mask);x["lead"]+="__DBID_0002__";self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_swap(self):
        x=dict(self.mask);x["lead"]=x["lead"].replace("__DBID_0002__","TMP").replace("__DBID_0003__","__DBID_0002__").replace("TMP","__DBID_0003__");self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_cross_field(self):
        x=dict(self.mask);x["headline"]=x["headline"].replace("__DBID_0001__","__DBID_0002__");self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_unknown(self):
        x=dict(self.mask);x["section_1_text"]+="__DBID_9999__";self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_malformed(self):
        x=dict(self.mask);x["section_1_text"]+="__dbid_12__";self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_token_collision(self):
        d=copy.deepcopy(self.d);d["sections"][0]["text"]="__DBID_0001__";self.assertRaises(g.q.net.Hold,g.plan,d,self.b)
    def test_wrong_role(self):
        z=copy.deepcopy(self.b);z[0]["role"]="work";self.assertRaises(g.q.net.Hold,g.plan,self.d,z)
    def test_wrong_offset(self):
        z=copy.deepcopy(self.b);z[1]["start"]+=1;self.assertRaises(g.q.net.Hold,g.plan,self.d,z)
    def test_overlap(self):
        z=copy.deepcopy(self.b);x=copy.deepcopy(z[-1]);x.update(id="ambiguous",end=x["start"]+4,span="Echo",canonical="Echo",role="artist");z.append(x);self.assertRaises(g.q.net.Hold,g.plan,self.d,z)
    def test_missing_field(self):
        x=dict(self.mask);x.pop("section_1_heading");self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_field_reorder(self):
        x=dict(reversed(list(self.mask.items())));self.assertRaises(g.q.net.Hold,g.restore,self.d,self.b,x)
    def test_unbound_homonym_unchanged(self):
        d=copy.deepcopy(self.d);d["sections"][0]["text"]="Echo不是已綁定的名稱";x=g.plan(d,self.b)["fields"];self.assertIn("Echo",x["section_1_text"]);self.assertEqual(g.restore(d,self.b,x)["section_1_text"],d["sections"][0]["text"])
    def test_nonsemantic_limit(self):
        x=dict(self.mask);x["section_1_text"]="新增未核實說法";self.assertEqual(g.restore(self.d,self.b,x)["section_1_text"],"新增未核實說法")
    def test_structure_preserved(self):
        x=g.replace_fields(self.d,g.restore(self.d,self.b,self.mask));self.assertEqual(g.c.skeleton(x),g.c.skeleton(self.d))
    def test_wrong_canonical_control(self):
        z=copy.deepcopy(self.b);z[1]["canonical"]="__DBID_9999__";self.assertRaises(g.q.net.Hold,g.plan,self.d,z)
if __name__=="__main__":unittest.main()
