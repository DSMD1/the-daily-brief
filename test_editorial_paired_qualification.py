"""V60.33e: prospective two-role paired Writer observation, exact V60.33d body binding."""
import argparse,copy,json,os,re,secrets
from pathlib import Path
from urllib.parse import urljoin
from urllib.error import HTTPError,URLError
import test_editorial_composition_holdout as s
import test_editorial_source_qualification_live as parent
p,d,w,h,require=s.p,s.d,s.w,s.h,s.require
q=parent.q
VERSION="60.33e"
PLAN_PIN="ce31242b0d0df2a43c7aa1c24482fd61fe4dd665"
PARENT_PIN="336238bd17c6a668a88e27208f1665ba452297d9"
PARENT_RUN="52932828906"
PARENT_HEAD="ddc855e527995bdc1197eacba2005b74a445fd7c"
IDS=("J01","Q02")
ARMS=s.ARMS
COMMON=s.COMMON.replace('"id":"J02"','"id":"Q02"')
SCHEMA=copy.deepcopy(s.SCHEMA)
for branch in SCHEMA["properties"]["drafts"]["items"]["anyOf"]:branch["properties"]["id"]["enum"]=list(IDS)
KEYS=("plan","qualification","old","diag","review")
FILES=("drafts.json","summary.json","masked-drafts.json","arm-key.json")
HASH=re.compile(r"[a-f0-9]{64}")
def freeze(plan,qualification,old,diag,review):
    prior=parent.freeze(qualification,old,diag)
    raw=review.read_bytes();require(p.blob(raw)==PARENT_PIN,"parent review pin")
    r=h.unique_json(raw);parent.validate(r,prior)
    require(r["run_id"]==PARENT_RUN and r["head_sha"]==PARENT_HEAD and r["status"]=="cohort_held" and not r["cohort"],"parent lineage")
    raw=plan.read_bytes();require(p.blob(raw)==PLAN_PIN,"paired plan pin")
    plan=h.unique_json(raw)
    require(plan["version"]==VERSION and plan["parent_run"]==PARENT_RUN and plan["parent_head"]==PARENT_HEAD and plan["parent_review_blob"]==PARENT_PIN,"plan lineage")
    expected=[]
    for slot in ("society","fashion"):
        expected.append(next(x for x in r["audit"] if x["slot"]==slot and x["status"]=="qualification_candidate"))
    require(tuple(x["id"] for x in expected)==tuple(c["id"] for c in plan["cases"])==IDS,"prospective scope")
    prior_cases={c["id"]:c for c in parent.cases(prior)}
    for c,x,role in zip(plan["cases"],expected,("reported_event","planned_event")):
        require({k:v for k,v in c.items() if k not in ("brief","binding")}==prior_cases[c["id"]] and c["binding"]=={k:x[k] for k in parent.BIND},"exact prior binding")
        require(set(c["brief"])=={"role","reader_question","task"} and c["brief"]["role"]==role and all(isinstance(t,str) and 0<len(t)<=220 for t in c["brief"].values()),"brief")
    require(plan["design"]==dict(arms=list(ARMS),max_model_calls=2,max_robots_requests=2,max_page_requests=2,require_exact_parent_body=True,require_both=True,model=h.provider.MODEL,retry=False,fallback=False,raw_body_archived=False,original_cohort_remains_held=True),"design")
    return plan
def bind(c,raw):
    a=q.qualify(c,raw)
    require(a["status"]=="qualification_candidate","source qualification")
    require({k:a[k] for k in parent.BIND}==c["binding"],"parent body changed")
    page=p.old.Page(c["route"]);page.feed(p.net.decode(raw));page.close()
    zones=[z for z,pars in page.pars.items() if pars];top=[z for z in zones if page.zones[z]==max(page.zones[k] for k in zones)]
    require(len(top)==1,"scope")
    m=dict(id=c["id"],title=c["title"],publisher=c["source"],publication=c.get("declared_date_utc",c.get("declared_calendar_date")),paragraphs=[dict(number=i,text=t) for i,t in enumerate(page.pars[top[0]],1)])
    b=s.fingerprint(m);require(b==c["binding"],"exact material binding");return m,b
