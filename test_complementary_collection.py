"""V60.15 isolated prospective matched cohort. Metadata only; no event promotion."""
import argparse, contextlib, datetime as dt, hashlib, io, json, os, re, signal, tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, build_opener, ProxyHandler
import collect_news_v2 as ordinary
import test_specialist_discovery as base
import test_news_sitemap_discovery as sitemap
import test_source_portfolio_pilot as portfolio
import test_dual_window_discovery as dual
import test_specialist_layout_dates as music
import test_hypebeast_layout as fashion
import test_source_editorial_utility as utility

VERSION="60.15"
UTC=dt.timezone.utc
CAP=30
MAX_REQUESTS=49
SITES={r[0]:r for r in sitemap.ROUTES if r[0] in ("euronews","kyiv_independent")}
HK=next(r for r in portfolio.CHANNELS if r[0]=="hk_isd_zh")
ROW=next(r for r in dual.CHANNELS if r[0]=="row_latest")
MUSIC={r[0]:r for r in music.ROUTES}
ROUTES=(
    *((n,r[2],"newsroom",r[3],"sitemap") for n,r in SITES.items()),
    (HK[0],HK[6],"official","hong_kong_policy","rss"),
    (ROW[0],ROW[6],"newsroom","cross_regional_technology","rss"),
    *((n,r[1],r[3],r[4],"music_listing") for n,r in MUSIC.items()),
    (fashion.RID,fashion.ENDPOINT,fashion.ROLE,"fashion_candidate","fashion_listing"),
)
FLAGS=dict(source_ready=False,publication_time_verified=False,event_identity_verified=False,
           independent_origin_verified=False,editorial_value_verified=False)
LANES=("fresh_declared","contextual","unconfirmed","held")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def blob(data):return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def stamp(t):return t.isoformat()
def json_bytes(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def exact_fetch(url,agent):
    """One request to named URL, no redirects/retry; raw never saved."""
    req=Request(url,headers={"User-Agent":agent,"Accept-Encoding":"identity","Accept":"application/rss+xml, application/atom+xml, application/xml, text/xml, text/plain, text/html"})
    old=signal.signal(signal.SIGALRM,base.timed_out)
    signal.setitimer(signal.ITIMER_REAL,20)
    try:
        with build_opener(ProxyHandler({}),base.NoRedirect).open(req,timeout=20) as r:
            base.require(r.status==200 and r.geturl()==url,"unexpected_response")
            base.require(r.headers.get("Content-Encoding","identity").strip().lower()=="identity","content_encoding")
            base.require(not base.DIRECTIVE.search(r.headers.get("X-Robots-Tag","")),"header_directive")
            raw=r.read(base.MAX_BYTES+1)
            base.require(len(raw)<=base.MAX_BYTES,"response_limit")
            return raw
    finally:
        signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)

def collect_baseline(get,cutoff):
    """Run pinned original parser/filter/dedup; only replace clock and bounded transport."""
    calls=[]; log=io.StringIO()
    class Frozen(dt.datetime):
        @classmethod
        def now(cls,tz=None):return cutoff.astimezone(tz) if tz else cutoff.replace(tzinfo=None)
    def open_feed(req,timeout):
        i=len(calls);require(i<len(ordinary.FEEDS) and req.full_url==ordinary.FEEDS[i][2],"baseline route order")
        calls.append(req.full_url)
        raw=get(req.full_url,"DailyBrief RSS reader/1.0")
        # Hold unsafe input before giving bytes to legacy parser.
        base.require(not re.search(br"<!\s*(?:DOCTYPE|ENTITY)",raw,re.I),"unsafe_xml")
        return io.BytesIO(raw)
    with tempfile.TemporaryDirectory() as tmp:
        cwd=os.getcwd()
        try:
            os.chdir(tmp)
            with patch.object(ordinary,"datetime",Frozen),patch.object(ordinary,"urlopen",open_feed),contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
                try:ordinary.collect()
                except SystemExit as e:
                    if str(e)!="No recent articles collected":raise
            raw=Path("raw_news.json")
            data=json.loads(raw.read_bytes()) if raw.exists() else dict(collected_at=stamp(cutoff),articles=[])
        finally:os.chdir(cwd)
    require(calls==[r[2] for r in ordinary.FEEDS] and data["collected_at"]==stamp(cutoff),"baseline cohort/order")
    lines=[l for l in log.getvalue().splitlines() if l.startswith("WARNING ") or re.fullmatch(r".+ / .+: \d+ articles",l)]
    require(len(lines)==len(calls),"baseline route report")
    reports=[]
    for i,((category,publisher,url),line) in enumerate(zip(ordinary.FEEDS,lines)):
        prefix=f"{category} / {publisher}: "
        if line.startswith("WARNING "+prefix):
            status="held_or_failed";retained=0
        else:
            require(line.startswith(prefix),"baseline report binding")
            status="parsed";retained=int(line[len(prefix):].split()[0])
        reports.append(dict(route_id=f"baseline_{i+1:02}",category_hint=category,publisher_hint=publisher,status=status,requests=1,retained=retained))
    # Summaries intentionally discarded. No original body/actionable evidence grant.
    rows=[{k:r[k] for k in ("category","candidate_tags","source","title","url","published_at")} for r in data["articles"]]
    require(sum(r["retained"] for r in reports)==len(rows),"baseline retained census")
    return rows,reports

