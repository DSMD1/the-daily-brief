"""V59.7.6c exact H9 source projection; full substantive article, no model."""
import unittest
import test_editorial_incremental_value as iv
import test_editorial_intelligence_u2 as prior

EVENT="H9"
URL="https://www.gov.uk/government/news/kings-award-for-voluntary-service-honours-groups-across-wales"
TITLE="King's Award for Voluntary Service honours groups across Wales"
DATE="2026-11-18"
ISSUER="Wales Office, Department for Digital, Culture, Media and Sport, Vicky Foxcroft MP and The Rt Hon Stephen Kinnock MP"
ALL_PIN="6efd49292b070e28dd576cb2154bc49a820d5245d3f2ccb3804e3bd4a2d51d19"
SELECTED_PIN="58ca1c0093a98c5785ce732d42f46a1a2b0609d7a7126dbb28745997aa98f9a2"
VIEW_PIN="e6528d9b89ff9e67e4b8a8f80d250f6e8793d765d32062ce72814d93b6630dd8"
PAYLOAD_PIN="1ce1fc166462834918c03cf435624a8ef8b7b75ebea3d6ea8869170efca93c7a"
GROUPS=((0,6),(6,10),(10,13),(13,17),(17,23),(23,24),(24,25))
need,sha,canonical=iv.need,iv.sha,iv.canonical

def make_view(rows,title,date,issuer,genre):
    need((title,date,issuer,genre)==(TITLE,DATE,ISSUER,"Press release"),"Reviewed identity drift")
    need(len(rows)==26 and rows[-1]=="ENDS" and len(" ".join(rows))==4729 and sha("\n".join(rows).encode())==ALL_PIN,"Reviewed full narrative drift")
    # Lossless coalescing: overview, each attributed quote, recipient list,
    # assessment, nominations. Only administrative ENDS removed.
    units=["\n".join(rows[a:b]) for a,b in GROUPS]
    need("\n".join(units)=="\n".join(rows[:-1]) and sha("\n".join(units).encode())==SELECTED_PIN,"Narrative selection drift")
    sid=EVENT+"-S1"
    v=prior.fresh.make_view({"event":EVENT,"title":TITLE,"sources":[{"source_id":sid,"publisher":"GOV.UK","title":TITLE,"published_at":DATE,"url":URL}],"units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":s} for i,s in enumerate(units,1)]})
    v["editorial_cautions"]+=["這是歷史官方公告樣本，時間以公告當日為準；內容是政府說法，非獨立查證；不得當成今天的新聞。"]
    v,report=prior.identity.prepare(v,[{"source_id":sid,"page_url":URL,"published_at":DATE,"channel":"uk_press","observations":[{"kind":"issuer_statement","locator":"same_page_issuer_description","text":ISSUER},{"kind":"visible_genre","locator":"same_page_visible_genre","text":"Press release"}]}])
    need(report["original_body_units"]==7 and report["identity_units"]==2 and sha(canonical(v))==VIEW_PIN,"Frozen view drift")
    return v,[u["unit_id"] for u in report["identity_unit_links"]]

def prepare(rows,title,date,issuer,genre):
    v,ids=make_view(rows,title,date,issuer,genre)
    b=iv.prepare(v,ids,VIEW_PIN)[1]
    need(b.payload_sha256==PAYLOAD_PIN and len(b.payload)==10974,"Reviewed payload drift")
    return b

class Tests(unittest.TestCase):
    def test_unknown_source(self):
        with self.assertRaises(ValueError):prepare(["fake"]*26,TITLE,DATE,ISSUER,"Press release")
    def test_identity_drift(self):
        with self.assertRaises(ValueError):make_view([],TITLE,"2026-12-29",ISSUER,"Press release")
    def test_groups_lossless(self):
        self.assertEqual([i for a,b in GROUPS for i in range(a,b)],list(range(25)))

if __name__=="__main__":unittest.main()
