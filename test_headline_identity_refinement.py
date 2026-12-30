"""V60.17 isolated same-response headline diagnostic; no publication or Writer grants."""
import argparse,collections,datetime as dt,hashlib,json,os,re,unicodedata
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin
from urllib.error import HTTPError,URLError
import test_complementary_editorial_review as old
import test_complementary_collection as parent
import test_specialist_discovery as base

VERSION="60.17"
PARENT_RUN="52759051643"
PARENT_HEAD="2eda0c7cc51abac185fda3ed9b4381bc53669f0f"
PINS={"review.json":"808b861e2c4604eb6e836cc97822e7cd07dc1dcc","summary.json":"f82229d2a32b03704ac8783b189ef3950c0bdaa3","manifest.json":"edbd6d42327b4b4c1a4af2fb7392e314ddc4a1b5"}
IDS=("E1","E5","E7")
ALIASES={"euronews":{"euronews"},"thekmeal_hiphop":{"thekmeal","the k meal"},"hypebeast_fashion":{"hypebeast"}}
FLAGS=old.FLAGS
require=parent.require

def freeze(cohort,review):
    for n,h in PINS.items():require(parent.blob((review/n).read_bytes())==h,"prior review pin")
    previous=old.verify_output(review,cohort)
    require(previous["run_id"]==PARENT_RUN and previous["head_sha"]==PARENT_HEAD,"prior run")
    p,_,cases=old.freeze(cohort);by={c["case_id"]:c for c in cases};prior={c["case_id"]:c for c in previous["cases"]}
    chosen=[]
    for i in IDS:
        c=by[i];r=prior[i]
        require(r["reason"]=="headline_unconfirmed" and r["canonical_status"]=="matched" and r["page_requests"]==1 and not c["reuse_prior"],"prior hold")
        require(c["url_hash"]==r["url_hash"] and c["route_id"] in ALIASES,"scope binding")
        chosen.append(c)
    return p["baseline"],chosen
def norm(t):
    # NFC + whitespace only. No dropping punctuation, numbers, case or words.
    return " ".join(unicodedata.normalize("NFC",t).split())
def safe(t):
    return isinstance(t,str) and 0<len(norm(t))<=512 and not any(unicodedata.category(c) in ("Cc","Cf") and not c.isspace() for c in t)
class Headings(HTMLParser):
    """Separate H1 boundaries. Allow an article/main-local header, not site header/nav."""
    def __init__(self,route):
        super().__init__(convert_charrefs=True);self.route=route;self.stack=[];self.rows=[];self.active=[];self.total=0;self.hidden=0;self.site_names=[];self.malformed=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);outer=self.stack[-1] if self.stack else ("",False,False)
        scope=outer[2] or tag in ("main","article")
        hidden=(outer[1] or tag in ("script","style","noscript","nav","footer","aside","figure","button","form","template") or (tag=="header" and not scope) or "hidden" in a or a.get("aria-hidden")=="true" or old.masked(tag,a,self.route) or bool(old.prep.HIDDEN_MARKERS.search((a.get("class") or "")+" "+(a.get("id") or ""))))
        if tag=="meta" and (a.get("property") or a.get("name") or "").lower()=="og:site_name":self.site_names.append(a.get("content") or "")
        if tag=="h1":
            self.total+=1
            if hidden:self.hidden+=1
            else:
                if self.active:self.malformed=True
                self.active.append((len(self.stack),scope,[]))
        if tag not in old.prep.VOID:self.stack.append((tag,hidden,scope))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                finished=[x for x in self.active if x[0]>=i];self.active=[x for x in self.active if x[0]<i]
                for depth,scope,parts in finished:
                    if tag!="h1" or depth!=i:self.malformed=True
                    self.rows.append(("".join(parts),scope))
                del self.stack[i:];break
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in old.prep.VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if self.stack and not self.stack[-1][1]:
            for _,_,parts in self.active:parts.append(data)
    def close(self):
        super().close()
        if self.active:self.malformed=True
def bound_articles(p,target):
    out=[]
    for a in old.prep.articles(p.ld):
        vals=[a[k] for k in ("url","mainEntityOfPage") if a.get(k)]
        if (vals and all(old.same_page(v,target) for v in vals)) or (not vals and old.same_page(a.get("@id"),target)):out.append(a)
    return out
def branding(route,site_names,bound):
    values=[x for x in site_names if safe(x)]
    invalid=any(not safe(x) for x in site_names if x)
    for a in bound:
        if "publisher" not in a:continue
        publishers=a["publisher"] if isinstance(a["publisher"],list) else [a["publisher"]]
        for v in publishers:
            n=v.get("name") if isinstance(v,dict) else v
            if safe(n):values.append(n)
            elif n is not None:invalid=True
    aliases=ALIASES.get(route,set());names={norm(x).casefold() for x in values}
    # Branding must be an explicitly declared publisher name from the fixed source's scope.
    if invalid or not names or not names<=aliases:return set(),"absent_or_conflicting" if not names else "unconfirmed"
    return names,"confirmed_route_alias"
