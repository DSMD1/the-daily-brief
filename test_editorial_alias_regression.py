"""V60.27: one sealed regression target, old/current/candidate same-response contrast."""
import argparse,collections,json,os
from pathlib import Path
from urllib.parse import urlsplit,urljoin
from urllib.error import HTTPError,URLError
import test_editorial_generalisation as g
import test_editorial_identity_recovery as prev
p=g.p
h=prev.h
FLAGS=p.FLAGS
require=p.require
VERSION="60.27"
PARENT="52887473547"
PINS={"summary.json":"5766b71a22b7312e1f3920bf2ffd4a25e9b27dd7","review.json":"b3713d21664b93e2f46bc5485b2530abba2478b6","manifest.json":"78d6d8a58d8cd50e0f31f17f59868c39e35e6657","run-id.txt":"3ff61d8715a080e3ccbac749a21a073c4c9d6fe1"}
LABELS={"matching_name","conflicting_name","empty_name","absent_name","same_origin_reference","foreign_or_invalid_reference","malformed_name","malformed_publisher","empty_publisher","absent_publisher"}

def freeze(plan,parent,old_plan,routing,old_actual,actual26):
    cases=g.freeze(plan,parent,old_plan,routing,old_actual)
    require(all(p.blob((actual26/k).read_bytes())==v for k,v in PINS.items()),"parent pins")
    r=g.verify(actual26,cases)
    require(r["run_id"]==PARENT and r["head_sha"]=="682b47584a01a072b334e55129312bdbccfbb991" and (actual26/"run-id.txt").read_text()==PARENT+"\n","parent")
    case=cases[2];row=r["cases"][2]
    require(case["id"]==row["id"]=="H03" and case["route"]=="techcrunch" and row["prior_status"]=="evidence_review_candidate" and row["candidate_status"]=="held" and row["publisher_alias_status"]=="invalid","regression lineage")
    return case

def name_kind(c,v):
    if v is None or isinstance(v,str) and not v.strip():return "empty_name"
    if not h.safe(v):return "malformed_name"
    return "matching_name" if h.norm(v).casefold() in p.ALIASES[c["route"]] else "conflicting_name"

def reference_kind(c,v):
    if not h.safe(v) or any(ch.isspace() for ch in v) or not (v.startswith("https://") or v.startswith("#") or v.startswith("/") and not v.startswith("//")):return "foreign_or_invalid_reference"
    try:
        target=urlsplit(urljoin(c["url"],v));base=urlsplit(c["url"])
        return "same_origin_reference" if target.scheme==base.scheme and target.netloc==base.netloc else "foreign_or_invalid_reference"
    except ValueError:return "foreign_or_invalid_reference"

def resolve(c,names,bound):
    og=collections.Counter();schema=collections.Counter();aliases=set()
    def add(counter,v):
        k=name_kind(c,v);counter[k]+=1
        if k=="matching_name":aliases.add(h.norm(v).casefold())
    for n in names:add(og,n)
    for node in bound:
        if "publisher" not in node:schema["absent_publisher"]+=1;continue
        pubs=node["publisher"] if isinstance(node["publisher"],list) else [node["publisher"]]
        if not pubs:schema["empty_publisher"]+=1
        for pub in pubs:
            if pub is None:schema["empty_publisher"]+=1;continue
            if isinstance(pub,dict):
                if "name" in pub:add(schema,pub["name"])
                else:schema["absent_name"]+=1
                # References never supply an alias. Do not resolve or follow them.
                if "name" not in pub or name_kind(c,pub["name"])=="empty_name":
                    for key in ("@id","url"):
                        if key in pub:schema[reference_kind(c,pub[key])]+=1
                    # An unnamed object with additional fields is not a simple reference.
                    if set(pub)-{"name","@id","url","@type"}:schema["malformed_publisher"]+=1
            elif isinstance(pub,str):add(schema,pub)
            else:schema["malformed_publisher"]+=1
    bad={"malformed_name","malformed_publisher","foreign_or_invalid_reference"}
    combined=og+schema
    if combined["conflicting_name"]:status="conflicting"
    elif any(combined[k] for k in bad):status="invalid"
    elif aliases:status="confirmed_same_page_alias"
    else:status="absent"
    return (aliases if status=="confirmed_same_page_alias" else set()),status,{"og":dict(og),"schema":dict(schema)}

def candidate(c,raw):
    prior=p.inspect(c,raw)
    out=dict(prior_status=prior["status"],prior_reason=prior["reason"],prior_headline_status=prior["headline_status"],
             canonical_status=prior["canonical_status"],candidate_status="held",candidate_reason="prior_guard_not_passed",**FLAGS)
    if prior["canonical_status"]!="matched" or prior["reason"] in ("meta_directive","access_restricted_signal","canonical_unconfirmed"):
        return out
    text=p.net.decode(raw);page=p.old.Page(c["route"]);page.feed(text);page.close()
    bound=h.bound_articles(page,c["url"])
    if page.directive or page.access_marker or any(p.old.restricted(a) for a in bound):return out
    base=h.Headings(c["route"]);base.feed(text);base.close()
    new=prev.ScopedHeading(c["route"]);new.feed(text);new.close()
    use_new=(c["route"]=="hypebeast_fashion" and not base.rows and base.total==1 and base.hidden==1 and new.total==1
        and new.matched_headers==new.matched_h1==1 and len(new.rows)==1 and not new.malformed)
    chosen=new if use_new else base
    declared={"og_title":page.meta["og:title"],"meta_headline":page.meta["headline"],"schema_headline":[a.get("headline") for a in bound if "headline" in a]}
    alias,brand_status,provenance=resolve(c,chosen.site_names,bound)
    out["alias_provenance"]=provenance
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


