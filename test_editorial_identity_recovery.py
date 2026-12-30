"""V60.25 fixed two-page same-response identity recovery; no production grants."""
import argparse,collections,json,os,re
from pathlib import Path
from urllib.parse import urljoin
from urllib.error import HTTPError,URLError
import test_editorial_evidence_action as p
import test_headline_identity_refinement as h

VERSION="60.25"
IDS=("B02","E7")
RUN="52779502142"
HEAD="ca27486b47faf74c8794a93aff5ac874f761aa1f"
PINS={"review.json":"7d656ef52da1832bdecafcd99ef9d806f92de616","summary.json":"b963aebc7c234ab2dcae8a0cd5ec15e02785d330",
      "manifest.json":"47e4997e4ef8725defbdd053347a537b16583fcd","run-id.txt":"ec934ef1f0a46ecef83b72aa4b7542791af2cc12"}
FLAGS=p.FLAGS
require=p.require


def freeze(plan,routing,actual):
    cases=p.load_plan(plan,routing)
    require(all(p.blob((actual/n).read_bytes())==v for n,v in PINS.items()),"previous archive pin")
    r=p.verify(actual,cases)
    require(r["run_id"]==RUN and r["head_sha"]==HEAD and (actual/"run-id.txt").read_text()==RUN+"\n","run")
    by={x["id"]:x for x in r["cases"]}
    require((by["B02"]["reason"],by["E7"]["reason"],by["E7"]["headline_status"])==("declared_title_unconfirmed","desk_title_unconfirmed","visible_h1_missing"),"prior holds")
    return [c for c in cases if c["id"] in IDS]


def brands(c,names,bound):
    # Reuse the earlier KU headline-brand principle with route-specific aliases.
    # Only same-page bound schema publisher and og:site_name can establish the alias.
    values=list(names)
    for node in bound:
        if "publisher" not in node:continue
        pubs=node["publisher"] if isinstance(node["publisher"],list) else [node["publisher"]]
        for pub in pubs:
            values.append(pub.get("name") if isinstance(pub,dict) else pub)
    if not values:return set(),"absent"
    if any(not h.safe(v) for v in values):return set(),"invalid"
    out={h.norm(v).casefold() for v in values}
    if not out<=p.ALIASES[c["route"]]:return set(),"conflicting"
    return out,"confirmed_same_page_alias"


class ScopedHeading(h.Headings):
    """For Hypebeast only, recognize the observed fixed post-header ancestry.
    The base parser's masks remain active; no general header or hidden-tag bypass.
    """
    def __init__(self,route):
        super().__init__(route);self.attrs=[];self.matched_headers=0;self.matched_h1=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        def has(x,tag,classes,id=None):
            return x[0]==tag and set(classes)<=set((x[1].get("class") or "").split()) and (id is None or x[1].get("id")==id)
        chain=self.attrs[-4:]
        special=(self.route=="hypebeast_fashion" and tag=="header" and "post-header" in (a.get("class") or "").split()
            and len(chain)==4 and has(chain[0],"div",("post-container","post-status-publish"))
            and bool(re.fullmatch(r"post-\d+",chain[0][1].get("id") or ""))
            and has(chain[1],"section",("post",)) and has(chain[2],"div",("post-upper",),"post-upper")
            and has(chain[3],"div",("container-fluid",)) and self.stack and not self.stack[-1][1])
        if special:
            self.matched_headers+=1
            idx=len(self.stack)-1;original=self.stack[idx]
            self.stack[idx]=(original[0],original[1],True)
            super().handle_starttag(tag,attrs)
            self.stack[idx]=original
        else:
            super().handle_starttag(tag,attrs)
        if tag=="h1" and self.attrs and self.attrs[-1][2] and "post-body-title" in (a.get("class") or "").split():
            self.matched_h1+=1
        if tag not in p.old.prep.VOID:self.attrs.append((tag,a,special))
    def handle_endtag(self,tag):
        super().handle_endtag(tag)
        del self.attrs[len(self.stack):]