def suffix_matches(value,heading,brands):
    if not brands:return False
    # A single delimited *trailing* exact alias; no arbitrary suffix, prefix, fuzzy or substring removal.
    matches=list(re.finditer(r" (?:\||-|–|—) ",value))
    if not matches:return False
    m=matches[-1]
    return value[:m.start()]==heading and value[m.end():].casefold() in brands
def decide(h,declared,brands):
    # Record non-text field states and counts; expose no raw titles.
    counts={k:dict(present=len(v),nonempty=sum(safe(x) for x in v),empty=sum(x is None or isinstance(x,str) and not x.strip() for x in v)) for k,v in declared.items()}
    report=dict(h1_total=h.total,h1_hidden=h.hidden,h1_visible=len(h.rows),h1_scoped=sum(x[1] for x in h.rows),field_counts=counts,field_relations={},candidate_status="held")
    def stop(why):return dict(report,headline_reason=why)
    if h.malformed:return stop("malformed_h1")
    if not h.rows:return stop("visible_h1_missing")
    if any(not safe(x[0]) for x in h.rows):return stop("visible_h1_empty_or_invalid")
    headings={norm(x[0]) for x in h.rows}
    if len(headings)!=1:return stop("multiple_distinct_h1")
    heading=next(iter(headings));seen=0;invalid=False;conflicts=False;suffix=False
    for key,items in declared.items():
        states=[]
        for item in items:
            if item is None or isinstance(item,str) and not item.strip():states.append("empty");continue
            if not safe(item):states.append("invalid");invalid=True;continue
            seen+=1;value=norm(item)
            if value==heading:states.append("exact")
            elif suffix_matches(value,heading,brands):states.append("brand_suffix");suffix=True
            else:states.append("conflict");conflicts=True
        report["field_relations"][key]=dict(collections.Counter(states)) if states else {"missing":1}
    if invalid:return stop("invalid_declared_title")
    if conflicts:return stop("unresolved_declared_conflict")
    if not seen:return stop("declared_title_missing")
    report.update(candidate_status="headline_candidate",headline_reason="explicit_brand_suffix" if suffix else "duplicate_identical_h1" if len(h.rows)>1 else "exact_title_agreement")
    return report

def inspect(spec,raw,baseline):
    prev=old.inspect(spec,raw,baseline)
    out=dict(old_status=prev["status"],old_reason=prev.get("reason"),old_headline_status=prev["headline_status"],canonical_status=prev["canonical_status"],**FLAGS)
    # The prior canonical/directive/access gates must remain unchanged.
    if prev["canonical_status"]!="matched" or prev.get("reason") in ("access_restricted_signal","meta_directive","html_parse_failure","canonical_unconfirmed"):
        return dict(out,candidate_status="held",headline_reason="prior_guard_not_passed")
    t=raw.decode("utf-8-sig");p=old.Page(spec["route_id"]);p.feed(t);p.close();h=Headings(spec["route_id"]);h.feed(t);h.close()
    bound=bound_articles(p,spec["target"])
    if p.directive or p.access_marker or any(old.restricted(a) for a in bound):
        return dict(out,candidate_status="held",headline_reason="prior_guard_not_passed")
    declared={"og_title":p.meta["og:title"],"meta_headline":p.meta["headline"],"bound_schema_headline":[a.get("headline") for a in bound if "headline" in a]}
    brands,brand_status=branding(spec["route_id"],h.site_names,bound)
    out.update(branding_status=brand_status,bound_schema_count=len(bound),old_visible_h1_characters=len(" ".join("".join(p.h1).split())),**decide(h,declared,brands))
    if out["candidate_status"]=="headline_candidate":
        # Downstream observations on the same response only; preserve original lane.
        vals=p.meta["article:published_time"]+p.meta["datepublished"]+[a.get("datePublished") for a in bound if a.get("datePublished")]
        out["date_status"]=old.date_decision(vals,spec)
        types=[]
        for a in bound:
            ts=a.get("@type",[]);types.extend(x for x in (ts if isinstance(ts,list) else [ts]) if isinstance(x,str) and x in old.prep.ARTICLE_TYPES)
        v=old.VisibleGenre(spec["route_id"]);v.feed(t);v.close()
        labels=[x["text"] for x in v.rows if x["kind"]=="visible_genre"] if v.roots==1 else []
        out["genre_signal"]=old.genre_signal(types,labels)
        # Same frozen incumbent baseline; hashed candidates only, no new title archive.
        out["retrieval_candidates"]=old.matches(norm(h.rows[0][0]),baseline)
        zones=[z for z,rows in p.pars.items() if rows]
        top=[z for z in zones if p.zones[z]==max(p.zones[x] for x in zones)] if zones else []
        if len(top)==1:
            rows=p.pars[top[0]];n=sum(map(len,rows))
            out.update(body_paragraphs=len(rows),body_characters=n,body_status="unique_scoped_prose_observed" if 2<=len(rows)<=60 and 200<=n<=12000 else "size_unconfirmed")
        else:out["body_status"]="ambiguous_or_missing"
    return out

