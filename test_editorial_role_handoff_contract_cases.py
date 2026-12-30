import copy
from pathlib import Path
import unittest
import tempfile
import test_editorial_role_handoff_contract as p

def fixture():
    cases=[]; obs=[]; desk=[]
    routes=["kyiv_independent","row_latest","thekmeal_hiphop","stereogum_all","hypebeast_fashion"]
    for i,cid in enumerate(p.IDS):
        h=str(i)*64
        c=dict(case_id=cid,route_id=routes[i],url_hash=h,lane="fresh_declared" if i==0 else "contextual",reuse_prior=i==1)
        o=dict(c,**p.prior.FLAGS,status="metadata_review_candidate" if i==0 else "prior_context_review_reused" if i==1 else "held",reason="headline_unconfirmed" if i>1 else None)
        d=dict(case_id=cid,url_hash=h)
        if i<2:d["disposition"]=p.ANNOTATIONS[cid][-1]
        else:d.update(route=c["route_id"],role=p.ANNOTATIONS[cid][-1],desk_status="first_party_listing_only" if i==2 else "article_read")
        cases.append(c);obs.append(o);desk.append(d)
    return cases,obs,desk

class Cases(unittest.TestCase):
    def test_contrast_roles(self):
        r=p.project(*fixture());self.assertEqual([x["editorial_role"] for x in r["cases"]],["reported_event","reported_trend","artist_profile","reported_event","product_release"])
        self.assertEqual(p.summary(r)["roles"]["reported_event"],2)
    def test_listing_hold(self):
        r=p.project(*fixture())["cases"][2]
        self.assertEqual(r["next_review"],"obtain_original_body")
        self.assertFalse(r["writer_authorized"])
    def test_sensitivity(self):
        r=p.project(*fixture())["cases"][3]
        self.assertEqual(r["next_review"],"sensitive_claim_evidence_review")
        self.assertFalse(r["event_identity_verified"])
    def test_future_release_not_completed(self):
        r=p.project(*fixture())["cases"][4]
        self.assertEqual(r["temporal_relation"],"announced_future_release")
        self.assertEqual(r["event_ledger_action"],"none")
    def test_context_no_fake_event(self):
        r=p.project(*fixture())["cases"][1]
        self.assertEqual(r["temporal_relation"],"context_not_single_event")
        self.assertNotIn("event_id",r)
    def test_cannot_cross_source(self):
        a,b,c=fixture();c[0]["url_hash"]=c[1]["url_hash"]
        with self.assertRaises(ValueError):p.project(a,b,c)
    def test_prior_hold_not_overridden(self):
        a,b,c=fixture();b[2]["status"]="metadata_review_candidate"
        with self.assertRaises(ValueError):p.project(a,b,c)
    def test_parent_grant_not_accepted(self):
        a,b,c=fixture();b[0]["writer_authorized"]=True
        with self.assertRaises(ValueError):p.project(a,b,c)
    def test_missing_record(self):
        a,b,c=fixture()
        with self.assertRaises(ValueError):p.project(a,b,c[:-1])
    def test_duplicate_parent(self):
        a,b,c=fixture()
        with self.assertRaises(ValueError):p.project(a+[a[0]],b,c)
    def test_fake_listing_evidence(self):
        a,b,c=fixture();c[2]["desk_status"]="article_read"
        with self.assertRaises(ValueError):p.project(a,b,c)
    def test_wrong_role(self):
        a,b,c=fixture();c[2]["role"]="attributed_artist_legal_development_candidate"
        with self.assertRaises(ValueError):p.project(a,b,c)
    def test_false_source_ready_and_rank(self):
        a,b,c=fixture();r=p.project(a,b,c)
        for field,value in [("source_ready",True),("writer_authorized",True),("rank_authorized",True),("event_identity_verified",True),("publication_authorized",True),("placement","essential"),("event_id","invented"),("category_quota",1),("source_url_hash",a[0]["url_hash"]),("temporal_relation","completed_event")]:
            edited=copy.deepcopy(r);edited["cases"][4][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):p.validate(edited,a,b,c)
    def test_no_leak(self):
        r=p.project(*fixture()); self.assertNotIn("source_url_hash",str(p.summary(r)))
        self.assertEqual(p.summary(r)["writer_grants"],0)
    def test_actual_pins(self):
        roots=list(map(Path,(".v6020-input",".v6015-actual",".v6016-actual",".v6017-actual")))
        if not all(x.exists() for x in roots):self.skipTest("private archive inputs not available")
        inputs=p.checked(*roots)
        self.assertEqual(p.summary(p.project(*inputs))["case_count"],5)
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            for name in p.PINS:(dest/name).write_bytes((roots[0]/name).read_bytes()+b" ")
            with self.assertRaises(ValueError):p.checked(dest,*roots[1:])
if __name__=="__main__":unittest.main()
