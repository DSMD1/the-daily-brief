"""V60.24: four fixed original pages; observe body/evidence anchors, never authorize writing."""
import argparse, collections, hashlib, json, os
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from urllib.error import HTTPError, URLError
import test_specialist_discovery as net
import test_complementary_editorial_review as old
import test_headline_identity_refinement as identity

VERSION="60.24"
PLAN_PIN="701b5056e502e0c9184c66d077e6edf9eb4279fd"
ROUTING_PIN="dbbec8707954f9a6c4300c0557e160f68d1710b6"
IDS=("B02","B01","E5","E7")
HOSTS=("defector.com","techcrunch.com","thekmeal.com","hypebeast.com")
ALIASES={"defector":{"defector"},"techcrunch":{"techcrunch"},"thekmeal_hiphop":{"thekmeal","the k meal"},"hypebeast_fashion":{"hypebeast"}}
FLAGS=dict(source_ready=False,source_evidence_authorized=False,editorial_value_verified=False,
           event_identity_verified=False,scope_verified=False,complete_body_verified=False,
           independent_origin_verified=False,writer_authorized=False,rank_authorized=False,
           publication_authorized=False,registry_adopted=False)
require=net.require
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def encoded(x):return (json.dumps(x,sort_keys=True,indent=2)+"\n").encode()

def load_plan(path,routing):
    raw=path.read_bytes(); rr=routing.read_bytes()
    require(blob(raw)==PLAN_PIN and blob(rr)==ROUTING_PIN,"private pin")
    plan=json.loads(raw); parent=json.loads(rr)
    require(plan["version"]==VERSION and plan["parent_routing_blob"]==ROUTING_PIN and parent["version"]=="60.23","parent")
    cases=plan["cases"];by={x["input"]["id"]:x for x in parent["cases"]}
    require(tuple(c["id"] for c in cases)==IDS and len(by)==10,"census")
    for c,host in zip(cases,HOSTS):
        u=urlsplit(c["url"]); r=by[c["id"]]
        require(u.scheme=="https" and u.netloc==host and u.path not in ("","/") and not u.query and not u.fragment,"target")
        require(r["disposition"]=="advisory_hold" and all(r[k] is False for k in ("source_ready","writer_authorized","rank_authorized","publication_authorized")),"parent grant")
        if c["id"] in ("E5","E7"):require(digest(c["url"].encode())==r["input"]["source_ref"],"target lineage")
    return cases

def inspect(c,raw):
    # Existing gates retained; body fingerprints/lexical presence only, no raw text.
    r=dict(canonical_status="not_assessed",headline_status="not_assessed",date_status="not_assessed",
           body_status="not_assessed",scope_signals={},**FLAGS)
    def hold(reason): return dict(r,status="held",reason=reason)
    text=net.decode(raw);p=old.Page(c["route"]);p.feed(text);p.close()
    if p.directive:return hold("meta_directive")
    ids=p.canonical+p.meta["og:url"]
    if not p.canonical or not all(old.same_page(v,c["url"]) for v in ids):return hold("canonical_unconfirmed")
    r["canonical_status"]="matched"
    bound=identity.bound_articles(p,c["url"])
    if p.access_marker or any(old.restricted(a) for a in bound):return hold("access_restricted_signal")
    h=identity.Headings(c["route"]);h.feed(text);h.close()
    # Compare same response with sealed desk title, not fuzzy title matching.
    declared={"og_title":p.meta["og:title"],"meta_headline":p.meta["headline"],"schema_headline":[a.get("headline") for a in bound if "headline" in a]}
    names={identity.norm(x).casefold() for x in h.site_names if identity.safe(x)}
    brands=names if names and names<=ALIASES[c["route"]] else set()
    diag=identity.decide(h,declared,brands)
    r["headline_status"]=diag["headline_reason"]
    r["desk_title_match"]=bool(c["title"] and h.rows and len({identity.norm(x[0]) for x in h.rows})==1 and identity.norm(h.rows[0][0])==identity.norm(c["title"]))
    if not r["desk_title_match"]:return hold("desk_title_unconfirmed")
    if diag["candidate_status"]!="headline_candidate":return hold("declared_title_unconfirmed")
    dates=p.meta["article:published_time"]+p.meta["datepublished"]+[a.get("datePublished") for a in bound if "datePublished" in a]
    r["date_status"]=old.date_decision(dates,c)
    if r["date_status"] not in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"):return hold("date_unconfirmed")
    zones=[z for z,rows in p.pars.items() if rows]
    top=[z for z in zones if p.zones[z]==max(p.zones[x] for x in zones)] if zones else []
    if len(top)!=1:r["body_status"]="ambiguous_or_missing";return hold("body_unconfirmed")
    pars=p.pars[top[0]];joined="\n".join(pars);n=len(joined)
    r.update(body_paragraphs=len(pars),body_characters=n)
    if not 2<=len(pars)<=100 or not 200<=n<=25000:
        r["body_status"]="size_unconfirmed";return hold("body_size_unconfirmed")
    r.update(body_status="unique_scoped_prose_observed",body_sha256=digest(joined.encode()))
    r["scope_signals"]={k:all(term.casefold() in joined.casefold() for term in terms) for k,terms in c["scope_groups"].items()}
    # Even co-occurring terms do not prove that predicates apply to the same feature/item.
    return dict(r,status="evidence_review_candidate",reason=None)