def observe(cohort,review,get,now,run,head):
    baseline,cases=freeze(cohort,review);start=now();rows=[]
    for c in cases:
        url=c["target"];r=dict(case_id=c["case_id"],route_id=c["route_id"],lane=c["lane"],url_hash=c["url_hash"],robots_requests=1,page_requests=0,robots_status="unconfirmed",**FLAGS)
        try:
            allowed=base.robot_policy(get(urljoin(url,"/robots.txt"),base.AGENT),url,False)
            r["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:r["page_requests"]=1;r.update(inspect(c,get(url,base.AGENT),baseline))
            else:r.update(candidate_status="held",headline_reason="robots_disallowed")
        except HTTPError as e:r.update(candidate_status="held",headline_reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):r.update(candidate_status="held",headline_reason="network_failure")
        except (base.Hold,UnicodeError,ValueError,RecursionError):r.update(candidate_status="held",headline_reason="scope_or_parse_unconfirmed")
        rows.append(r)
    result=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT_RUN,started_at_utc=start.isoformat(),finished_at_utc=now().isoformat(),cases=rows,robots_requests=3,page_requests=sum(r["page_requests"] for r in rows),model_calls=0,media_requests=0,source_ready=0,registry_adopted=False,rank_authorized=False,publication_authorized=False,raw_body_archived=False)
    validate(result,cases);return result
def validate(s,cases):
    require(s["version"]==VERSION and s["parent_run"]==PARENT_RUN and tuple(r["case_id"] for r in s["cases"])==IDS and len(cases)==3,"run binding")
    for r,c in zip(s["cases"],cases):
        require(all(r[k]==c[k] for k in ("case_id","route_id","lane","url_hash")) and all(r[k] is v for k,v in FLAGS.items()),"case binding")
        require(r["robots_requests"]==1 and r["page_requests"] in (0,1) and (not r["page_requests"] or r["robots_status"]=="allowed"),"request scope")
        require(r["candidate_status"] in ("held","headline_candidate") and (r["candidate_status"]!="headline_candidate" or r["canonical_status"]=="matched"),"candidate scope")
        require(not any(k in r for k in ("title","target","body","author","lyrics","raw")),"no raw material")
    require(s["robots_requests"]==3 and s["page_requests"]==sum(r["page_requests"] for r in s["cases"])<=3,"request bound")
    require(all(s[k] is False for k in ("registry_adopted","rank_authorized","publication_authorized","raw_body_archived")) and all(s[k]==0 for k in ("model_calls","media_requests","source_ready")),"no promotion")
def summary(s):
    out={k:v for k,v in s.items() if k!="cases"}
    for k in ("old_status","old_reason","old_headline_status","candidate_status","headline_reason","date_status","genre_signal","body_status"):
        out[k+"_counts"]=dict(collections.Counter(x.get(k) or "not_assessed" for x in s["cases"]))
    out["same_response_old_held_candidate_headline"]=sum(x.get("old_reason")=="headline_unconfirmed" and x["candidate_status"]=="headline_candidate" for x in s["cases"])
    return out
def verify(folder,cohort,review):
    m=json.loads((folder/"manifest.json").read_bytes());require(m["version"]==VERSION and set(m["files"])=={"review.json","summary.json"},"manifest")
    z={}
    for n,c in m["files"].items():
        b=(folder/n).read_bytes();require(c==dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()),"member hash");z[n]=json.loads(b)
    s=z["review.json"];require(s["run_id"]==m["run_id"] and s["head_sha"]==m["head_sha"],"run binding")
    _,cases=freeze(cohort,review);validate(s,cases);require(z["summary.json"]==summary(s),"projection");return s
def main():
    a=argparse.ArgumentParser();a.add_argument("--cohort",type=Path,required=True);a.add_argument("--prior",type=Path,required=True);a.add_argument("--output",type=Path,required=True);a.add_argument("--reservation",type=Path,required=True);args=a.parse_args()
    run=os.environ["GITHUB_RUN_ID"];head=os.environ["GITHUB_SHA"]
    require(os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and args.reservation.read_text()==run+"\n" and not args.output.exists(),"dispatch")
    os.umask(0o077);s=observe(args.cohort,args.prior,parent.exact_fetch,lambda:dt.datetime.now(dt.timezone.utc),run,head)
    args.output.mkdir(mode=0o700);files={"review.json":parent.json_bytes(s),"summary.json":parent.json_bytes(summary(s))}
    files["manifest.json"]=parent.json_bytes(dict(version=VERSION,run_id=run,head_sha=head,files={n:dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()}))
    for n,b in files.items():
        with (args.output/n).open("xb") as f:f.write(b)
    verify(args.output,args.cohort,args.prior);print(json.dumps(summary(s),sort_keys=True))
if __name__=="__main__":main()
