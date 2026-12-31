import copy,json,unittest
from pathlib import Path
import test_editorial_composition_holdout as s
from test_editorial_evidence_handoff_cases import ARGS
from test_editorial_composition_pilot_cases import draft,response
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=s.freeze(Path(".v6033-input/holdout-plan.json"),*ARGS,*[Path(".v"+v+"-actual") for v in ("6029","6030","6030b","6030c","6030d","6031","6032")])
    def material(self):
        m=[dict(id=c["id"],title=c["title"],publisher=c["source"],publication=c.get("declared_date_utc",c.get("declared_calendar_date")),paragraphs=[dict(number=j,text=("Synthetic source paragraph for contract testing, no actual reporting. "+str(j))*2) for j in (1,2)]) for c in self.plan["cases"]]
        return m,{x["id"]:s.fingerprint(x) for x in m}
    def test_fresh(self):self.assertEqual(tuple(c["id"] for c in self.plan["cases"]),s.IDS)
    def test_only_brief_delta(self):
        m,b=self.material();a,z=s.pair(self.plan,m,b)
        ai,zi=map(json.loads,(a,z))
        self.assertEqual(ai["generationConfig"],zi["generationConfig"])
        x,y=[json.loads(q["contents"][0]["parts"][0]["text"][len(s.COMMON)+1:]) for q in (ai,zi)]
        self.assertEqual(x,m)
        for item,c in zip(y,self.plan["cases"]):self.assertEqual(item.pop("editorial_brief"),c["brief"])
        self.assertEqual(x,y)
        self.assertNotIn("desk",zi["contents"][0]["parts"][0]["text"])
        for c in self.plan["cases"]:
            for fact in c["desk"]["essential"]:self.assertNotIn(fact,zi["contents"][0]["parts"][0]["text"])
    def test_incomplete_fails(self):
        m,b=self.material()
        with self.assertRaises(s.p.net.Hold):s.pair(self.plan,m[:-1],b)
    def test_changed_body_fails(self):
        m,b=self.material();m[0]["paragraphs"][0]["text"]+=" altered"
        with self.assertRaises(s.p.net.Hold):s.pair(self.plan,m,b)
    def test_foreign_material_fields_fail(self):
        m,b=self.material();m[0]["desk"]=self.plan["cases"][0]["desk"]
        with self.assertRaises(s.p.net.Hold):s.pair(self.plan,m,b)
    def test_bind_single_original(self):
        from test_editorial_identity_recovery_cases import markup
        for c in self.plan["cases"]:
            fixture=dict(c,id="E7" if c["route"]=="hypebeast_fashion" else "B02")
            date=c.get("declared_date_utc",c.get("declared_calendar_date"))
            raw=markup(fixture,brand=c["source"],og=c["title"]).replace(b"2026-12-17",date.encode())
            m,b=s.bind(c,raw)
            self.assertEqual(m["id"],c["id"]);self.assertEqual(s.fingerprint(m),b)
            with self.assertRaises(s.p.net.Hold):s.bind(c,raw.replace(b"<article>",b'<article class="paywall">'))
    def test_shared_decoder_hold_and_foreign(self):
        m,b=self.material();r,usage=s.w.decode(response([draft("J01"),{"id":"J02","decision":"hold","reason":"資料不足"},draft("J03")]),m)
        self.assertEqual(r["J02"]["draft_status"],"editorial_hold")
        with self.assertRaises(s.p.net.Hold):s.w.decode(response([draft("H01")]),m)
    def test_new_ids_only(self):
        for x in s.SCHEMA["properties"]["drafts"]["items"]["anyOf"]:self.assertEqual(x["properties"]["id"]["enum"],list(s.IDS))
if __name__=="__main__":unittest.main()