def comp_rows(raw,route,cutoff):
    n,endpoint,role,hint,kind=route
    out=[]
    if kind=="sitemap":
        rows,counts=sitemap.parse(raw,SITES[n],cutoff)
        for r in rows:out.append(dict(link=r["link"],lane="fresh_declared",declared_date_utc=r["declared_date_utc"],date_basis=r["date_basis"]))
    elif n==HK[0]:
        rows,counts,_,_,_=portfolio.collect_rows(raw,HK,cutoff)
        for r in rows:
            x=dict(link=r["link"],lane="fresh_declared",declared_date_utc=r["declared_date_utc"],date_basis="publisher_feed_declared_only",scope=r["scope"])
            if "title" in r:x["title"]=r["title"]
            out.append(x)
    elif n==ROW[0]:
        rows,counts,_,_=dual.collect(raw,ROW,cutoff)
        for r in rows:out.append(dict(link=r["link"],lane="fresh_declared" if r["age_bucket"]==dual.FRESH else "contextual",declared_date_utc=r["declared_date_utc"],date_basis="publisher_feed_declared_only"))
    elif kind=="music_listing":
        rows,counts=music.layout(raw,MUSIC[n],cutoff)
        for r in rows:out.append(dict(link=r["link"],lane="contextual" if r["calendar_bucket"]=="recent_calendar_7d" else "held",declared_calendar_date=r["declared_calendar_date"],date_basis=r["date_basis"]))
    elif kind=="fashion_listing":
        rows,counts=fashion.layout(raw,cutoff)
        for r in rows:
            lane={"contextual_discovery":"contextual","held":"held"}.get(r["lane"],"unconfirmed")
            x=dict(link=r["link"],lane=lane,date_basis=r["date_basis"],date_precision=r["date_precision"])
            for k in ("declared_calendar_date","display_timestamp_utc","display_window"):
                if k in r:x[k]=r[k]
            out.append(x)
    else:raise ValueError("route not configured")
    require(len(out)<=CAP and len({r["link"] for r in out})==len(out),"route cap/duplicate")
    return [dict(route_id=n,role_hint=role,coverage_hint=hint,**r,**FLAGS) for r in out],counts

def complementary(get,cutoff):
    reports=[];leads=[]
    for route in ROUTES:
        n,url,role,hint,kind=route
        r=dict(route_id=n,role_hint=role,coverage_hint=hint,robots_requests=1,listing_requests=0,status="held",retained=0)
        phase="robots"
        try:
            # Preserve current gate on known routes; no retries or alternate agents/URLs.
            agent=base.AGENT
            if kind=="sitemap":
                agent=sitemap.readiness.AGENT
                allowed=sitemap.robots_ok(get(SITES[n][1],agent),url)
            else:
                try:allowed=base.robot_policy(get(urljoin(url,"/robots.txt"),agent),url,False)
                except HTTPError as e:
                    if e.code!=404:raise
                    allowed=True;r["robots_status"]="not_found_404"
            r.setdefault("robots_status","allowed" if allowed else "disallowed")
            if allowed:
                phase="listing";r["listing_requests"]=1
                data=get(url,agent);rows,counts=comp_rows(data,route,cutoff)
                leads.extend(rows);r.update(status="parsed" if rows else "parsed_empty",retained=len(rows),counts=counts)
        except HTTPError as e:r.update(status="http_error",phase=phase,http_status=e.code)
        except (URLError,TimeoutError,OSError):r.update(status="network_failure",phase=phase)
        except (base.Hold,sitemap.gdelt.FeedError,UnicodeError,ValueError,RecursionError):
            r.update(status="held",phase=phase)
        reports.append(r)
    return leads,reports

