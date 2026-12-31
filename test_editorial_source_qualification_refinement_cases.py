import copy,html,json,unittest
import test_editorial_source_qualification_refinement as q
from test_editorial_identity_recovery_cases import markup

def case(id,route,host,title="Example ‘quoted’ article"):
    return dict(id=id,route=route,url="https://"+host+"/"+id.lower(),source=host,title=title,declared_calendar_date="2026-12-17",scope_groups={},category=route,region="test-region")

def page(c,brand,og=None,schema=None,extra="",pub=None):
    raw=markup(dict(c,id="E7" if c["route"]=="hypebeast_fashion" else "B02"),brand=brand,og=html.escape(og or c["title"],quote=True),extra='<meta property="og:site_name" content="'+brand+'">'+extra)
    if schema is not None:raw=raw.replace(json.dumps(c["title"]).encode(),json.dumps(schema).encode())
    if pub is not None:raw=raw.replace(json.dumps({"name":brand}).encode(),json.dumps(pub).encode())
    return raw

class Cases(unittest.TestCase):
    def setUp(self):
        self.t=case("T","techcrunch","techcrunch.com")
        self.k=case("K","thekmeal_hiphop","thekmeal.com","Example profile")
        self.h=case("H","hypebeast_fashion","hypebeast.com","Example show")
    def candidate(self,c,raw):return q.qualify(c,raw)["status"]
    def test_tech_observed_shape(self):
        raw=page(self.t,"TechCrunch","Example 'quoted' article | TechCrunch","Example &#8216;quoted&#8217; article",pub={"@id":"https://techcrunch.com/#organization"})
        x=q.qualify(self.t,raw);self.assertEqual(x["status"],"qualification_candidate");self.assertTrue(x["typography_comparison"]);self.assertEqual(x["prior_status"],"held")
    def test_kmeal_observed_shape(self):
        extra='<meta property="og:site_name" content="TheKMeal - The Best of Korean Music, Entertainment And Lifestyle"><meta property="og:title" content="Example profile - TheKMeal">'
        raw=page(self.k,"TheKMeal",extra=extra,pub={"@id":"https://thekmeal.com/#organization"}).replace(b'NewsArticle',b'BlogPosting').replace(('"@id": '+json.dumps(self.k["url"])).encode(),('"@id": '+json.dumps(self.k["url"]+"#webpage")).encode())
        x=q.qualify(self.k,raw);self.assertEqual(x["status"],"qualification_candidate");self.assertEqual(x["tagline_fields"],1)
    def test_bad_title_not_promoted(self):
        for og in ("Example 'changed' article | TechCrunch","Example 'quoted' article | Other","Example 'quoted' article | TechCrunch | TechCrunch","Example quoted article | TechCrunch"):
            with self.subTest(og=og):self.assertEqual(self.candidate(self.t,page(self.t,"TechCrunch",og)),"held")
    def test_entity_not_general_decode(self):
        for schema in ("Example &#x200b;‘quoted’ article","Example &amp;#8216;quoted&amp;#8217; article","Example &lt;quoted&gt; article"):
            self.assertEqual(self.candidate(self.t,page(self.t,"TechCrunch",schema=schema)),"held")
    def test_bad_publisher(self):
        for extra in ('<meta property="og:site_name" content="Other">','<meta property="og:site_name" content="TheKMeal - Unknown tagline">'):
            self.assertEqual(self.candidate(self.k,page(self.k,"TheKMeal",extra=extra)),"held")
        raw=page(self.k,"TheKMeal",extra='<meta property="og:site_name" content="TheKMeal - The Best of Korean Music, Entertainment And Lifestyle">')
        raw=raw.replace(b'<meta property="og:site_name" content="TheKMeal">',b'')
        self.assertEqual(self.candidate(self.k,raw),"held")
    def test_date_access_canonical_body(self):
        raw=page(self.h,"Hypebeast")
        for bad in (raw.replace(b"2026-12-17",b"2026-12-18"),raw.replace(b'<article>',b'<article class="paywall">'),raw.replace(self.h["url"].encode(),b"https://hypebeast.com/other"),raw.replace(b'<head>',b'<head><meta name="robots" content="noai">'),raw.replace(b"A reported product announcement with scoped details.",b"A"*3500)):
            self.assertEqual(self.candidate(self.h,bad),"held")
    def test_unmodified_valid_cases(self):
        for c,b in ((self.t,"TechCrunch"),(self.k,"TheKMeal"),(self.h,"Hypebeast")):
            raw=page(c,b);x=q.qualify(c,raw);self.assertEqual(x["status"],"qualification_candidate");self.assertEqual(x["body_sha256"],q.previous.candidate(c,raw)["body_sha256"])
    def test_pool(self):
        alt=dict(self.t,id="T2",url=self.t["url"]+"2")
        slots=[dict(slot="a",category=self.t["category"],region=self.t["region"],cases=[self.t,alt]),dict(slot="b",category=self.k["category"],region=self.k["region"],cases=[self.k])]
        observations={"T":(False,None),"T2":(True,page(alt,"TechCrunch")),"K":(True,page(self.k,"TheKMeal"))}
        sealed=q.p.digest(q.p.encoded(slots))
        a=q.preflight(slots,observations,sealed);self.assertEqual([x["id"] for x in a["cohort"]],["T2","K"]);self.assertFalse(a["writer_authorized"]);self.assertEqual(a["network_calls"],0)
        self.assertEqual(a,q.preflight(slots,observations,sealed))
        observations["T"]=(True,page(self.t,"TechCrunch"));self.assertEqual([x["id"] for x in q.preflight(slots,observations,sealed)["cohort"]],["T","K"])
        observations["K"]=(False,None);self.assertEqual(q.preflight(slots,observations,sealed)["cohort"],[])
        with self.assertRaises(q.p.net.Hold):q.preflight(slots,{**observations,"extra":(False,None)},sealed)
        with self.assertRaises(q.p.net.Hold):q.preflight(slots,{**observations,"T":(False,page(self.t,"TechCrunch"))},sealed)
    def test_plan_mutation_and_wrong_host(self):
        c=self.t;slots=[dict(slot="a",category=c["category"],region=c["region"],cases=[c])]
        sealed=q.p.digest(q.p.encoded(slots))
        modified=copy.deepcopy(slots);modified[0]["slot"]="b"
        with self.assertRaises(q.p.net.Hold):q.preflight(modified,{"T":(True,page(c,"TechCrunch"))},sealed)
        with self.assertRaises(q.p.net.Hold):q.qualify(dict(c,url="https://other.example/t"),page(c,"TechCrunch"))
    def test_hidden_or_multiple_headings(self):
        raw=page(self.t,"TechCrunch")
        for bad in (raw.replace(b"<main>",b"<main hidden>"),raw.replace(b"</main>",b"<h1>Other headline</h1></main>")):
            self.assertEqual(self.candidate(self.t,bad),"held")
if __name__=="__main__":unittest.main()