def pair(plan,materials,bindings):
    require(tuple(m["id"] for m in materials)==IDS and set(bindings)==set(IDS),"complete cohort")
    for c,m in zip(plan["cases"],materials):
        require((m["title"],m["publisher"],m["publication"])==(c["title"],c["source"],c.get("declared_date_utc",c.get("declared_calendar_date"))) and s.fingerprint(m)==bindings[m["id"]]==c["binding"],"identity and parent binding")
    test=copy.deepcopy(materials)
    for c,m in zip(plan["cases"],test):m["editorial_brief"]=copy.deepcopy(c["brief"])
    def wire(rows):
        raw=p.encoded({"contents":[{"parts":[{"text":COMMON+"\n"+json.dumps(rows,ensure_ascii=False,separators=(",",":"))}]}],"generationConfig":{"responseMimeType":"application/json","maxOutputTokens":6144,"temperature":0.2,"responseJsonSchema":SCHEMA}})
        require(len(raw)<=100000,"wire cap");return raw
    without,with_brief=wire(materials),wire(test)
    for m in test:del m["editorial_brief"]
    require(wire(test)==without and without!=with_brief,"only brief delta")
    return without,with_brief
def acquire(plan,get):
    rows=[];materials=[];bindings={}
    for c in plan["cases"]:
        row=dict(id=c["id"],source_ref=p.digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",status="held",reason="unknown")
        try:
            allowed=p.net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
            row["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:
                row["page_requests"]=1
                material,binding=bind(c,get(c["url"]))
                row.update(status="evidence_review_candidate",reason=None,**binding)
                materials.append(material);bindings[c["id"]]=binding
            else:row["reason"]="robots_disallowed"
        except HTTPError as e:row.update(reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):row["reason"]="network_failure"
        except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):row["reason"]="scope_or_identity_unconfirmed"
        rows.append(row)
    return rows,materials,bindings
def arm(raw,materials,request):
    r=dict(status="held",payload_sha256=p.digest(raw),payload_bytes=len(raw),usage={},rows={})
    try:
        response=request(raw);r["response_sha256"]=p.digest(response)
        diag,usage,rows=d.diagnose(response,materials)
        r.update(diagnostics=diag,usage=usage,rows=rows)
        if diag["stage"]=="accepted":
            r["status"]="complete" if all(x["draft_status"] in ("research_draft_candidate","editorial_hold") for x in rows.values()) else "row_contract_held"
        else:r["reason"]="response_or_contract_hold"
    except HTTPError as e:r["reason"]="http_"+str(e.code)
    except (URLError,OSError,TimeoutError):r["reason"]="transport_failure"
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):r["reason"]="diagnostic_or_transport_contract_hold"
    return r
def observe(plan,get,request,run,head):
    rows,m,b=acquire(plan,get)
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=PLAN_PIN,parent_review_blob=PARENT_PIN,schema_sha256=p.digest(p.encoded(SCHEMA)),common_prompt_sha256=p.digest(COMMON.encode()),model=h.provider.MODEL,cases=rows,arms={},robots_requests=2,page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False,pair_status="cohort_incomplete",**h.FLAGS)
    if len(m)==2:
        try:raw_a,raw_b=pair(plan,m,b)
        except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError):r["pair_status"]="payload_held"
        else:
            r["arms"][ARMS[0]]=arm(raw_a,m,request);r["model_calls"]=1
            if r["arms"][ARMS[0]]["status"]=="complete":
                r["arms"][ARMS[1]]=arm(raw_b,m,request);r["model_calls"]=2
                r["pair_status"]="complete" if r["arms"][ARMS[1]]["status"]=="complete" else "second_arm_held"
            else:r["pair_status"]="first_arm_held"
    validate(r,plan);return r
