"""V60.16: frozen candidate retrieval and scoped original-page review. No Writer/production grants."""
import argparse, collections, datetime as dt, hashlib, json, os, re, unicodedata
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from urllib.error import HTTPError, URLError
import test_complementary_collection as parent
import test_source_editorial_utility as lexical
import test_newsroom_source_preparation as prep
import test_specialist_discovery as base
from html.parser import HTMLParser

VERSION="60.16"
PARENT_RUN="52755316187"
PARENT_HEAD="47fb09d0a7d28cd85eeb134072772f1e0966f34d"
PINS={"private-cohort.json":"35390d9ad3b9785f6a8d8fdfcc69a4b6a9a2201c","summary.json":"9e470fae5ef5182e2d591c4eaa941a0e5c159c31","manifest.json":"5defba24e5098ee611b50012296cd23c8610e097"}
REVIEW_PIN="8d959a42f44b5e6d3e8d3ac74adcac8808e1f59d"
REVIEW_ROUTES=("euronews","kyiv_independent","row_latest","thekmeal_hiphop","stereogum_all","hypebeast_fashion")
PRIOR_REVIEW_HASH="6163736b2a9ff9ed310671dcc19166d30cf43f872142b8a4832583e74d953f56"
PRIOR_REVIEW_BLOB="cbac7bac8ce9f428f895d1aae6a5a6ac8e6671cf"
FLAGS=dict(event_identity_verified=False,publication_time_verified=False,independent_origin_verified=False,editorial_value_verified=False,source_ready=False,writer_authorized=False)
require=parent.require
def digest(t):return hashlib.sha256(t.encode()).hexdigest()
def grams(t):
    chunks=re.findall(r"[\u3400-\u9fff]+",unicodedata.normalize("NFKC",t))
    return {v[i:i+2] for v in chunks for i in range(len(v)-1)}
def cjk_score(a,b):
    a,b=grams(a),grams(b)
    return len(a&b)/len(a|b) if a and b else 0.0
def matches(t,baseline):
    rows=[]
    for b in baseline:
        a,shared,exact=lexical.signal(t,b["title"]);z=cjk_score(t,b["title"])
        q=max(a,z)
        if q>0 or exact:rows.append(dict(baseline_url_hash=digest(b["url"]),exact=exact,english_score=round(a,6),english_shared=shared,cjk_score=round(z,6),retrieval_score=round(q,6)))
    return sorted(rows,key=lambda x:(not x["exact"],-x["retrieval_score"],x["baseline_url_hash"]))[:3]
def freeze(folder):
    for n,h in PINS.items():require(parent.blob((folder/n).read_bytes())==h,"frozen member drift")
    s=parent.verify(folder);p=json.loads((folder/"private-cohort.json").read_bytes())
    require(s["run_id"]==PARENT_RUN and s["head_sha"]==PARENT_HEAD and len(p["baseline"])==557 and len(s["review_sample"])==16,"frozen parent")
    by={(r["route_id"],digest(r["link"])):r for r in p["leads"]}
    chosen=[];seen=set()
    # First stable hash in each available non-HK route/lane stratum from original frozen sample.
    for c in s["review_sample"]:
        n=c["route_id"];lane=c["lane"]
        if n not in REVIEW_ROUTES or (n,lane) in seen:continue
        row=by[n,c["url_hash"]];require(row["lane"]==lane and all(row[k] is False for k in parent.FLAGS),"prior scope")
        target=prep.target_url(row["link"],n) if n=="row_latest" else row["link"]
        u=urlsplit(target);route=next(r for r in parent.ROUTES if r[0]==n)
        require(u.scheme=="https" and u.hostname==urlsplit(route[1]).hostname and not u.username and not u.password and u.port in (None,443) and not u.query and not u.fragment,"exact page scope")
        require(u.path not in ("","/") and not re.search(r"\.(?:mp3|wav|mp4|m4a|aac|ogg|pdf|png|jpg|webp|zip|xml)$",u.path,re.I),"article only")
        seen.add((n,lane));chosen.append(dict(case_id=f"E{len(chosen)+1}",route_id=n,lane=lane,url_hash=c["url_hash"],target=target,
            declared_date_utc=row.get("declared_date_utc"),declared_calendar_date=row.get("declared_calendar_date"),display_timestamp_utc=row.get("display_timestamp_utc"),
            reuse_prior=(c["url_hash"]==PRIOR_REVIEW_HASH)))
    require(len(chosen)==8 and {x["route_id"] for x in chosen}==set(REVIEW_ROUTES) and sum(x["reuse_prior"] for x in chosen)==1,"fixed cases")
    return p,s,chosen

