"""V59.7.2a: one expanded same-cohort source portfolio observation.
Reuses frozen V59.7.1a parsers; source paths are hints, not evidence grants.
"""
import argparse
from collections import Counter,defaultdict
import datetime as dt
import hashlib,json,os,tempfile,unittest,urllib.error,urllib.parse
from pathlib import Path
import test_mixed_source_mini_edition as prior
import test_source_portfolio_pilot as portfolio
import test_dual_window_discovery as dual
import test_news_sitemap_discovery as sitemap
import test_newsroom_source_preparation as prep
import test_gdelt_discovery_pilot as gdelt

VERSION="59.7.2a"
ROUTES=("voa_east_asia","voa_technology","euronews","kyiv_independent","hk_isd_zh","uk_press","eu_trade","row_latest")
DIRECT={c[0]:c for c in (*portfolio.CHANNELS,*dual.CHANNELS) if c[0] in ROUTES}
SITEMAPS={r[0]:r for r in sitemap.ROUTES if r[0] in ROUTES}
MAX_REQUESTS,MAX_RETAINED=10,240
BASELINE=tuple(prior.ROUTES)
# Coverage labels are route hints, not event categories or importance weights.
# Historical readiness describes the route's demonstrated ceiling, not this article's readiness.
PROFILES={
 "voa_east_asia":("VOA",("east_asia","international"),"newsroom","prior_one_scoped_writer_case_KU151"),
 "voa_technology":("VOA",("technology","science"),"newsroom","same_family_prior_writer_not_this_feed_KU151"),
 "euronews":("Euronews",("international","europe"),"newsroom","exact_desk_body_prior_scope_held_KU156"),
 "kyiv_independent":("Kyiv Independent",("ukraine","regional_reporting"),"newsroom","prior_metadata_ok_body_ambiguous_KU144"),
 "hk_isd_zh":("HK ISD",("hong_kong","local_policy","public_data"),"official","desk_runner_scope_unresolved_KU156"),
 "uk_press":("GOV.UK",("united_kingdom","policy"),"official","prior_scoped_api_writer_KU148"),
 "eu_trade":("EU Commission",("trade","economics","europe"),"official","prior_metadata_only_KU137"),
 "row_latest":("Rest of World",("technology","cross_regional"),"newsroom","prior_context_genre_review_KU130"),
}
require=prior.require
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def verify_pins(root):
    prior.verify_pins(root)
    require(blob((root/"test_mixed_source_mini_edition.py").read_bytes())=="a02b7bded867a9998040badec6cbe6d19c6c9ea5","prior implementation drift")
    require(set(ROUTES)==set(DIRECT)|set(SITEMAPS)==set(PROFILES) and not set(DIRECT)&set(SITEMAPS),"route inventory")
    require(set(ROUTES)-set(BASELINE)=={"voa_technology","kyiv_independent","eu_trade"} and len(DIRECT)+2*len(SITEMAPS)==MAX_REQUESTS,"cohort drift")
    require(len(ROUTES)*portfolio.MAX_LEADS==MAX_RETAINED,"cap drift")

def meta(name):
    family,dimensions,role,history=PROFILES[name]
    if name in SITEMAPS:
        r=SITEMAPS[name]
        out=dict(channel=name,family_hint=family,role=role,coverage_hint=r[3],language_hint="unverified",discovery_method="news_sitemap",attribution=family,scope_reference=r[2])
    else:
        c=DIRECT[name]
        require((family,role)==(c[1],c[4]),"profile mismatch")
        out=dict(channel=name,family_hint=family,role=role,coverage_hint=c[2],language_hint=c[3],discovery_method=c[5],attribution=c[8],scope_reference=c[9])
    return {**out,"coverage_dimensions":list(dimensions),"prior_capability":history,"baseline_route":name in BASELINE}

