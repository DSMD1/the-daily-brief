import copy,json,socket,unittest
from pathlib import Path
from urllib.error import URLError,HTTPError
import test_editorial_holdout_source_diagnostic as s
from test_editorial_evidence_handoff_cases import ARGS
from test_editorial_identity_recovery_cases import markup
class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.plan=s.freeze(Path(".v6033-input/holdout-plan.json"),*ARGS,*[Path(".v"+v+"-actual") for v in ("6029","6030","6030b","6030c","6030d","6031","6032","6033")])
    def raw(self,c,**kwargs):
        fixture=dict(c,id="E7" if c["route"]=="hypebeast_fashion" else "B02")
        return markup(fixture,brand=c["source"],og=c["title"],**kwargs).replace(b"2026-12-17",c.get("declared_date_utc",c.get("declared_calendar_date")).encode())
    def observe(self,fix=None):
        calls=[]
        def get(url):
            calls.append(url);c=next(x for x in self.plan["cases"] if url==x["url"] or url==s.urljoin(x["url"],"/robots.txt"))
            default=b"User-agent: *\nAllow: /\n" if url.endswith("/robots.txt") else self.raw(c)
            return fix(c,url,default) if fix else default
        r=s.observe(self.plan,get,"fake","fake");return r,calls
    def test_all_eligible_no_model(self):
        r,calls=self.observe();self.assertEqual(len(calls),6);self.assertEqual(len(set(calls)),6);self.assertEqual(r["model_calls"],0);self.assertTrue(all(x["stage"]=="eligible" for x in r["cases"]));self.assertNotIn("reported product announcement",json.dumps(r))
        changed=copy.deepcopy(r);changed["writer_authorized"]=True
        with self.assertRaises(s.p.net.Hold):s.validate(changed,self.plan)
    def test_source_transport(self):
        def fix(c,url,raw):
            if c["id"]=="J03" and url.endswith("/robots.txt"):raise URLError(socket.gaierror(-2,"sensitive host text"))
            return raw
        r,calls=self.observe(fix);x=r["cases"][2];self.assertEqual((x["stage"],x["network_kind"],x["page_requests"]),("robots_fetch","dns",0));self.assertNotIn("sensitive host text",json.dumps(r));self.assertEqual(len(calls),5)
    def test_robots_disallowed_and_http(self):
        def fix(c,url,raw):
            if c["id"]=="J01" and url.endswith("/robots.txt"):return b"User-agent: *\nDisallow: /\n"
            if c["id"]=="J02" and url==c["url"]:raise HTTPError(url,503,"private error",None,None)
            return raw
        r,calls=self.observe(fix);self.assertEqual(r["cases"][0]["stage"],"robots_policy");self.assertEqual(r["cases"][1]["http_status"],503);self.assertEqual(len(calls),5)
    def test_quote_typography_not_promoted(self):
        c=self.plan["cases"][0];raw=self.raw(dict(c,title=c["title"].replace("‘","'").replace("’","'")))
        x=s.candidate_diag(c,raw);self.assertEqual(x["stage"],"title");self.assertEqual(x["diagnostic"]["desk_title_relation"],"quote_typography_only");self.assertEqual(x["status"],"held")
    def test_date_delta(self):
        c=self.plan["cases"][1];raw=self.raw(c).replace(b"2026-12-08",b"2026-12-09")
        x=s.candidate_diag(c,raw);self.assertEqual(x["stage"],"date");self.assertEqual(x["diagnostic"]["date_observation"]["local_day_deltas"],[1]);s.validate_diag(x["diagnostic"])
    def test_access_and_canonical_guard(self):
        c=self.plan["cases"][0]
        x=s.candidate_diag(c,self.raw(c).replace(b"<article>",b'<article class="paywall">'));self.assertEqual(x["stage"],"access")
        raw=self.raw(c).replace(c["url"].encode(),b"https://techcrunch.com/other")
        x=s.candidate_diag(c,raw);self.assertEqual(x["stage"],"canonical")
    def test_publisher_conflict(self):
        c=self.plan["cases"][0]
        x=s.candidate_diag(c,self.raw(c,extra='<meta property="og:site_name" content="Other">'));self.assertEqual(x["stage"],"publisher")
    def test_body_cap(self):
        c=self.plan["cases"][0]
        raw=self.raw(c).replace(b"A reported product announcement with scoped details.",b"A"*3400)
        x=s.candidate_diag(c,raw);self.assertEqual(x["stage"],"body_binding");self.assertEqual(x["guard"],"body")
    def test_guard_no_raw_error(self):
        def fix(c,url,raw):
            if c["id"]=="J02" and url==c["url"]:raise s.p.net.Hold("untrusted error text")
            return raw
        r,_=self.observe(fix);self.assertEqual(r["cases"][1]["guard"],"other_guard");self.assertNotIn("untrusted error text",json.dumps(r))
if __name__=="__main__":unittest.main()