def validate_arm(r,b):
    require(set(r)<={"status","payload_sha256","payload_bytes","usage","rows","response_sha256","diagnostics","reason"} and 0<r["payload_bytes"]<=100000 and bool(HASH.fullmatch(r["payload_sha256"])),"arm fields")
    require(r["status"] in ("held","complete","row_contract_held") and set(r["usage"])<=d.USAGE and all(type(v) is int and v>=0 for v in r["usage"].values()),"arm state")
    if "diagnostics" in r:
        diag=dict(r["diagnostics"]);reasons=diag.pop("row_reasons",None)
        d.check_diag(diag)
        if reasons is not None:require(type(reasons) is dict and set(reasons)==set(IDS) and all(x in d.ROW_REASONS for x in reasons.values()),"diagnostic scope")
        require(bool(HASH.fullmatch(r["response_sha256"])),"response hash")
        if diag["stage"]=="accepted":
            require(set(r["rows"])==set(IDS) and reasons is not None and "reason" not in r,"decoded scope")
            complete=True
            for i,x in r["rows"].items():
                require(x["draft_status"] in ("research_draft_candidate","editorial_hold","draft_contract_held"),"row status")
                if x["draft_status"]=="draft_contract_held":
                    require(set(x)=={"draft_status"} and reasons[i]!="accepted","held row");complete=False
                else:
                    require(set(x)=={"draft_status","draft"} and x["draft"]["id"]==i and x["draft"]["decision"]==("draft" if x["draft_status"]=="research_draft_candidate" else "hold") and reasons[i]=="accepted","draft")
                    w.check(x["draft"],b[i]["body_paragraphs"])
            require(r["status"]==("complete" if complete else "row_contract_held"),"arm completeness")
            return
    require(r["status"]=="held" and not r["rows"] and (r.get("reason") in ("response_or_contract_hold","transport_failure","diagnostic_or_transport_contract_hold") or re.fullmatch("http_[1-5][0-9]{2}",r.get("reason",""))),"held arm")
def validate(r,plan):
    require(set(r)=={"version","run_id","head_sha","plan_blob","parent_review_blob","schema_sha256","common_prompt_sha256","model","cases","arms","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","pair_status"}|set(h.FLAGS),"result fields")
    require(r["version"]==VERSION and r["plan_blob"]==PLAN_PIN and r["parent_review_blob"]==PARENT_PIN and r["schema_sha256"]==p.digest(p.encoded(SCHEMA)) and r["common_prompt_sha256"]==p.digest(COMMON.encode()) and r["model"]==h.provider.MODEL,"binding")
    require(tuple(x["id"] for x in r["cases"])==IDS and r["robots_requests"]==2 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=2 and r["media_requests"]==0 and r["raw_body_archived"] is False and all(r[k] is False for k in h.FLAGS),"budget/grants")
    b={}
    for x,c in zip(r["cases"],plan["cases"]):
        base={"id","source_ref","robots_requests","page_requests","robots_status","status","reason"}
        require(x["source_ref"]==p.digest(c["url"].encode()) and x["robots_requests"]==1 and x["page_requests"] in (0,1) and x["robots_status"] in ("allowed","disallowed","unconfirmed") and (not x["page_requests"] or x["robots_status"]=="allowed"),"source")
        if x["status"]=="evidence_review_candidate":
            require(set(x)==base|{"body_sha256","paragraph_fingerprints","body_characters","body_paragraphs"} and x["page_requests"]==1 and x["reason"] is None and 200<=x["body_characters"]<=12000 and 2<=x["body_paragraphs"]<=100 and len(x["paragraph_fingerprints"])==x["body_paragraphs"] and all(HASH.fullmatch(v) for v in [x["body_sha256"]]+x["paragraph_fingerprints"]),"body")
            require({k:x[k] for k in parent.BIND}==c["binding"],"parent evidence");b[x["id"]]=x
        else:
            require(x["status"]=="held" and set(x)<=base|{"http_status"} and x["reason"] in ("robots_disallowed","http_error","network_failure","scope_or_identity_unconfirmed"),"source hold")
            if "http_status" in x:require(x["reason"]=="http_error" and type(x["http_status"]) is int and 100<=x["http_status"]<=599,"http")
    arms=r["arms"];require(set(arms)==set(ARMS[:r["model_calls"]]) and type(r["model_calls"]) is int and 0<=r["model_calls"]<=2,"request census")
    if len(b)!=2:
        require(not arms and r["pair_status"]=="cohort_incomplete","incomplete cohort");return
    if not arms:
        require(r["pair_status"]=="payload_held","payload hold");return
    for a in arms.values():validate_arm(a,b)
    if arms[ARMS[0]]["status"]!="complete":
        require(r["model_calls"]==1 and r["pair_status"]=="first_arm_held","first hold");return
    require(r["model_calls"]==2 and arms[ARMS[0]]["payload_sha256"]!=arms[ARMS[1]]["payload_sha256"],"paired input")
    require(r["pair_status"]==("complete" if arms[ARMS[1]]["status"]=="complete" else "second_arm_held"),"pair state")
