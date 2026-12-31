"""V60.33b: same sealed sources, bounded acquisition diagnostics only. No AI requests."""
import argparse,collections,datetime as dt,json,os,re,socket,ssl
from pathlib import Path
from urllib.parse import urljoin
from urllib.error import HTTPError,URLError
import test_editorial_composition_holdout_live as l
s,p,h,require=l.s,l.p,l.h,l.require
VERSION="60.33b"
IDS=s.IDS
PINS33={"run-id.txt":"84df960745b5f83b76178a52ee2942d761a02828","summary.json":"7723deb1608138bce347da23bc9dfd3806df992e","drafts.json":"8a995fc270c0f49927436e0a12a77bc81ad2b4d6","manifest.json":"590005abbe54f66be0d86f6b86a81c7492b59d59","masked-drafts.json":"f399bfac7c5ee6711d812c7873dd3ab7375d486d","arm-key.json":"f48325accba1704a71aedeb6c04f4ab74d57500f"}
PRIOR_REASONS={"J01":"scope_or_identity_unconfirmed","J02":"scope_or_identity_unconfirmed","J03":"network_failure"}
STAGES={"robots_fetch","robots_policy","page_fetch","candidate_parse","canonical","access","publisher","title","date","body","body_binding","eligible"}
FETCH_REASONS={"unexpected_response","content_encoding","header_directive","response_limit","other_guard"}
POLICY_REASONS={"robots_format_or_directive","robots_format","robots_pattern_unconfirmed","invalid_encoding","response_limit","other_guard"}
NETWORK={"dns","timeout","tls","connection_refused","connection_reset","os_error","other_network"}
HEADLINE={"malformed_h1","visible_h1_missing","visible_h1_empty_or_invalid","multiple_distinct_h1","invalid_declared_title","unresolved_declared_conflict","declared_title_missing","explicit_brand_suffix","duplicate_identical_h1","exact_title_agreement","not_assessed"}
DATES={"timestamp_declaration_agrees","calendar_label_agrees","calendar_only","invalid_or_conflicting","no_explicit_publication_declaration","no_comparable_prior_date","publication_declaration_matches_display","display_unconfirmed_or_conflicting"}
BODY={"ambiguous_or_missing","size_unconfirmed","unique_scoped_prose_observed"}
PRIOR={"meta_directive","canonical_unconfirmed","access_restricted_signal","desk_title_unconfirmed","declared_title_unconfirmed","date_unconfirmed","body_unconfirmed","body_size_unconfirmed",None}
CANDIDATE={"prior_guard_not_passed","publisher_alias_unconfirmed","title_unconfirmed","date_unconfirmed","body_unconfirmed","body_size_unconfirmed",None}
ALIASES={"confirmed_same_page_alias","conflicting","invalid","absent"}
STAGE_REASONS={
"robots_fetch":{"http_error","network_failure","fetch_guard","parse_failure"},
"robots_policy":{"robots_disallowed","policy_guard","parse_failure"},
"page_fetch":{"http_error","network_failure","fetch_guard","parse_failure"},
"candidate_parse":{"parse_failure","candidate_guard"},
"canonical":{"canonical_unconfirmed"},
"access":{"access_restricted_signal","meta_directive"},
"publisher":{"publisher_alias_unconfirmed"},
"title":{"title_unconfirmed"},
"date":{"date_unconfirmed"},
"body":{"body_unconfirmed","body_size_unconfirmed"},
"body_binding":{"binding_guard","parse_failure"},
"eligible":{"scoped_body_candidate"}}
def freeze(*args):
    plan=l.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==pin for k,pin in PINS33.items()),"V60.33 pins")
    r=l.verify(folder,plan)
    require(r["run_id"]=="52926472118" and r["head_sha"]=="af0945d457f913a656c333c54c1fb5f3d67348d5" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n" and r["pair_status"]=="cohort_incomplete" and r["model_calls"]==0 and {x["id"]:x["reason"] for x in r["cases"]}==PRIOR_REASONS,"prior")
    return plan
def network_kind(e):
    x=e.reason if isinstance(e,URLError) else e
    if isinstance(x,socket.gaierror):return "dns"
    if isinstance(x,(TimeoutError,socket.timeout)):return "timeout"
    if isinstance(x,ssl.SSLError):return "tls"
    if isinstance(x,ConnectionRefusedError):return "connection_refused"
    if isinstance(x,ConnectionResetError):return "connection_reset"
    if isinstance(x,OSError):return "os_error"
    return "other_network"
def guard_kind(e,allow):
    # Never store arbitrary exception text.
    return str(e) if str(e) in allow else "other_guard"
def date_observation(vals,c):
    ref=dt.date.fromisoformat(c.get("declared_calendar_date") or c["declared_date_utc"][:10])
    stampref=dt.datetime.fromisoformat(c["declared_date_utc"]) if c.get("declared_date_utc") else None
    counts=collections.Counter();day=[];minute=[]
    for value in vals:
        try:
            if not isinstance(value,str):raise ValueError()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
                date=dt.date.fromisoformat(value);counts["calendar"]+=1
            else:
                t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
                if t.utcoffset() is None or value.endswith("-00:00"):raise ValueError()
                date=t.date();counts["zoned"]+=1
                if stampref:minute.append(round((t-stampref).total_seconds()/60))
            day.append((date-ref).days)
        except (ValueError,TypeError,OverflowError):counts["invalid"]+=1
    return dict(counts=dict(counts),local_day_deltas=sorted(set(day)),utc_minute_deltas=sorted(set(minute)))
def candidate_diag(c,raw):
    y=h.a.candidate(c,raw)
    # Copy only fixed diagnostic labels/counts; no raw markup/text.
    keys=("prior_status","prior_reason","prior_headline_status","canonical_status","candidate_status","candidate_reason","base_h1_total","base_h1_hidden","base_h1_visible","candidate_h1_visible","candidate_header_scope_used","candidate_header_matches","candidate_scoped_h1_matches","publisher_alias_status","alias_provenance","headline_field_relations","candidate_headline_reason","desk_title_match","bound_schema_count","date_status","body_status","body_characters","body_paragraphs","body_sha256")
    diag={k:y[k] for k in keys if k in y}
    if y["candidate_status"]!="evidence_review_candidate":
        reason=y["candidate_reason"]
        if reason=="prior_guard_not_passed":
            old=y["prior_reason"]
            if old in ("access_restricted_signal","meta_directive"):stage,reason="access",old
            elif y["canonical_status"]!="matched":stage,reason="canonical","canonical_unconfirmed"
            else:stage,reason="candidate_parse","candidate_guard"
        else:stage={"publisher_alias_unconfirmed":"publisher","title_unconfirmed":"title","date_unconfirmed":"date","body_unconfirmed":"body","body_size_unconfirmed":"body"}[reason]
        # Additional same-response observation, not relaxed matching/admission.
        if stage in ("title","date"):
            html=p.net.decode(raw);page=p.old.Page(c["route"]);page.feed(html);page.close()
            if stage=="title":
                parser=h.a.prev.ScopedHeading(c["route"]) if y.get("candidate_header_scope_used") else h.a.h.Headings(c["route"])
                parser.feed(html);parser.close()
                headings={h.a.h.norm(x[0]) for x in parser.rows if h.a.h.safe(x[0])}
                if len(headings)==1:
                    t=next(iter(headings));expected=h.a.h.norm(c["title"]);fold=lambda z:z.translate(str.maketrans({"‘":"'","’":"'","“":'"',"”":'"'}))
                    diag["desk_title_relation"]="exact" if t==expected else "quote_typography_only" if fold(t)==fold(expected) else "different"
                else:diag["desk_title_relation"]="unconfirmed"
            else:
                bound=h.a.h.bound_articles(page,c["url"])
                vals=page.meta["article:published_time"]+page.meta["datepublished"]+[x.get("datePublished") for x in bound if "datePublished" in x]
                diag["date_observation"]=date_observation(vals,c)
        return dict(status="held",stage=stage,reason=reason,diagnostic=diag)
    try:_,binding=s.bind(c,raw)
    except p.net.Hold as e:
        return dict(status="held",stage="body_binding",reason="binding_guard",guard=guard_kind(e,{"source identity","scope","body","response_limit","invalid_encoding"}),diagnostic=diag)
    except (ValueError,UnicodeError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
        return dict(status="held",stage="body_binding",reason="parse_failure",diagnostic=diag)
    require(binding["body_sha256"]==diag["body_sha256"],"same response binding")
    return dict(status="evidence_review_candidate",stage="eligible",reason="scoped_body_candidate",diagnostic=diag,binding=binding)
def observe(plan,get,run,head):
    rows=[]
    for c in plan["cases"]:
        row=dict(id=c["id"],source_ref=p.digest(c["url"].encode()),prior_reason=PRIOR_REASONS[c["id"]],robots_requests=1,page_requests=0,robots_status="unconfirmed",status="held",stage="robots_fetch",reason="parse_failure")
        try:
            robots=get(urljoin(c["url"],"/robots.txt"))
            row["stage"]="robots_policy"
            allow=p.net.robot_policy(robots,c["url"],False)
            row["robots_status"]="allowed" if allow else "disallowed"
            if allow:
                row.update(stage="page_fetch",page_requests=1)
                raw=get(c["url"]);row["stage"]="candidate_parse"
                row.update(candidate_diag(c,raw))
            else:row["reason"]="robots_disallowed"
        except HTTPError as e:row.update(reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError) as e:row.update(reason="network_failure",network_kind=network_kind(e))
        except p.net.Hold as e:
            stage=row["stage"];allow=POLICY_REASONS if stage=="robots_policy" else FETCH_REASONS if stage in ("robots_fetch","page_fetch") else {"response_limit","invalid_encoding"}
            row.update(reason="policy_guard" if stage=="robots_policy" else "fetch_guard" if stage in ("robots_fetch","page_fetch") else "candidate_guard",guard=guard_kind(e,allow))
        except (ValueError,UnicodeError,TypeError,KeyError,AttributeError,IndexError,RecursionError):row["reason"]="parse_failure"
        rows.append(row)
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=s.PLAN_PIN,parent_drafts_blob=PINS33["drafts.json"],cases=rows,robots_requests=3,page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False,**h.FLAGS)
    validate(r,plan);return r
def validate_diag(x):
    enums={"prior_status":{"held","evidence_review_candidate"},"prior_reason":PRIOR,"prior_headline_status":HEADLINE,"canonical_status":{"not_assessed","matched"},"candidate_status":{"held","identity_candidate","evidence_review_candidate"},"candidate_reason":CANDIDATE,"publisher_alias_status":ALIASES,"candidate_headline_reason":HEADLINE,"date_status":DATES,"body_status":BODY,"desk_title_relation":{"exact","quote_typography_only","different","unconfirmed"}}
    counts={"base_h1_total","base_h1_hidden","base_h1_visible","candidate_h1_visible","candidate_header_matches","candidate_scoped_h1_matches","bound_schema_count","body_characters","body_paragraphs"}
    bools={"candidate_header_scope_used","desk_title_match"}
    require(set(x)<=set(enums)|counts|bools|{"alias_provenance","headline_field_relations","body_sha256","date_observation"},"diag fields")
    require(all(x[k] in v for k,v in enums.items() if k in x) and all(type(x[k]) is int and 0<=x[k]<=3000000 for k in counts if k in x) and all(type(x[k]) is bool for k in bools if k in x),"diag values")
    if "body_sha256" in x:require(re.fullmatch("[a-f0-9]{64}",x["body_sha256"]),"body hash")
    for k,fields,labels in (("alias_provenance",{"og","schema"},h.a.LABELS),("headline_field_relations",{"og_title","meta_headline","schema_headline"},{"empty","invalid","exact","brand_suffix","conflict","missing"})):
        if k in x:
            require(set(x[k])<=fields and all(set(z)<=labels and all(type(n) is int and 0<n<=3000000 for n in z.values()) for z in x[k].values()),"diag counts")
    if "date_observation" in x:
        y=x["date_observation"];require(set(y)=={"counts","local_day_deltas","utc_minute_deltas"} and set(y["counts"])<={"calendar","zoned","invalid"} and all(type(n) is int and 0<n<=3000000 for n in y["counts"].values()),"date detail")
        for k in ("local_day_deltas","utc_minute_deltas"):require(type(y[k]) is list and y[k]==sorted(set(y[k])) and all(type(n) is int for n in y[k]),"date deltas")
def validate(r,plan):
    require(set(r)=={"version","run_id","head_sha","plan_blob","parent_drafts_blob","cases","robots_requests","page_requests","model_calls","media_requests","raw_body_archived"}|set(h.FLAGS),"result fields")
    require(r["version"]==VERSION and r["plan_blob"]==s.PLAN_PIN and r["parent_drafts_blob"]==PINS33["drafts.json"] and tuple(x["id"] for x in r["cases"])==IDS,"scope")
    require(r["robots_requests"]==3 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=3 and r["model_calls"]==r["media_requests"]==0 and r["raw_body_archived"] is False and all(r[k] is False for k in h.FLAGS),"bounds")
    for x,c in zip(r["cases"],plan["cases"]):
        require(set(x)<={"id","source_ref","prior_reason","robots_requests","page_requests","robots_status","status","stage","reason","diagnostic","binding","http_status","network_kind","guard"},"row fields")
        require(x["source_ref"]==p.digest(c["url"].encode()) and x["prior_reason"]==PRIOR_REASONS[x["id"]] and x["robots_requests"]==1 and x["page_requests"] in (0,1) and x["robots_status"] in ("unconfirmed","allowed","disallowed") and (not x["page_requests"] or x["robots_status"]=="allowed"),"source")
        require(x["stage"] in STAGES and x["reason"] in STAGE_REASONS[x["stage"]] and x["status"] in ("held","evidence_review_candidate"),"stage")
        require(bool(x["page_requests"])==(x["stage"] not in ("robots_fetch","robots_policy")),"page stage")
        if "http_status" in x:require(x["reason"]=="http_error" and type(x["http_status"]) is int and 100<=x["http_status"]<=599,"http")
        if "network_kind" in x:require(x["reason"]=="network_failure" and x["network_kind"] in NETWORK,"network")
        if "guard" in x:require(x["guard"] in FETCH_REASONS|POLICY_REASONS|{"source identity","scope","body","invalid_encoding"},"guard")
        if "diagnostic" in x:validate_diag(x["diagnostic"])
        if x["status"]=="evidence_review_candidate":
            b=x["binding"];d=x["diagnostic"];require(x["stage"]=="eligible" and d["candidate_status"]=="evidence_review_candidate" and d["canonical_status"]=="matched" and d["desk_title_match"] is True and d["date_status"] in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"),"candidate")
            require(set(b)=={"body_sha256","paragraph_fingerprints","body_characters","body_paragraphs"} and b["body_sha256"]==d["body_sha256"] and b["body_characters"]==d["body_characters"] and b["body_paragraphs"]==d["body_paragraphs"] and 200<=b["body_characters"]<=12000 and 2<=b["body_paragraphs"]<=100 and len(b["paragraph_fingerprints"])==b["body_paragraphs"] and all(re.fullmatch("[a-f0-9]{64}",v) for v in b["paragraph_fingerprints"]),"binding")
        else:require(x["stage"]!="eligible" and "binding" not in x,"hold")
def summary(r):
    return {k:r[k] for k in ("version","run_id","head_sha","plan_blob","parent_drafts_blob","robots_requests","page_requests","model_calls","media_requests","raw_body_archived")}|{"sources":{x["id"]:{k:x[k] for k in ("status","stage","reason","robots_status")} for x in r["cases"]},"writer_grants":0,"publication_grants":0}
def verify(folder,plan):
    r=h.unique_json((folder/"review.json").read_bytes());m=h.unique_json((folder/"manifest.json").read_bytes())
    require(set(m["files"])=={"review.json","summary.json"},"manifest")
    for n in m["files"]:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"file")
    validate(r,plan);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and h.unique_json((folder/"summary.json").read_bytes())==summary(r),"binding");return r
def main():
    q=argparse.ArgumentParser();keys=l.KEYS+("actual33",)
    for k in keys+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args();plan=freeze(*(getattr(z,k) for k in keys))
    if z.preflight:print("3 exact sealed originals; source diagnostics only, zero model requests");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    os.umask(0o077);r=observe(plan,p.net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))};docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for n,b in docs.items():(z.output/n).write_bytes(b)
    verify(z.output,plan);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
