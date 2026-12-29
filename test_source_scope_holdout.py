"""V59.7.2d: prospective structural adapter holdout validation; no production parser or Writer grant."""
import argparse,datetime as dt,hashlib,json,os,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_source_department_handoff as base
import test_source_scope_binding as prior
import test_sitemap_source_readiness as newsroom
import test_source_readiness_pilot as official
import test_newsroom_source_preparation as prep
from test_gdelt_discovery_pilot import UTC,FeedError,check_dispatch
from test_source_portfolio_pilot import write_outputs

VERSION="59.7.2d"
PARENT="52480695374"
PARENT_BLOB="fe14947a9aab9a0e4621901c4555e578d3acdd85"
SELECTION_BLOB="c631edff5618638a3e85f179921d940b49690862"
COHORT_BLOB="02998180d947f266157522a2dddb16be97c59864"
PRIOR_PIN="ee3d2fa231b5f7c1f30d09acff1e65ee6e216e69"
BASE_PIN="1fbc32692778286885c3247476bdac178e0c78b0"
IDS=("D1","D2")
REFS={
 "D1":(12,2178,"29cbfe4d8371166b868c03486d41712b12e15870b4ab88f27b443fe749675f10"),
 "D2":(6,1062,"810462ae75d897b9b391f370c58570845e439bca3429a5e8f05934708b58b3ab"),
}
ROBOTS={ch:base.ROBOTS[ch] for ch in ("kyiv_independent","hk_isd_zh")}
require=base.require

def verify_pins(root):
    prior.verify_pins(root)
    require(base.blob((root/"test_source_scope_binding.py").read_bytes())==PRIOR_PIN,"prior drift")

def freeze(folder):
    def read(name,pin):
        raw=(folder/name).read_bytes()
        require(base.blob(raw)==pin,"frozen input drift "+name)
        return json.loads(raw)
    p=read("scope-private.json",PARENT_BLOB)
    c=read("discovery-private.json",COHORT_BLOB)
    s=read("prospective-selection.json",SELECTION_BLOB)
    require(p["version"]=="59.7.2c" and p["run_id"]==PARENT and p["exact_scope_matches"]==2,"parent identity")
    require(c["version"]=="59.7.2a" and c["run_id"]==s["parent_cohort_run"]=="52476573127" and len(c["leads"])==91,"cohort drift")
    require(s["version"]==VERSION and s["parent_scope_run"]==PARENT and s["parent_scope_blob"]==PARENT_BLOB and s["parent_cohort_blob"]==COHORT_BLOB and not s["article_body_reviewed"] and not s["writer_authorized"],"selection scope")
    by={r["candidate_id"]:r for r in c["leads"]}
    require(tuple((r["case"],r["candidate_id"]) for r in s["selection"])==(("D1","kyiv_independent:17"),("D2","hk_isd_zh:8")),"case drift")
    result=[]
    for r in s["selection"]:
        source=by[r["candidate_id"]]
        require(r==dict(source,case=r["case"]) and not r["original_text_ready"] and r["age_bucket"]=="within_36h_declared_only","candidate drift")
        result.append(dict(id=r["case"],channel=r["channel"],link=r["link"],date=r["declared_date_utc"][:10] if r["channel"]=="hk_isd_zh" else r["declared_date_utc"],title=r.get("title","")))
    return result

normalize=prior.normalize
fingerprint=prior.fingerprint
metric=prior.metric
ZoneProbe=prior.ZoneProbe

SIDEBAR=re.compile(r"NewsFeedSideItem_item__[A-Za-z0-9_-]{1,30}$")

def structural_select(p):
    # Select solely from layout. No reference hash, lengths, first or largest preference.
    zones=[z for z,rows in p.pars.items() if rows]
    require(len(zones)<=32,"too_many_candidate_zones")
    excluded=[z for z in zones if p.descriptors[z]["tag"]=="article" and any(SIDEBAR.fullmatch(c) for c in p.descriptors[z]["classes"])]
    left=[z for z in zones if z not in excluded]
    top=[z for z in left if p.zones[z]==max(p.zones[x] for x in left)] if left else []
    return (top[0] if len(top)==1 else None,len(zones),len(excluded),len(top))