def mask(r,shuffle=secrets.SystemRandom().shuffle):
    masked=dict(version=VERSION,run_id=r["run_id"],pair_status=r["pair_status"],cases={})
    key=dict(version=VERSION,run_id=r["run_id"],cases={})
    if r["pair_status"]=="complete":
        for i in IDS:
            order=list(ARMS);shuffle(order);key["cases"][i]=dict(zip(("X","Y"),order))
            masked["cases"][i]={label:r["arms"][a]["rows"][i] for label,a in key["cases"][i].items()}
    verify_mask(r,masked,key);return masked,key
def verify_mask(r,masked,key):
    require(set(masked)=={"version","run_id","pair_status","cases"} and set(key)=={"version","run_id","cases"} and masked["version"]==key["version"]==VERSION and masked["run_id"]==key["run_id"]==r["run_id"] and masked["pair_status"]==r["pair_status"],"mask binding")
    require(set(masked["cases"])==set(key["cases"])==(set(IDS) if r["pair_status"]=="complete" else set()),"mask census")
    for i,options in key["cases"].items():
        require(set(options)=={"X","Y"} and set(options.values())==set(ARMS) and masked["cases"][i]=={label:r["arms"][a]["rows"][i] for label,a in options.items()},"mask mapping")
def summary(r):
    return {k:r[k] for k in ("version","run_id","head_sha","plan_blob","parent_review_blob","schema_sha256","common_prompt_sha256","model","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","pair_status")}|{"sources":{x["id"]:x["status"] for x in r["cases"]},"arms":{a:{k:v[k] for k in ("status","usage","payload_sha256","payload_bytes")}|({"reason":v["reason"]} if "reason" in v else {})|{"row_statuses":{i:x["draft_status"] for i,x in v["rows"].items()}} for a,v in r["arms"].items()},"writer_grants":0,"publication_grants":0}
def verify(folder,plan):
    m=h.unique_json((folder/"manifest.json").read_bytes());docs={}
    require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])==set(FILES),"manifest")
    for n in FILES:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"manifest");docs[n]=h.unique_json(raw)
    r=docs["drafts.json"];validate(r,plan);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and docs["summary.json"]==summary(r),"binding");verify_mask(r,docs["masked-drafts.json"],docs["arm-key.json"]);return r
def main():
    q=argparse.ArgumentParser()
    for k in KEYS+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args();plan=freeze(*(getattr(z,k) for k in KEYS))
    if z.preflight:print("2 sealed originals, same process, two independent requests maximum");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(plan,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    masked,arm_key=mask(r);docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r)),"masked-drafts.json":p.encoded(masked),"arm-key.json":p.encoded(arm_key)}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for n,raw in docs.items():(z.output/n).write_bytes(raw)
    verify(z.output,plan);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