def observe(get_direct,get_sitemap,now,rid,head):
    cutoff=now();require(cutoff.utcoffset()==dt.timedelta(0),"UTC required")
    channels=[];leads=[]
    for n in ROUTES:
        start=now();r={**meta(n),"started_at_utc":start.isoformat(),"feed_api_requests":0,"robots_requests":0,"sitemap_requests":0,"retained":0,"census":None,"status":"reserved"}
        try:
            if n in SITEMAPS:
                route=SITEMAPS[n];r.update(robots_requests=1,robots_status="unconfirmed",status="held_robots")
                raw,h=get_sitemap(route[1]);r["robots_response_bytes"]=len(raw)
                sitemap.require(not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"robots_header_directive")
                allowed=sitemap.robots_ok(raw,route[2]);r["robots_status"]="allowed_and_declared" if allowed else "disallowed"
                if not allowed:continue
                r.update(sitemap_requests=1,status="held_sitemap")
                raw,h=get_sitemap(route[2]);r["response_bytes"]=len(raw)
                sitemap.require(not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"sitemap_header_directive")
                rows,counts=sitemap.parse(raw,route,cutoff);extra={}
            else:
                r["feed_api_requests"]=1;raw=get_direct(DIRECT[n]);r["response_bytes"]=len(raw)
                if n=="row_latest":
                    rows,counts,dates,total=dual.collect(raw,DIRECT[n],cutoff);scopes={"publisher_feed_link_only":len(rows)}
                else:rows,counts,dates,scopes,total=portfolio.collect_rows(raw,DIRECT[n],cutoff)
                extra=dict(declared_dates=dates,metadata_scopes=scopes,provider_reported_total=total)
            items=[prior.lead(x,r,is_sitemap=n in SITEMAPS) for x in rows]
            account=prior.census(counts,"euronews" if n in SITEMAPS else n,len(items))
            r.update(status="parsed" if items else "parsed_empty",counts=counts,census=account,retained=len(items),**extra)
            leads.extend(items)
        except urllib.error.HTTPError as e:r.update(status="http_error",http_status=e.code)
        except (urllib.error.URLError,TimeoutError,OSError):r["status"]="network_failure"
        except (gdelt.FeedError,UnicodeError):r["status"]="rejected_metadata"
        finally:
            end=now();r.update(finished_at_utc=end.isoformat(),elapsed_seconds=round((end-start).total_seconds(),3));channels.append(r)
    memberships=defaultdict(list)
    for l in leads:memberships[l["link"]].append(l["candidate_id"])
    p=dict(version=VERSION,run_id=rid,head_sha=head,collected_at_utc=cutoff.isoformat(),finished_at_utc=now().isoformat(),population="expanded_same_cohort_metadata_and_route_capability_hints",prior_version="59.7.1a",
           channels=channels,leads=leads,url_memberships=[dict(link=k,candidate_ids=v) for k,v in memberships.items()],
           limits=dict(requests=MAX_REQUESTS,retained=MAX_RETAINED,per_route=30,fresh_declared_hours=36,row_context_hours=168,request_seconds=20,response_bytes=3_000_000),
           publication_authorized=False,rank_authorized=False,selection_performed=False,raw_xml_archived=False,independent_origins_verified=False,event_identity_verified=False,category_finalized=False,
           model_calls=0,publisher_page_requests=0,source_ready_packets=0)
    s=project(p);validate(p,s);return p,s

def project(p):
    s=prior.project(p)
    fresh=[l for l in p["leads"] if l["age_bucket"]==prior.FRESH and l["role"]=="newsroom"]
    family_counts=Counter(l["family_hint"] for l in fresh)
    s.update(fresh_newsroom_by_family_hint=dict(family_counts),
             fresh_newsroom_family_hint_count=len(family_counts),
             fresh_newsroom_largest_family_share=round(max(family_counts.values())/len(fresh),4) if fresh else None,
             incremental_route_retained=sum(l["channel"] not in BASELINE for l in p["leads"]),
             baseline_route_retained=sum(l["channel"] in BASELINE for l in p["leads"]),
             extra_route_only_distinct_urls=len({l["link"] for l in p["leads"] if l["channel"] not in BASELINE}-{l["link"] for l in p["leads"] if l["channel"] in BASELINE}))
    return s