def compare(b,leads):
    # Exact normalized URL membership, no redirect resolution, no inferred source independence.
    lookup={ordinary.url_key(r["url"]):r for r in b}
    require(len(lookup)==len(b),"duplicate baseline URL")
    results=[]
    for l in leads:
        key=ordinary.url_key(l["link"])
        if key in lookup:relation="same_normalized_url"
        elif l.get("title"):
            t=l["title"]
            hits=[(utility.signal(t,r["title"]),u) for u,r in lookup.items()]
            exact=any(x[0][2] for x in hits);strong=any(x[0][0]>=.38 and x[0][1]>=3 for x in hits)
            relation=("same_normalized_title" if exact else "strong_lexical_signal" if strong else "insufficient_comparable_tokens" if len(utility.tokens(t))<3 else "weak_or_no_lexical_signal")
        else:relation="link_only_no_title_comparison"
        results.append(dict(route_id=l["route_id"],link=l["link"],lane=l["lane"],relation=relation,**FLAGS))
    return results

def review_sample(c):
    # Contrast, not a category quota: at most two overlap/new-URL observations
    # per route in each fresh/context/unconfirmed lane. Exclude held.
    out=[]
    for r in ROUTES:
        for lane in LANES[:3]:
            for same in (True,False):
                rows=[x for x in c if x["route_id"]==r[0] and x["lane"]==lane and (x["relation"]=="same_normalized_url")==same]
                rows.sort(key=lambda x:hashlib.sha256(x["link"].encode()).hexdigest())
                out.extend(dict(route_id=x["route_id"],lane=lane,relation=x["relation"],url_hash=hashlib.sha256(x["link"].encode()).hexdigest()) for x in rows[:2])
    return out

def project(private):
    b=private["baseline"];l=private["leads"];c=compare(b,l)
    require(private["comparison"]==c,"comparison replay")
    br=private["baseline_routes"];cr=private["complementary_routes"]
    requests=sum(r["requests"] for r in br)+sum(r["robots_requests"]+r["listing_requests"] for r in cr)
    require(requests<=MAX_REQUESTS and len(br)==35 and len(cr)==7,"request/route cap")
    basekeys={ordinary.url_key(x["url"]) for x in b}
    newkeys={ordinary.url_key(x["link"]) for x in l}-basekeys
    return dict(version=VERSION,run_id=private["run_id"],head_sha=private["head_sha"],cutoff_utc=private["cutoff_utc"],finished_at_utc=private["finished_at_utc"],
        baseline_rows=len(b),baseline_status="empty" if not b else "partial" if any(r["status"]!="parsed" for r in br) else "all_routes_parsed",
        baseline_routes=br,complementary_routes=cr,baseline_google_urls=sum("news.google.com"==ordinary.urlsplit(x["url"]).hostname for x in b),
        complementary_observations=len(l),additional_distinct_normalized_urls=len(newkeys),
        complementary_lane_counts={k:sum(x["lane"]==k for x in l) for k in LANES},
        comparison_counts=dict(Counter(x["relation"] for x in c)),
        review_sample=review_sample(c),
        by_route={r[0]:dict(Counter(x["relation"] for x in c if x["route_id"]==r[0])) for r in ROUTES},
        comparable_fresh_new_urls=len({ordinary.url_key(x["link"]) for x in c if x["lane"]=="fresh_declared" and ordinary.url_key(x["link"]) not in basekeys}),
        requests=requests,model_calls=0,article_requests=0,media_requests=0,source_ready=0,publication_authorized=False,
        rank_authorized=False,registry_adopted=False,event_identity_verified=False,independent_origins_verified=False,
        scope="matched cutoff, sequential observations; legacy V2 parser with strict no-redirect bounded transport; metadata, not editorial utility")