def observe(cases,get,run,head):
    out=[]
    for c in cases:
        r=dict(id=c["id"],target_sha256=digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",**FLAGS)
        try:
            allowed=net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
            r["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:
                r["page_requests"]=1;r.update(inspect(c,get(c["url"])))
            else:r.update(status="held",reason="robots_disallowed")
        except HTTPError as e:r.update(status="held",reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):r.update(status="held",reason="network_failure")
        except (net.Hold,ValueError,UnicodeError,RecursionError):r.update(status="held",reason="scope_or_parse_unconfirmed")
        out.append(r)
    result=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=PLAN_PIN,cases=out,robots_requests=len(out),
                page_requests=sum(r["page_requests"] for r in out),model_calls=0,media_requests=0,raw_body_archived=False)
    validate(result,cases);return result

def validate(result,cases):
    require(result["version"]==VERSION and result["plan_blob"]==PLAN_PIN and tuple(r["id"] for r in result["cases"])==IDS,"scope")
    allowed={"id","target_sha256","robots_requests","page_requests","robots_status","canonical_status","headline_status","date_status","body_status","scope_signals","desk_title_match","body_paragraphs","body_characters","body_sha256","status","reason","http_status"}|set(FLAGS)
    for r,c in zip(result["cases"],cases):
        require(set(r)<=allowed and r["target_sha256"]==digest(c["url"].encode()) and all(r[k] is False for k in FLAGS),"row")
        require(r["robots_requests"]==1 and r["page_requests"] in (0,1) and (not r["page_requests"] or r["robots_status"]=="allowed"),"request bound")
        require(r["status"] in ("held","evidence_review_candidate"),"status")
        if r["status"]=="evidence_review_candidate":
            require(r["page_requests"]==1 and r["canonical_status"]=="matched" and r["desk_title_match"] is True and r["body_status"]=="unique_scoped_prose_observed" and set(r["scope_signals"])==set(c["scope_groups"]) and r["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"),"candidate boundary")
    require(result["robots_requests"]==4 and result["page_requests"]==sum(r["page_requests"] for r in result["cases"])<=4 and result["model_calls"]==result["media_requests"]==0 and result["raw_body_archived"] is False,"result limits")

def summary(r):
    return dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],plan_blob=PLAN_PIN,case_count=4,
        robots_requests=r["robots_requests"],page_requests=r["page_requests"],model_calls=0,media_requests=0,
        statuses=dict(collections.Counter(x["status"] for x in r["cases"])),
        reasons=dict(collections.Counter(x["reason"] or "none" for x in r["cases"])),
        source_ready_packets=0,writer_grants=0,publication_grants=0,raw_body_archived=False)

def verify(folder,cases):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"review.json").read_bytes())
    for name in ("review.json","summary.json"):
        b=(folder/name).read_bytes();require(m["files"][name]=={"bytes":len(b),"sha256":digest(b)},"manifest")
    validate(r,cases)
    require(m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"run binding")
    return r

def main():
    p=argparse.ArgumentParser()
    for k in ("plan","routing","reservation","output"):p.add_argument("--"+k,type=Path)
    p.add_argument("--preflight",action="store_true")
    a=p.parse_args();cases=load_plan(a.plan,a.routing)
    if a.preflight:print("4 pinned targets, at most 4 robots and 4 page requests");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and a.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not a.output.exists(),"dispatch")
    os.umask(0o077);r=observe(cases,net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"review.json":encoded(r),"summary.json":encoded(summary(r))}
    docs["manifest.json"]=encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":digest(v)} for k,v in docs.items()}))
    a.output.mkdir(mode=0o700)
    for k,b in docs.items():(a.output/k).write_bytes(b)
    verify(a.output,cases);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