def kyiv(spec,raw,headers):
    old=newsroom.inspect(spec,raw,headers)
    result=dict(baseline_status=old["status"],baseline_reason=old.get("reason"))
    if old["status"]!="technical_candidate_pending_editorial_review" and old.get("reason")!="ambiguous_body":
        return dict(result,status="held",reason="baseline_gate_not_passed")
    p=ZoneProbe();p.feed(raw.decode("utf-8-sig"));p.close()
    require(not p.directive and not p.access_marker,"scope_gate")
    z,n,excluded,remaining=structural_select(p)
    result.update(candidate_zone_count=n,sidebar_zones_excluded=excluded,remaining_top_zones=remaining)
    if z is None:return dict(result,status="held",reason="unique_structural_zone_not_established",exact_match_count=0)
    # Independent desk fingerprint is used only AFTER structural choice.
    m=metric(p.pars[z],REFS[spec["id"]])
    return dict(result,status="exact_desk_scope_observed" if m["exact_desk_match"] else "held",
        reason=None if m["exact_desk_match"] else "desk_narrative_digest_mismatch",
        selected_zone=dict(zone=z,priority=p.zones[z],**p.descriptors[z],**m),exact_match_count=int(m["exact_desk_match"]))

hk_narrative=prior.hk_narrative

def hk(spec,raw,headers):
    old=official.assess(spec,raw,headers)
    p=official.ScopedHTML(True);p.feed(raw.decode("utf-8-sig"));p.close()
    require(p.body_hits==1 and not p.directive,"scope_gate")
    rows=p.rows()
    out=dict(baseline_status=old["status"],baseline_paragraphs=old["paragraphs"],baseline_characters=old["characters"],
             raw_scoped_row_lengths=[len(normalize(x)) for x in rows][:80])
    try:
        narrowed=hk_narrative(rows,spec["title"])
    except FeedError as e:
        return dict(out,status="held",reason=str(e),exact_match_count=0)
    m=metric(narrowed,REFS[spec["id"]])
    return dict(out,status="exact_desk_scope_observed" if m["exact_desk_match"] else "held",
        reason=None if m["exact_desk_match"] else "desk_narrative_digest_mismatch",
        narrowed=m,exact_match_count=int(m["exact_desk_match"]))

def observe(cases,get,now,rid,head):
    require(tuple(r["id"] for r in cases)==IDS,"case drift")
    start=now();reports=[]
    for spec in cases:
        ch=spec["channel"]
        r=dict(id=spec["id"],channel=ch,target=spec["link"],robots_status="unconfirmed",page_requests=0,
               original_source_ready=False,writer_authorized=False)
        try:
            raw,h=get(ROBOTS[ch])
            require(bool(raw.strip()) and not any(prep.DIRECTIVE.search(v) for k,v in h.items() if k.lower()=="x-robots-tag"),"robots_unconfirmed")
            if not prep.robot_rules(raw,spec["link"],agent=official.AGENT):
                r.update(status="held",reason="robots_disallowed",robots_status="disallowed")
            else:
                r.update(robots_status="allowed",page_requests=1)
                raw,h=get(spec["link"])
                r.update(kyiv(spec,raw,h) if ch=="kyiv_independent" else hk(spec,raw,h))
        except base.ERRORS as e:r.update(base.failure(e))
        reports.append(r)
    p=dict(version=VERSION,run_id=rid,head_sha=head,parent_run=PARENT,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),
        robots_requests=len(cases),page_requests=sum(r["page_requests"] for r in reports),exact_scope_matches=sum(r["status"]=="exact_desk_scope_observed" for r in reports),
        model_calls=0,source_ready_packets=0,publication_authorized=False,rank_authorized=False,raw_body_archived=False,independent_origins_verified=False,cases=reports)
    return p,project(p)

def project(p):
    return {**p,"cases":[{k:v for k,v in r.items() if k not in ("target","candidate_zones","selected_zone","raw_scoped_row_lengths","narrowed")} for r in p["cases"]]}