def offline(folder,review_file):
    p,s,cases=freeze(folder);raw=review_file.read_bytes();require(parent.blob(raw)==REVIEW_PIN,"prior review pin")
    r=json.loads(raw);known=r["hk_title_diagnostic"]["likely_existing_examples"]
    rows=[]
    sample={x["url_hash"] for x in s["review_sample"] if x["route_id"]=="hk_isd_zh"}
    for x in p["leads"]:
        if x["route_id"]!="hk_isd_zh":continue
        rows.append(dict(candidate_url_hash=digest(x["link"]),retrieval_candidates=matches(x["title"],p["baseline"]),review_sample=digest(x["link"]) in sample,**FLAGS))
    index={x["candidate_url_hash"]:x for x in rows};require(len(index)==30 and len(sample)==2,"HK review census")
    labels=[]
    for k in known:
        x=index[k["candidate_url_hash"]];rank=next((i+1 for i,v in enumerate(x["retrieval_candidates"]) if v["baseline_url_hash"]==k["baseline_url_hash"]),None)
        labels.append(dict(candidate_url_hash=k["candidate_url_hash"],known_baseline_url_hash=k["baseline_url_hash"],retrieved_rank=rank))
    return dict(version=VERSION,parent_run=PARENT_RUN,scope="offline CJK+English retrieval; five known exploratory examples not holdout; no event decision",hk_titles=len(rows),baseline_titles=len(p["baseline"]),known_examples=len(labels),known_top3=sum(x["retrieved_rank"] is not None for x in labels),known_examples_retrieval=labels,rows=rows,selected_cases=[{k:v for k,v in x.items() if k!="target"} for x in cases],source_requests=0,model_calls=0,publication_authorized=False)

HIDDEN=re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)",re.I)
EXCLUDE=re.compile(r"(^|[-_\s])(paywall|subscription|subscribe|recommendations?|related|advert|cookie|sidebar|promo)([-_\s]|$)",re.I)
ACCESS=re.compile(r"(^|[-_\s])(paywall|subscriber-only|premium-only|locked-content)([-_\s]|$)",re.I)
KYIV_SIDE=re.compile(r"NewsFeedSideItem_item__[A-Za-z0-9_-]{1,30}")
def masked(tag,a,route):
    marker=(a.get("class") or "")+" "+(a.get("id") or "")
    return bool(HIDDEN.search(a.get("style") or "") or EXCLUDE.search(marker) or
        (route=="kyiv_independent" and tag=="article" and any(KYIV_SIDE.fullmatch(x) for x in (a.get("class") or "").split())))
class Page(prep.ArticleHTML):
    """Local narrow wrapper around prior scoped parser, reuses KU161/162 sidebar rule."""
    def __init__(self,route):
        super().__init__();self.route=route;self.access_marker=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);marker=(a.get("class") or "")+" "+(a.get("id") or "")
        if ACCESS.search(marker):self.access_marker=True
        if masked(tag,a,self.route):attrs=[*attrs,("hidden","")]
        super().handle_starttag(tag,attrs)
class VisibleGenre(HTMLParser):
    # Same-page visible semantic section/byline, only one unmasked article root.
    def __init__(self,route):
        super().__init__(convert_charrefs=True);self.route=route;self.stack=[];self.active=[];self.rows=[];self.roots=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);outer=self.stack[-1] if self.stack else ("",False,False)
        hidden=outer[1] or tag in ("script","style","noscript","nav","footer","aside","figure","form") or "hidden" in a or a.get("aria-hidden")=="true" or masked(tag,a,self.route)
        inside=outer[2] or tag=="article"
        if tag=="article" and not hidden:self.roots+=1
        if tag not in prep.VOID:
            self.stack.append((tag,hidden,inside))
            if inside and not hidden:
                props=(a.get("itemprop") or "").split();rel=(a.get("rel") or "").lower().split()
                if "author" in props or "author" in rel:self.active.append((len(self.stack),"author_byline",[]))
                elif "articleSection" in props:self.active.append((len(self.stack),"visible_genre",[]))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                done=[x for x in self.active if x[0]>=i+1];self.active=[x for x in self.active if x[0]<i+1]
                for _,k,parts in done:
                    v=" ".join("".join(parts).split())
                    if 0<len(v)<=256:self.rows.append(dict(kind=k,text=v))
                del self.stack[i:];break
    def handle_data(self,data):
        if self.stack and not self.stack[-1][1]:
            for _,_,parts in self.active:parts.append(data)