def observe(get,now,run,head):
    cutoff=now()
    b,br=collect_baseline(get,cutoff)
    l,cr=complementary(get,cutoff)
    p=dict(version=VERSION,run_id=run,head_sha=head,cutoff_utc=stamp(cutoff),finished_at_utc=stamp(now()),baseline=b,baseline_routes=br,leads=l,complementary_routes=cr,comparison=compare(b,l))
    s=project(p);validate(p,s);return p,s
def validate(p,s):
    require(p["version"]==VERSION and s==project(p),"projection")
    require(tuple(r["route_id"] for r in p["complementary_routes"])==tuple(r[0] for r in ROUTES),"route identity")
    require(len(p["baseline_routes"])==len(ordinary.FEEDS) and all(r["requests"]==1 and r["retained"]<=CAP for r in p["baseline_routes"]),"baseline census")
    require(sum(r["retained"] for r in p["baseline_routes"])==len(p["baseline"]),"baseline rows")
    cutoff=dt.datetime.fromisoformat(p["cutoff_utc"])
    require(cutoff.utcoffset()==dt.timedelta(0) and cutoff<=dt.datetime.fromisoformat(p["finished_at_utc"]),"UTC cutoff")
    require(all(cutoff-dt.timedelta(hours=36)<=dt.datetime.fromisoformat(x["published_at"])<=cutoff+dt.timedelta(hours=1) for x in p["baseline"]),"baseline dates")
    for r,route in zip(p["complementary_routes"],ROUTES):
        require(r["role_hint"]==route[2] and r["coverage_hint"]==route[3],"route profile")
        rows=[x for x in p["leads"] if x["route_id"]==r["route_id"]]
        require(r["retained"]==len(rows)<=CAP and r["robots_requests"]==1 and r["listing_requests"] in (0,1),"route counts")
        require(not r["listing_requests"] or r["robots_status"] in ("allowed","not_found_404"),"robots admission")
        for x in rows:
            require(x["lane"] in LANES and x["role_hint"]==route[2] and x["coverage_hint"]==route[3] and all(x.get(k) is v for k,v in FLAGS.items()),"no promotion")
            require(route[4] not in ("music_listing","fashion_listing") or x["lane"]!="fresh_declared","listing dates are contextual or unconfirmed")
            require("title" not in x or (x["route_id"]==HK[0] and x.get("scope")=="official_channel_title"),"title scope")
            if x["lane"]=="fresh_declared":
                require(x["route_id"] in (*SITES,HK[0],ROW[0]) and dt.timedelta(0)<=cutoff-dt.datetime.fromisoformat(x["declared_date_utc"])<=dt.timedelta(hours=36),"fresh date")
    require(sum(r["retained"] for r in p["complementary_routes"])==len(p["leads"]),"lead census")
def write(out,p,s):
    out.mkdir(mode=0o700)
    files={"summary.json":json_bytes(s),"private-cohort.json":json_bytes(p)}
    files["manifest.json"]=json_bytes(dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()}))
    for n,b in files.items():
        with (out/n).open("xb") as f:f.write(b)
def verify(out):
    m=json.loads((out/"manifest.json").read_bytes())
    require(m["version"]==VERSION and set(m["files"])=={"summary.json","private-cohort.json"},"manifest")
    data={}
    for n,c in m["files"].items():
        b=(out/n).read_bytes();require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"member hash");data[n]=json.loads(b)
    p,s=data["private-cohort.json"],data["summary.json"];require((p["run_id"],p["head_sha"])==(m["run_id"],m["head_sha"]),"run binding");validate(p,s);return s
def main():
    a=argparse.ArgumentParser();a.add_argument("--output",type=Path,required=True);a.add_argument("--reservation",type=Path,required=True);args=a.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and args.reservation.read_text()==run+"\n" and not args.output.exists(),"dispatch")
    os.umask(0o077)
    p,s=observe(exact_fetch,lambda:dt.datetime.now(UTC),run,head);write(args.output,p,s);verify(args.output);print(json_bytes(s).decode(),end="")
if __name__=="__main__":main()
