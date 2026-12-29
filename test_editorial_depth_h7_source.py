"""V59.7.6b offline H7 status-page binding; no raw article archive/transport."""
import unittest
import test_editorial_incremental_value as iv

EVENT="H7"
URL="https://www.cheshireeast.gov.uk/highways_and_roads/roadworks/whitehall-brook-bridge-alderley-edge.aspx"
TITLE="Brook Lane Bridge, Alderley Edge"
REVIEW="Page last reviewed: 15 December 2026"
SOURCE_PIN="f77d300135ac9e770dc05bf32c32b175f06702f4a5eb6b479a4548b8e8c38925"
VIEW_PIN="5b98ff30955ef588902892c877850d57f75eef408b04ce11b13db07284e975e1"
PAYLOAD_PIN="67351204b180c6818753ba980c77e829648182a7d54941384335ddb16233de1a"
need,sha,canonical=iv.need,iv.sha,iv.canonical

def make_view(selected,title,review):
    # Only normalized direct visible main status paragraph is eligible.
    need(title==TITLE and review==REVIEW,"Reviewed identity drift")
    need(isinstance(selected,str) and len(selected.encode())==150 and sha(selected.encode())==SOURCE_PIN,"Reviewed status text drift")
    sid=EVENT+"-S1"
    v={"id":EVENT,"original_event":TITLE,"sources":[{"source_id":sid,"publisher":"Cheshire East Council","title":TITLE,"published_at":"unknown","url":URL}],
       "evidence":[{"unit_id":sid+"-P1","source_id":sid,"text":selected,"candidate_roles":["source_candidate"],"qualifications":[]},
                   {"unit_id":sid+"-P2","source_id":sid,"text":review,"candidate_roles":["context_candidate"],"qualifications":["頁面最後審閱日期，並非發布日期或事件發生日期。"]}],
       "editorial_cautions":["這是地方政府道路狀況頁；發布日期未披露，最後審閱日期不能當作發布日期或工程完成日期。單一官方來源，不能視為獨立證實。"]}
    need(sha(canonical(v))==VIEW_PIN,"Reviewed view drift")
    return v,[sid+"-P2"]

def prepare(selected,title,review):
    v,ids=make_view(selected,title,review)
    b=iv.prepare(v,ids,VIEW_PIN)[1]
    need(b.payload_sha256==PAYLOAD_PIN and len(b.payload)==4201,"Reviewed payload drift")
    return b

class Tests(unittest.TestCase):
    # Actual paragraph must be supplied transiently by reviewed acquisition.
    # These negative tests cannot simulate successful source eligibility.
    def test_unknown_source(self):
        with self.assertRaises(ValueError):prepare("Unreviewed status",TITLE,REVIEW)
    def test_wrong_identity(self):
        with self.assertRaises(ValueError):make_view("text","wrong",REVIEW)
        with self.assertRaises(ValueError):make_view("text",TITLE,"Published: 15 December 2026")
    def test_pins(self):
        for p in (SOURCE_PIN,VIEW_PIN,PAYLOAD_PIN):
            self.assertRegex(p,r"^[0-9a-f]{64}$")

if __name__=="__main__":unittest.main()