def same_page(value,target):
    if isinstance(value,dict):value=value.get("@id") or value.get("url")
    if not isinstance(value,str) or not value.strip():return False
    try:
        a=urlsplit(urljoin(target,value));b=urlsplit(target)
        return a.scheme=="https" and a.netloc==b.netloc and a.path.rstrip("/")==b.path.rstrip("/") and not a.query and not a.fragment
    except ValueError:return False
def restricted(a):
    if str(a.get("isAccessibleForFree","")).lower()=="false":return True
    parts=a.get("hasPart",[]);parts=parts if isinstance(parts,list) else [parts]
    return any(isinstance(x,dict) and str(x.get("isAccessibleForFree","")).lower()=="false" for x in parts)

def date_decision(values,spec):
    dates=[];stamps=[]
    for v in values:
        if not isinstance(v,str):return "invalid_or_conflicting"
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):dates.append(dt.date.fromisoformat(v));continue
            if v.endswith("-00:00"):return "invalid_or_conflicting"
            t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
            if t.utcoffset() is None:return "invalid_or_conflicting"
            dates.append(t.date());stamps.append(t.astimezone(dt.timezone.utc))
        except (ValueError,TypeError):return "invalid_or_conflicting"
    if not dates:return "no_explicit_publication_declaration"
    if max(dates)-min(dates)>dt.timedelta(days=1) or (stamps and max(stamps)-min(stamps)>dt.timedelta(hours=2)):return "invalid_or_conflicting"
    if spec.get("declared_date_utc"):
        ref=dt.datetime.fromisoformat(spec["declared_date_utc"])
        if stamps and all(abs(t-ref)<=dt.timedelta(hours=2) for t in stamps) and all(abs((d-ref.date()).days)<=1 for d in dates):return "timestamp_declaration_agrees"
        if not stamps and all(d==ref.date() for d in dates):return "calendar_only"
        return "invalid_or_conflicting"
    if spec.get("declared_calendar_date"):
        ref=dt.date.fromisoformat(spec["declared_calendar_date"])
        return "calendar_label_agrees" if all(d==ref for d in dates) else "invalid_or_conflicting"
    if spec.get("display_timestamp_utc"):
        ref=dt.datetime.fromisoformat(spec["display_timestamp_utc"])
        if stamps and all(abs(t-ref)<=dt.timedelta(hours=2) for t in stamps):return "publication_declaration_matches_display"
        return "display_unconfirmed_or_conflicting"
    return "no_comparable_prior_date"

def genre_signal(types,labels):
    # Explicit genre hints only; a generic NewsArticle or desk section is not proof of reporting.
    v=" ".join(labels).casefold();t=set(types)
    if re.search(r"\b(?:opinion|commentary|editorial|ideas|contributor)\b",v) or "OpinionNewsArticle" in t:return "opinion_or_contributor_signal"
    if re.search(r"\b(?:review|reviews|roundup|round-up|listicle|best of)\b",v) or "ReviewNewsArticle" in t:return "review_or_roundup_signal"
    if re.search(r"\b(?:interview|profile|spotlight)\b",v):return "interview_or_profile_signal"
    if re.search(r"\b(?:analysis|explainer|features?)\b",v) or t&{"AnalysisNewsArticle","BackgroundNewsArticle"}:return "context_or_analysis_signal"
    return "schema_news_type_only" if t&{"NewsArticle","ReportageNewsArticle"} else "genre_unconfirmed"