def verify_outputs(folder):
    names=("discovery-private.json","discovery-summary.json")
    raws={n:(folder/n).read_bytes() for n in names}
    p,s=(json.loads(raws[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    require(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in raws.items()},publication_authorized=False),"manifest mismatch")
    require(p["version"]==VERSION and p["parent_run"]==PARENT and s==project(p),"projection mismatch")
    require(tuple(r["id"] for r in p["cases"])==IDS and p["robots_requests"]==2 and p["page_requests"]==sum(r["page_requests"] for r in p["cases"])<=2 and all(r["page_requests"] in (0,1) for r in p["cases"]),"budget mismatch")
    require(p["exact_scope_matches"]==sum(r["status"]=="exact_desk_scope_observed" for r in p["cases"]) and p["model_calls"]==p["source_ready_packets"]==0 and not any(p[k] for k in ("publication_authorized","rank_authorized","raw_body_archived","independent_origins_verified")) and all(not r["original_source_ready"] and not r["writer_authorized"] for r in p["cases"]),"authorization mismatch")
    for r in p["cases"]:
        if r["status"]=="exact_desk_scope_observed":
            require(r["exact_match_count"]==1,"scope match count")
            q=r["selected_zone"] if r["id"]=="D1" else r["narrowed"]
            if r["id"]=="D1":require(r["remaining_top_zones"]==1,"structural uniqueness")
            require((q["paragraphs"],q["characters"],q["sha256"])==REFS[r["id"]],"reference mismatch")
    return p,s

class Tests(unittest.TestCase):
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_sidebar_excluded_by_structure(self):
        a="Synthetic intended paragraph. "*6;b="Unrelated longer sidebar body. "*12
        p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article class="NewsFeedSideItem_item__5V7ml"><p>{b}</p></article>');p.close()
        z,n,x,k=structural_select(p)
        self.assertEqual((n,x,k),(2,1,1));self.assertEqual(fingerprint(p.pars[z]),fingerprint([a]))
    def test_unknown_class_ambiguous(self):
        a="Synthetic paragraph. "*4;p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article class="NewsFeedSideItem_unknown"><p>{a}</p></article>');p.close()
        self.assertEqual(structural_select(p),(None,2,0,2))
    def test_only_sidebar_holds(self):
        a="Synthetic paragraph. "*4;p=ZoneProbe();p.feed(f'<article class="NewsFeedSideItem_item__abc"><p>{a}</p></article>');p.close()
        self.assertEqual(structural_select(p),(None,1,1,0))
    def test_hash_not_used_to_choose(self):
        a="Synthetic paragraph. "*4;b="Different equally eligible paragraph. "*4
        p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article><p>{b}</p></article>');p.close()
        self.assertEqual(structural_select(p),(None,2,0,2))
    def test_hk_narrow(self):
        self.assertEqual(hk_narrative(["標題","＊＊＊＊","第一段","第二段","完","日期"],"標題"),["第一段","第二段"])
    def test_hk_no_guesses(self):
        for rows in (["第一段","日期"],["第一段","完","內容","完"]):
            with self.assertRaises(FeedError):hk_narrative(rows,"標題")
    def test_no_retry(self):
        cases=[dict(id=i,channel=ch,link=url.replace("robots.txt","test")) for i,(ch,url) in zip(IDS,ROBOTS.items())]
        seen=[]
        def get(url):
            seen.append(url)
            if url in ROBOTS.values():return b"User-agent: *\nDisallow:\n",{}
            raise TimeoutError
        p,s=observe(cases,get,lambda:dt.datetime(2026,12,29,tzinfo=UTC),"1","a"*40)
        self.assertEqual(len(seen),4);self.assertEqual(p["page_requests"],2)
        self.assertEqual(p["exact_scope_matches"],0)
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/"out";write_outputs(q,p,s,version=VERSION);self.assertEqual(verify_outputs(q),(p,s))
    def test_robots_denied(self):
        cases=[dict(id=i,channel=ch,link=url.replace("robots.txt","test")) for i,(ch,url) in zip(IDS,ROBOTS.items())]
        p,_=observe(cases,lambda u:(b"User-agent: *\nDisallow: /\n",{}),lambda:dt.datetime(2026,12,29,tzinfo=UTC),"1","a"*40)
        self.assertEqual(p["page_requests"],0)
    def test_no_baseline_bypass(self):
        with patch.object(newsroom,"inspect",return_value={"status":"held","reason":"canonical_unconfirmed"}):
            self.assertEqual(kyiv({"id":"D1"},b"",{})["reason"],"baseline_gate_not_passed")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--self-test",action="store_true");ap.add_argument("--input",type=Path)
    ap.add_argument("--verify",type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--reservation",type=Path)
    a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    verify_pins(Path(__file__).resolve().parent)
    if a.verify:verify_outputs(a.verify);return
    if not a.input:ap.error("input required")
    cases=freeze(a.input)
    if not a.output and not a.reservation:return
    if not a.output or not a.reservation:ap.error("both reservation and output required")
    rid,head=check_dispatch(os.environ,a.reservation.read_text());require(not a.output.exists(),"output exists")
    os.umask(0o077)
    p,s=observe(cases,official.fetch,lambda:dt.datetime.now(UTC),rid,head)
    write_outputs(a.output,p,s,version=VERSION);verify_outputs(a.output)
    print(json.dumps(s,ensure_ascii=False))
if __name__=="__main__":main()