def inspect(c,raw):
    prior=p.inspect(c,raw)
    out=dict(prior_status=prior["status"],prior_reason=prior["reason"],prior_headline_status=prior["headline_status"],
             canonical_status=prior["canonical_status"],candidate_status="held",candidate_reason="prior_guard_not_passed",**FLAGS)
    if prior["canonical_status"]!="matched" or prior["reason"] in ("meta_directive","access_restricted_signal","canonical_unconfirmed"):
        return out
    text=p.net.decode(raw);page=p.old.Page(c["route"]);page.feed(text);page.close()
    bound=h.bound_articles(page,c["url"])
    if page.directive or page.access_marker or any(p.old.restricted(a) for a in bound):return out
    base=h.Headings(c["route"]);base.feed(text);base.close()
    new=ScopedHeading(c["route"]);new.feed(text);new.close()
    use_new=(c["id"]=="E7" and not base.rows and base.total==1 and base.hidden==1 and new.total==1
        and new.matched_headers==new.matched_h1==1 and len(new.rows)==1 and not new.malformed)
    chosen=new if use_new else base
    declared={"og_title":page.meta["og:title"],"meta_headline":page.meta["headline"],"schema_headline":[a.get("headline") for a in bound if "headline" in a]}
    alias,brand_status=brands(c,chosen.site_names,bound)
    diag=h.decide(chosen,declared,alias)
    desk_match=bool(c["title"] and chosen.rows and len({h.norm(x[0]) for x in chosen.rows})==1 and h.norm(chosen.rows[0][0])==h.norm(c["title"]))
    out.update(base_h1_total=base.total,base_h1_hidden=base.hidden,base_h1_visible=len(base.rows),
        candidate_h1_visible=len(chosen.rows),candidate_header_scope_used=use_new,
        candidate_header_matches=new.matched_headers,candidate_scoped_h1_matches=new.matched_h1,
        publisher_alias_status=brand_status,headline_field_relations=diag["field_relations"],
        candidate_headline_reason=diag["headline_reason"],desk_title_match=desk_match,bound_schema_count=len(bound))
    if brand_status in ("conflicting","invalid"):
        out["candidate_reason"]="publisher_alias_unconfirmed";return out
    if not desk_match or diag["candidate_status"]!="headline_candidate":
        out["candidate_reason"]="title_unconfirmed";return out
    # No broad conflict override. A candidate only advances after exact same-page identity.
    out.update(candidate_status="identity_candidate",candidate_reason=None)
    dates=page.meta["article:published_time"]+page.meta["datepublished"]+[a.get("datePublished") for a in bound if "datePublished" in a]
    out["date_status"]=p.old.date_decision(dates,c)
    if out["date_status"] not in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"):
        out["candidate_reason"]="date_unconfirmed";return out
    zones=[z for z,rows in page.pars.items() if rows]
    top=[z for z in zones if page.zones[z]==max(page.zones[x] for x in zones)] if zones else []
    if len(top)!=1:out.update(body_status="ambiguous_or_missing",candidate_reason="body_unconfirmed");return out
    pars=page.pars[top[0]];body="\n".join(pars)
    out.update(body_characters=len(body),body_paragraphs=len(pars))
    if not 2<=len(pars)<=100 or not 200<=len(body)<=25000:
        out.update(body_status="size_unconfirmed",candidate_reason="body_size_unconfirmed");return out
    out.update(body_status="unique_scoped_prose_observed",body_sha256=p.digest(body.encode()),
               scope_signals={k:all(term.casefold() in body.casefold() for term in terms) for k,terms in c["scope_groups"].items()},
               candidate_status="evidence_review_candidate",candidate_reason=None)
    return out