def inspect(spec,raw,baseline):
    r=dict(canonical_status="not_assessed",headline_status="not_assessed",date_status="not_assessed",genre_signal="not_assessed",body_status="not_assessed",**FLAGS)
    def stop(why):return dict(r,status="held",reason=why)
    try:
        t=raw.decode("utf-8-sig");p=Page(spec["route_id"]);p.feed(t);p.close()
    except (UnicodeError,ValueError,RecursionError):return stop("html_parse_failure")
    if p.directive:return stop("meta_directive")
    target=spec["target"];ids=p.canonical+p.meta["og:url"]
    if not p.canonical or not all(same_page(v,target) for v in ids):r["canonical_status"]="missing_or_conflicting";return stop("canonical_unconfirmed")
    r["canonical_status"]="matched"
    bound=[]
    for a in prep.articles(p.ld):
        vals=[a[k] for k in ("url","mainEntityOfPage") if a.get(k)]
        if (vals and all(same_page(v,target) for v in vals)) or (not vals and same_page(a.get("@id"),target)):bound.append(a)
    # Do not process content from pages with access restriction signals.
    if p.access_marker or any(restricted(a) for a in bound):return stop("access_restricted_signal")
    heading=" ".join("".join(p.h1).split())
    declared=[v for v in p.meta["og:title"]+p.meta["headline"]+[a.get("headline") for a in bound] if isinstance(v,str) and v.strip()]
    if not heading or len(heading)>512 or not declared or not all(lexical.norm(heading)==lexical.norm(x) for x in declared):r["headline_status"]="missing_or_conflicting";return stop("headline_unconfirmed")
    r.update(headline_status="visible_and_declared_agree",headline_sha256=digest(heading),retrieval_candidates=matches(heading,baseline))
    dates=p.meta["article:published_time"]+p.meta["datepublished"]+[a.get("datePublished") for a in bound if a.get("datePublished")]
    r["date_status"]=date_decision(dates,spec)
    types=[]
    for a in bound:
        ts=a.get("@type",[]);types.extend(x for x in (ts if isinstance(ts,list) else [ts]) if isinstance(x,str) and x in prep.ARTICLE_TYPES)
    # Semantic visible labels only; schema type treated as a weaker signal.
    vis=VisibleGenre(spec["route_id"]);vis.feed(t);vis.close()
    labels=[x["text"] for x in vis.rows if x["kind"]=="visible_genre"] if vis.roots==1 else []
    r["genre_signal"]=genre_signal(types,labels)
    r["schema_article_bound"]=bool(bound)
    r["author_signal"]=any(a.get("author") for a in bound) or (vis.roots==1 and any(x["kind"]=="author_byline" for x in vis.rows))
    # Never retain body, title, genre/author strings, quotes, lyrics, or media.
    zones=[z for z,rows in p.pars.items() if rows]
    top=[z for z in zones if p.zones[z]==max(p.zones[x] for x in zones)] if zones else []
    if len(top)==1:
        rows=p.pars[top[0]];n=sum(map(len,rows))
        r.update(body_paragraphs=len(rows),body_characters=n,
            body_status="unique_scoped_prose_observed" if 2<=len(rows)<=60 and 200<=n<=12000 else "size_unconfirmed")
    else:r["body_status"]="ambiguous_or_missing"
    return dict(r,status="metadata_review_candidate" if r["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","publication_declaration_matches_display","calendar_only") else "held",reason=None if r["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","publication_declaration_matches_display","calendar_only") else "date_unconfirmed")