def inspect(c,raw):
    current=g.inspect(c,raw)
    new=candidate(c,raw)
    if new["candidate_status"]=="evidence_review_candidate":
        page=p.old.Page(c["route"]);page.feed(p.net.decode(raw));page.close()
        zones=[z for z,rows in page.pars.items() if rows]
        top=[z for z in zones if page.zones[z]==max(page.zones[x] for x in zones)]
        require(len(top)==1,"body zone")
        pars=page.pars[top[0]]
        require(p.digest("\n".join(pars).encode())==new["body_sha256"],"anchor body")
        new["anchor_positions"]=g.anchor_positions(pars,c["anchors"])
        new["anchor_status"]="both_observed" if all(new["anchor_positions"].values()) else "partial_or_missing"
    return {"current":current,"candidate":new}

def observe(c,get,run,head):
    r=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT,plan_blob=g.PIN,id=c["id"],target_sha256=p.digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",model_calls=0,media_requests=0,raw_body_archived=False,**FLAGS)
    try:
        allowed=p.net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
        r["robots_status"]="allowed" if allowed else "disallowed"
        if allowed:r["page_requests"]=1;r.update(inspect(c,get(c["url"])))
        else:r["hold_reason"]="robots_disallowed"
    except HTTPError as e:r.update(hold_reason="http_error",http_status=e.code)
    except (URLError,OSError,TimeoutError):r["hold_reason"]="network_failure"
    except (p.net.Hold,ValueError,UnicodeError,RecursionError):r["hold_reason"]="scope_or_parse_unconfirmed"
    validate(r,c);return r

def validate(r,c):
    require(r["version"]==VERSION and r["parent_run"]==PARENT and r["plan_blob"]==g.PIN and r["id"]==c["id"]=="H03" and r["target_sha256"]==p.digest(c["url"].encode()),"scope")
    require(r["robots_requests"]==1 and r["page_requests"] in (0,1) and (not r["page_requests"] or r["robots_status"]=="allowed") and r["model_calls"]==r["media_requests"]==0 and r["raw_body_archived"] is False and all(r[k] is False for k in FLAGS),"budget")
    allowed={"version","run_id","head_sha","parent_run","plan_blob","id","target_sha256","robots_requests","page_requests","robots_status","model_calls","media_requests","raw_body_archived","current","candidate","hold_reason","http_status"}|set(FLAGS)
    require(set(r)<=allowed,"fields")
    if "current" not in r:
        require("candidate" not in r and "hold_reason" in r,"hold");return
    require(r["page_requests"]==1 and "hold_reason" not in r,"page")
    for name in ("current","candidate"):
        x=r[name];a=x.get("alias_provenance")
        if name=="candidate" and a is not None:
            require(set(a)=={"og","schema"} and all(set(v)<=LABELS and all(type(n)==int and n>0 for n in v.values()) for v in a.values()),"provenance")
        else:require(a is None,"current provenance")
        y={k:v for k,v in x.items() if k not in ("alias_provenance","anchor_positions","anchor_status")}
        y.update(id="B02",target_sha256=r["target_sha256"],robots_requests=1,page_requests=1,robots_status="allowed")
        z=dict(id="E7",target_sha256=r["target_sha256"],robots_requests=1,page_requests=0,robots_status="unconfirmed",candidate_status="held",candidate_reason="dummy_validation_only",**FLAGS)
        prev.validate(dict(version=prev.VERSION,parent_run=prev.RUN,plan_blob=p.PLAN_PIN,cases=[y,z],robots_requests=2,page_requests=1,model_calls=0,media_requests=0,raw_body_archived=False),[dict(c,id=i) for i in prev.IDS])
        if x["candidate_status"]=="evidence_review_candidate":
            a=x["anchor_positions"]
            require(set(a)==set(c["anchors"]) and all(v==sorted(set(v)) and all(type(i)==int and 1<=i<=x["body_paragraphs"] for i in v) for v in a.values()),"positions")
            require(x["anchor_status"]==("both_observed" if all(a.values()) else "partial_or_missing"),"anchor status")
        else:require("anchor_positions" not in x and "anchor_status" not in x,"held anchors")
    require(r["current"]["prior_status"]==r["candidate"]["prior_status"],"same-response prior")
def summary(r):
    return {**{k:r[k] for k in ("version","run_id","head_sha","parent_run","plan_blob","robots_requests","page_requests","model_calls","media_requests","raw_body_archived")},
            "prior_status":r.get("current",{}).get("prior_status","not_assessed"),"current_status":r.get("current",{}).get("candidate_status","not_assessed"),"candidate_status":r.get("candidate",{}).get("candidate_status","not_assessed"),
            "source_ready_packets":0,"writer_grants":0,"publication_grants":0}
def verify(folder,c):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"review.json").read_bytes())
    for name in ("review.json","summary.json"):
        b=(folder/name).read_bytes();require(m["files"][name]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,c)
    require(m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r

def main():
    q=argparse.ArgumentParser()
    for k in ("plan","parent","old-plan","routing","old-actual","actual26","reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");a=q.parse_args()
    c=freeze(a.plan,a.parent,a.old_plan,a.routing,a.old_actual,a.actual26)
    if a.preflight:print("1 sealed regression case, max 1 robots + 1 original page");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and a.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not a.output.exists(),"dispatch")
    os.umask(0o077);r=observe(c,p.net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    a.output.mkdir(mode=0o700)
    for k,b in docs.items():(a.output/k).write_bytes(b)
    verify(a.output,c);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