def validate(p,s):
    require(s==project(p) and p["version"]==VERSION,"projection/version")
    require(tuple(r["channel"] for r in p["channels"])==ROUTES,"route census")
    require(s["feed_api_requests"]==6 and s["robots_requests"]==2 and 0<=s["sitemap_requests"]<=2 and s["requests_attempted"]<=MAX_REQUESTS,"request census")
    require(len(p["leads"])==sum(r["retained"] for r in p["channels"])<=MAX_RETAINED,"retained census")
    allowed={"candidate_id","channel","family_hint","role","coverage_hint","language_hint","position","link","declared_date_utc","age_bucket","date_basis","scope","publication_time_verified","original_text_ready"}
    ids=set();keys=set();members=defaultdict(list);cutoff=dt.datetime.fromisoformat(p["collected_at_utc"])
    require(cutoff.utcoffset()==dt.timedelta(0),"cutoff")
    for l in p["leads"]:
        n=l["channel"];m=meta(n)
        require(set(l) in (allowed,allowed|{"title"}) and all(l[k]==m[k] for k in ("family_hint","role","coverage_hint","language_hint")),"lead scope")
        require(type(l["position"]) is int and l["position"]>0 and l["candidate_id"]==f'{n}:{l["position"]}' and l["candidate_id"] not in ids and (n,l["link"]) not in keys,"identity")
        ids.add(l["candidate_id"]);keys.add((n,l["link"]));members[l["link"]].append(l["candidate_id"])
        host=(urllib.parse.urlsplit(SITEMAPS[n][2]).netloc,) if n in SITEMAPS else DIRECT[n][7]
        identity=gdelt.link_identity(l["link"]);require(identity is not None and identity[0] in host and identity[1]==l["link"],"URL scope")
        age=cutoff-dt.datetime.fromisoformat(l["declared_date_utc"])
        require((l["age_bucket"]==prior.FRESH and dt.timedelta(0)<=age<=dt.timedelta(hours=36)) or (n=="row_latest" and l["age_bucket"]==prior.CONTEXT and dt.timedelta(hours=36)<age<=dt.timedelta(hours=168)),"age scope")
        require(not l["publication_time_verified"] and not l["original_text_ready"],"unearned readiness")
        if n in SITEMAPS or n=="row_latest":require("title" not in l and l["scope"]==("publisher_sitemap_link_only" if n in SITEMAPS else "publisher_feed_link_only"),"link scope")
        if "title" in l:require(l["scope"].endswith("_title"),"title scope")
        if n.startswith("voa_"):require(("title" in l)==(l["scope"]=="voa_declared_origin_title"),"VOA title scope")
    require(p["url_memberships"]==[dict(link=k,candidate_ids=v) for k,v in members.items()],"membership")
    for r in p["channels"]:
        n=r["channel"];require(all(r[k]==v for k,v in meta(n).items()),"profile drift")
        require(r["retained"]==sum(l["channel"]==n for l in p["leads"])<=30,"route cap")
        require((r["feed_api_requests"],r["robots_requests"])==((0,1) if n in SITEMAPS else (1,0)) and r["sitemap_requests"] in ((0,1) if n in SITEMAPS else (0,)),"route request")
        require(not r["sitemap_requests"] or r["robots_status"]=="allowed_and_declared","robots gate")
        if r["status"] in ("parsed","parsed_empty"):require(r["census"]==prior.census(r["counts"],"euronews" if n in SITEMAPS else n,r["retained"]),"route accounting")
        else:require(r["census"] is None and r["retained"]==0,"unknown denominator")
    require(all(p[k] is False for k in ("publication_authorized","rank_authorized","selection_performed","raw_xml_archived","independent_origins_verified","event_identity_verified","category_finalized")) and all(p[k]==0 for k in ("model_calls","publisher_page_requests","source_ready_packets")),"scope drift")
def verify_outputs(folder):
    raws={n:(folder/n).read_bytes() for n in ("discovery-private.json","discovery-summary.json")};p,s=(json.loads(v) for v in raws.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    require(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],publication_authorized=False,files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in raws.items()}),"manifest mismatch")
    validate(p,s);return p,s