def observe(folder,get,now,run,head):
    p,s,cases=freeze(folder);start=now();reports=[];robots={}
    for spec in cases:
        n=spec["route_id"];url=spec["target"];robots_url=urljoin(url,"/robots.txt")
        r=dict(case_id=spec["case_id"],route_id=n,lane=spec["lane"],url_hash=spec["url_hash"],robots_requests=0,page_requests=0,robots_status="unconfirmed",**FLAGS)
        if spec.get("reuse_prior"):
            r.update(status="prior_context_review_reused",reason="known_contextual_case_KU159_KU160",prior_review_blob=PRIOR_REVIEW_BLOB)
            reports.append(r);continue
        try:
            if n not in robots:
                r["robots_requests"]=1
                # One robots response per origin; retain bytes in process only; no repeat after errors.
                try:robots[n]=(get(robots_url,base.AGENT),None)
                except (HTTPError,URLError,TimeoutError,OSError,base.Hold) as e:robots[n]=(None,e)
            raw,error=robots[n]
            if error:raise error
            allowed=base.robot_policy(raw,url,False)
            r["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:
                r["page_requests"]=1;r.update(inspect(spec,get(url,base.AGENT),p["baseline"]))
            else:r.update(status="held",reason="robots_disallowed")
        except HTTPError as e:r.update(status="held",reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):r.update(status="held",reason="network_failure")
        except (base.Hold,UnicodeError,ValueError,RecursionError):r.update(status="held",reason="scope_or_parse_unconfirmed")
        reports.append(r)
    out=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT_RUN,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),cases=reports,robots_requests=sum(x["robots_requests"] for x in reports),page_requests=sum(x["page_requests"] for x in reports),model_calls=0,media_requests=0,publication_authorized=False,registry_adopted=False,rank_authorized=False,raw_body_archived=False,source_ready=0)
    validate(out,cases);return out
def validate(out,cases):
    require(out["version"]==VERSION and out["parent_run"]==PARENT_RUN and len(out["cases"])==len(cases)==8,"cases")
    for r,c in zip(out["cases"],cases):
        require(all(r[k]==c[k] for k in ("case_id","route_id","lane","url_hash")) and all(r[k] is v for k,v in FLAGS.items()),"binding")
        require(r["page_requests"] in (0,1) and (not r["page_requests"] or r["robots_status"]=="allowed"),"page scope")
        if c.get("reuse_prior"):require(r["status"]=="prior_context_review_reused" and r["page_requests"]==r["robots_requests"]==0 and r["prior_review_blob"]==PRIOR_REVIEW_BLOB,"prior reuse")
        require(not any(k in r for k in ("title","target","body","author","lyrics","raw")),"no raw material")
    require(out["robots_requests"]==sum(x["robots_requests"] for x in out["cases"])==6 and out["page_requests"]==sum(x["page_requests"] for x in out["cases"])<=7,"request bound")
    require(all(out[k] is False for k in ("publication_authorized","registry_adopted","rank_authorized","raw_body_archived")) and all(out[k]==0 for k in ("source_ready","model_calls","media_requests")),"no promotion")

def summary(s):
    out={k:v for k,v in s.items() if k!="cases"}
    for key in ("status","canonical_status","headline_status","date_status","genre_signal","body_status","reason"):
        out[key+"_counts"]=dict(collections.Counter(x.get(key) or "not_assessed" for x in s["cases"]))
    return out
def verify_output(folder,source):
    m=json.loads((folder/"manifest.json").read_bytes())
    require(m["version"]==VERSION and set(m["files"])=={"review.json","summary.json"},"manifest")
    data={}
    for n,c in m["files"].items():
        b=(folder/n).read_bytes();require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"member hash")
        data[n]=json.loads(b)
    s=data["review.json"];require(s["run_id"]==m["run_id"] and s["head_sha"]==m["head_sha"],"manifest binding")
    _,_,cases=freeze(source);validate(s,cases)
    require(data["summary.json"]==summary(s),"summary projection");return s

def main():
    a=argparse.ArgumentParser();a.add_argument("--input",type=Path,required=True);a.add_argument("--output",type=Path,required=True);a.add_argument("--review",type=Path);a.add_argument("--reservation",type=Path);args=a.parse_args()
    if args.review:
        out=offline(args.input,args.review)
        with args.output.open("x",encoding="utf8") as f:f.write(parent.json_bytes(out).decode())
        return
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and args.reservation.read_text()==run+"\n" and not args.output.exists(),"dispatch")
    os.umask(0o077);s=observe(args.input,parent.exact_fetch,lambda:dt.datetime.now(dt.timezone.utc),run,head)
    args.output.mkdir(mode=0o700)
    files={"review.json":parent.json_bytes(s),"summary.json":parent.json_bytes(summary(s))}
    m=dict(version=VERSION,run_id=run,head_sha=head,files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()})
    files["manifest.json"]=parent.json_bytes(m)
    for n,b in files.items():
        with (args.output/n).open("xb") as f:f.write(b)
    verify_output(args.output,args.input)
    print(json.dumps(summary(s),sort_keys=True))
if __name__=="__main__":main()