def observe(cases,get,run,head):
    rows=[]
    for c in cases:
        r=dict(id=c["id"],target_sha256=p.digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",candidate_status="held",candidate_reason="unknown",**FLAGS)
        try:
            allowed=p.net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
            r["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:r["page_requests"]=1;r.update(inspect(c,get(c["url"])))
            else:r["candidate_reason"]="robots_disallowed"
        except HTTPError as e:r.update(candidate_reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):r["candidate_reason"]="network_failure"
        except (p.net.Hold,ValueError,UnicodeError,RecursionError):r["candidate_reason"]="scope_or_parse_unconfirmed"
        rows.append(r)
    result=dict(version=VERSION,run_id=run,head_sha=head,parent_run=RUN,plan_blob=p.PLAN_PIN,cases=rows,robots_requests=2,
        page_requests=sum(r["page_requests"] for r in rows),model_calls=0,media_requests=0,raw_body_archived=False)
    validate(result,cases);return result


def validate(result,cases):
    require(result["version"]==VERSION and result["parent_run"]==RUN and result["plan_blob"]==p.PLAN_PIN and tuple(r["id"] for r in result["cases"])==IDS,"scope")
    fields={"id","target_sha256","robots_requests","page_requests","robots_status","candidate_status","candidate_reason","http_status",
        "prior_status","prior_reason","prior_headline_status","canonical_status","base_h1_total","base_h1_hidden","base_h1_visible",
        "candidate_h1_visible","candidate_header_scope_used","candidate_header_matches","candidate_scoped_h1_matches","publisher_alias_status",
        "headline_field_relations","candidate_headline_reason","desk_title_match","bound_schema_count","date_status","body_status","body_sha256",
        "body_characters","body_paragraphs","scope_signals"}|set(FLAGS)
    for r,c in zip(result["cases"],cases):
        require(set(r)<=fields and all(r[k] is False for k in FLAGS) and r["target_sha256"]==p.digest(c["url"].encode()),"row")
        require(r["robots_requests"]==1 and r["page_requests"] in (0,1) and (not r["page_requests"] or r["robots_status"]=="allowed"),"request")
        require(r["candidate_status"] in ("held","identity_candidate","evidence_review_candidate"),"status")
        if r.get("headline_field_relations"):
            require(set(r["headline_field_relations"])=={"og_title","meta_headline","schema_headline"} and all(set(v)<={"exact","brand_suffix","conflict","invalid","empty","missing"} and all(type(n) is int and n>=0 for n in v.values()) for v in r["headline_field_relations"].values()),"metadata-only diagnostic")
        if r.get("candidate_header_scope_used"):
            require(c["id"]=="E7" and r["base_h1_total"]==r["base_h1_hidden"]==r["candidate_h1_visible"]==r["candidate_header_matches"]==r["candidate_scoped_h1_matches"]==1 and r["base_h1_visible"]==0,"header boundary")
        if r["candidate_status"]!="held":
            require(r["page_requests"]==1 and r["canonical_status"]=="matched" and r["desk_title_match"] is True and r["candidate_headline_reason"] in ("explicit_brand_suffix","exact_title_agreement","duplicate_identical_h1"),"identity boundary")
        if r["candidate_status"]=="evidence_review_candidate":
            require(r["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only") and r["body_status"]=="unique_scoped_prose_observed" and set(r["scope_signals"])==set(c["scope_groups"]),"body boundary")
    require(result["robots_requests"]==2 and result["page_requests"]==sum(r["page_requests"] for r in result["cases"])<=2 and result["model_calls"]==result["media_requests"]==0 and result["raw_body_archived"] is False,"limits")


def summary(r):
    return dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],parent_run=RUN,plan_blob=p.PLAN_PIN,
        robots_requests=2,page_requests=r["page_requests"],model_calls=0,media_requests=0,
        prior_statuses=dict(collections.Counter(x.get("prior_status","not_assessed") for x in r["cases"])),
        candidate_statuses=dict(collections.Counter(x["candidate_status"] for x in r["cases"])),
        source_ready_packets=0,writer_grants=0,publication_grants=0,raw_body_archived=False)


def verify(folder,cases):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"review.json").read_bytes())
    for name in ("review.json","summary.json"):
        b=(folder/name).read_bytes();require(m["files"][name]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases)
    require(m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"run")
    return r


def main():
    q=argparse.ArgumentParser()
    for k in ("plan","routing","actual","reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");a=q.parse_args()
    cases=freeze(a.plan,a.routing,a.actual)
    if a.preflight:print("2 fixed identity cases, max 2 robots and 2 pages");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and a.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not a.output.exists(),"dispatch")
    os.umask(0o077);r=observe(cases,p.net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    a.output.mkdir(mode=0o700)
    for k,b in docs.items():(a.output/k).write_bytes(b)
    verify(a.output,cases);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
