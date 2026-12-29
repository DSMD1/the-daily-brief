"""V59.7.2c: bounded scope diagnostics; no production parser or Writer grant."""
import argparse,datetime as dt,hashlib,json,os,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_source_department_handoff as base
import test_sitemap_source_readiness as newsroom
import test_source_readiness_pilot as official
import test_newsroom_source_preparation as prep
from test_gdelt_discovery_pilot import UTC,FeedError,check_dispatch
from test_source_portfolio_pilot import write_outputs

VERSION="59.7.2c"
PARENT="52477922679"
PARENT_BLOB="0ca40098707b74c1efdb6ca8ac500363e8dc4f76"
BASE_PIN="1fbc32692778286885c3247476bdac178e0c78b0"
IDS=("C1b","C2")
REFS={
 "C1b":(14,2252,"99e090ce8db371bc5a1959bb1b9a8b3a5ae79eee72028ba4f2913e739b3852fa"),
 "C2":(6,710,"5192469ee83026e152934636a1913ca20d5958e3416c92c5dced1331d27cf285"),
}
ROBOTS={ch:base.ROBOTS[ch] for ch in ("kyiv_independent","hk_isd_zh")}
require=base.require

def verify_pins(root):
    base.verify_pins(root)
    require(base.blob((root/"test_source_department_handoff.py").read_bytes())==BASE_PIN,"base drift")

def freeze(folder):
    cases=base.freeze(folder)
    raw=(folder/"handoff-private.json").read_bytes()
    require(base.blob(raw)==PARENT_BLOB,"parent drift")
    parent=json.loads(raw)
    require(parent["run_id"]==PARENT and parent["version"]=="59.7.2b","parent identity")
    by={r["id"]:r for r in parent["cases"]}
    require(by["C1b"]["reason"]=="ambiguous_body" and by["C2"]["retention_scope"]=="hk_linked_body_scope_unconfirmed","blocker drift")
    selected=[r for r in cases if r["id"] in IDS]
    require(tuple(r["id"] for r in selected)==IDS and all(r["link"]==by[r["id"]]["target"] for r in selected),"target drift")
    return selected

def normalize(x):
    return " ".join(x.replace("\u200b","").split())

def fingerprint(rows):
    rows=[normalize(x) for x in rows]
    rows=[x for x in rows if x]
    return (len(rows),sum(map(len,rows)),hashlib.sha256("\n".join(rows).encode()).hexdigest())

def metric(rows,ref):
    n,c,h=fingerprint(rows)
    return dict(paragraphs=n,characters=c,sha256=h,exact_desk_match=(n,c,h)==ref)

class ZoneProbe(newsroom.ScopedHTML):
    """Same existing scoped parser. Capture only structural tokens, not raw prose."""
    def __init__(self):
        super().__init__();self.descriptors={}
    def handle_starttag(self,tag,attrs):
        prev=self.next_zone
        super().handle_starttag(tag,attrs)
        if self.next_zone>prev:
            a=dict(attrs)
            safe=lambda x:bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,60}",x))
            self.descriptors[self.next_zone]=dict(tag=tag,classes=sorted(set(x for x in (a.get("class") or "").split() if safe(x)))[:8],
                explicit_itemprop=a.get("itemprop")=="articleBody",depth=len(self.stack))

def zone_metrics(p,ref):
    zones=[z for z,rows in p.pars.items() if rows]
    if not zones:return []
    priority=max(p.zones[z] for z in zones)
    # Bound the structural diagnostic rather than selecting longest or first.
    zones=[z for z in zones if p.zones[z]==priority]
    require(len(zones)<=32,"too_many_equal_priority_zones")
    return [dict(zone=z,priority=priority,**p.descriptors[z],**metric(p.pars[z],ref)) for z in zones]

def kyiv(spec,raw,headers):
    old=newsroom.inspect(spec,raw,headers)
    result=dict(baseline_status=old["status"],baseline_reason=old.get("reason"))
    if old["status"]!="technical_candidate_pending_editorial_review" and old.get("reason")!="ambiguous_body":
        return dict(result,status="held",reason="baseline_gate_not_passed")
    p=ZoneProbe();p.feed(raw.decode("utf-8-sig"));p.close()
    require(not p.directive and not p.access_marker,"scope_gate")
    zones=zone_metrics(p,REFS[spec["id"]])
    matches=sum(z["exact_desk_match"] for z in zones)
    return dict(result,status="exact_desk_scope_observed" if matches==1 else "held",
        reason=None if matches==1 else "unique_desk_zone_not_established",candidate_zones=zones,
        candidate_zone_count=len(zones),exact_match_count=matches)

def hk_narrative(rows,title):
    """Only explicit existing official body container; remove exact layout boundaries."""
    rows=[normalize(x) for x in rows if normalize(x)]
    ends=[i for i,x in enumerate(rows) if x=="完"]
    if len(ends)!=1:raise FeedError("unique_end_marker_unconfirmed")
    rows=rows[:ends[0]]
    # No substring dropping, fuzzy merge, longest-row choice or digest-driven trimming.
    while rows and (rows[0]==normalize(title) or re.fullmatch(r"[＊*]{3,}",rows[0])):
        rows=rows[1:]
    if not rows:raise FeedError("empty_narrative")
    return rows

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
    return {**p,"cases":[{k:v for k,v in r.items() if k not in ("target","candidate_zones","raw_scoped_row_lengths","narrowed")} for r in p["cases"]]}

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
            q=[z for z in r["candidate_zones"] if z["exact_desk_match"]][0] if r["id"]=="C1b" else r["narrowed"]
            require((q["paragraphs"],q["characters"],q["sha256"])==REFS[r["id"]],"reference mismatch")
    return p,s

class Tests(unittest.TestCase):
    def test_pins(self):verify_pins(Path(__file__).resolve().parent)
    def test_zone_distinction(self):
        a="Synthetic reference article body sentence. "*4;b="Unrelated visible article content. "*4
        p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article class="other"><p>{b}</p></article>');p.close()
        z=zone_metrics(p,fingerprint([a]))
        self.assertEqual(len(z),2);self.assertEqual(sum(x["exact_desk_match"] for x in z),1)
        self.assertNotIn(a.strip(),json.dumps(z))
    def test_duplicate_is_not_unique(self):
        a="Synthetic body paragraph. "*4;p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article><p>{a}</p></article>');p.close()
        self.assertEqual(sum(x["exact_desk_match"] for x in zone_metrics(p,fingerprint([a]))),2)
    def test_hidden_exclusion(self):
        a="Synthetic reference paragraph. "*4;p=ZoneProbe();p.feed(f'<article><p>{a}</p></article><article hidden><p>{a}</p></article>');p.close()
        self.assertEqual(len(zone_metrics(p,fingerprint([a]))),1)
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
            self.assertEqual(kyiv({"id":"C1b"},b"",{})["reason"],"baseline_gate_not_passed")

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