class Tests(unittest.TestCase):
    t=dt.datetime(2026,12,29,4,tzinfo=gdelt.UTC)
    def direct(self,c):
        if c[5]=="uk":return b'{"results":[{"title":"fixture","link":"/government/news/fixture","public_timestamp":"2026-12-29T03:00:00Z"}]}'
        return prior.Tests().rss(c[7][0],dates=("Tue, 29 Dec 2026 03:00:00 GMT",))
    def site(self,u):
        route=next(r for r in SITEMAPS.values() if u in r[1:3])
        if u==route[1]:return ("User-agent: *\nDisallow:\nSitemap: "+route[2]).encode(),{}
        return sitemap.Tests().doc(route,("2026-12-29T03:00:00Z",)),{}
    def batch(self,d=None,s=None):return observe(d or self.direct,s or self.site,lambda:self.t,"1","a"*40)
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_batch(self):
        p,s=self.batch();self.assertEqual(s["requests_attempted"],10);self.assertEqual(s["retained"],8);self.assertEqual(s["fresh_newsroom_family_hint_count"],4);self.assertEqual(s["fresh_newsroom_by_family_hint"]["VOA"],2);self.assertEqual(s["incremental_route_retained"],3);self.assertEqual(s["extra_route_only_distinct_urls"],2);self.assertNotIn("FIXTURE TITLE",str(s))
    def test_same_family_no_false_diversity(self):
        _,s=self.batch();self.assertEqual(s["fresh_newsroom_largest_family_share"],.4)
    def test_robots_hold(self):
        def f(u):
            if u==SITEMAPS["kyiv_independent"][1]:return b"User-agent: *\nDisallow: /\n",{}
            return self.site(u)
        _,s=self.batch(s=f);self.assertEqual(s["requests_attempted"],9);self.assertEqual(s["unknown_denominator_routes"],["kyiv_independent"])
    def test_direct_failure(self):
        def d(c):
            if c[0]=="eu_trade":raise urllib.error.HTTPError(c[6],403,"held",{},None)
            return self.direct(c)
        _,s=self.batch(d=d);self.assertEqual(s["requests_attempted"],10);self.assertEqual(s["unknown_denominator_routes"],["eu_trade"])
    def test_link_only(self):
        p,_=self.batch();self.assertTrue(all("title" not in x for x in p["leads"] if x["channel"] in (*SITEMAPS,"row_latest")))
    def test_scope_reject(self):
        p,s=self.batch();p["leads"][0]["original_text_ready"]=True
        with self.assertRaises(ValueError):validate(p,project(p))
    def test_profile_drift(self):
        p,s=self.batch();p["channels"][0]["coverage_dimensions"]=["fake"]
        with self.assertRaises(ValueError):validate(p,project(p))
    def test_manifest(self):
        p,s=self.batch()
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/"out";portfolio.write_outputs(q,p,s,version=VERSION);self.assertEqual(verify_outputs(q),(p,s))
            (q/"discovery-summary.json").write_text("{}")
            with self.assertRaises(ValueError):verify_outputs(q)
    def test_empty(self):
        def d(c):return b'{"results":[]}' if c[5]=="uk" else b"<rss><channel/></rss>"
        def f(u):
            route=next(r for r in SITEMAPS.values() if u in r[1:3])
            return self.site(u) if u==route[1] else (sitemap.Tests().doc(route,()),{})
        _,s=self.batch(d,f);self.assertEqual(s["next_status"],"stop_empty_cohort");self.assertIsNone(s["fresh_newsroom_largest_family_share"])

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--self-test",action="store_true");ap.add_argument("--reservation",type=Path);ap.add_argument("--verify",type=Path);ap.add_argument("--output",type=Path);a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    verify_pins(Path(__file__).resolve().parent)
    if a.verify:verify_outputs(a.verify);return
    if not a.reservation or not a.output:ap.error("reservation and output required")
    rid,head=gdelt.check_dispatch(os.environ,a.reservation.read_text());require(not a.output.exists(),"output exists");os.umask(0o077)
    p,s=observe(portfolio.fetch_once,sitemap.fetch,lambda:dt.datetime.now(gdelt.UTC),rid,head)
    portfolio.write_outputs(a.output,p,s,version=VERSION);verify_outputs(a.output);print(gdelt.json_bytes(s).decode(),end="")

if __name__=="__main__":main()
