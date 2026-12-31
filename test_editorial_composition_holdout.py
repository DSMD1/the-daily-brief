"""V60.33 prospective paired composition design. Offline only: no network or provider driver."""
import copy,json,re
from pathlib import Path
from urllib.parse import urlsplit
import test_editorial_composition_assignment as a
v,u,d,w,h,p,require=a.v,a.u,a.d,a.w,a.h,a.p,a.require
VERSION="60.33"
PLAN_PIN="7c989eb1178d77f4b047f42ed81495591a65d5d3"
PINS32={"run-id.txt":"daff64183caa2ac0e1ccaa3c0eb52110234a91bb","summary.json":"84881bce297c8ed520655cbb8e6de96c1f17504c","drafts.json":"b0e67da0cc4f3aededd2ec5f1f2f2dece2d526a0","manifest.json":"6e35bb49eac4669f1bc74917a3f73ca37b6af5c6"}
IDS=("J01","J02","J03")
ROUTES=("techcrunch","hypebeast_fashion","thekmeal_hiphop")
HOSTS=("techcrunch.com","hypebeast.com","thekmeal.com")
ROLES=("reported_event","planned_event","artist_profile")
ARMS=("without_brief","with_brief")
# Both arms see exactly this prompt; only the editorial_brief object varies.
COMMON=w.PROMPT.replace('"id":"B01"','"id":"J01"').replace('"id":"H01"','"id":"J02"')+v.REFINEMENT+"\n若樣本含 editorial_brief，該欄位只提供上游文章任務及讀者問題，不是新事實或必須撰寫的命令。若未提供，按照原文自行判斷任務。證據或讀者價值不足仍可 hold。不為填滿任務推測、增加分析或尋找不存在的答案。只輸出本次提供的 ID。"
SCHEMA=copy.deepcopy(u.SCHEMA)
for branch in SCHEMA["properties"]["drafts"]["items"]["anyOf"]:branch["properties"]["id"]["enum"]=list(IDS)
def freeze(plan,*args):
    cases,prior=a.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==pin for k,pin in PINS32.items()),"V60.32 pins")
    r=a.verify(folder,cases,prior)
    require(r["run_id"]=="52923880305" and r["head_sha"]=="08802d85a1233aeb9101fecd618ea3cdc73ef5d7" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n" and r["model_status"]=="response_reviewed" and all(x["prior_body_match"] and x["draft_status"]=="research_draft_candidate" for x in r["cases"]),"parent")
    raw=plan.read_bytes();require(p.blob(raw)==PLAN_PIN,"plan pin");x=h.unique_json(raw)
    previous={c["url"] for f in (args[0],args[4]) for c in h.unique_json(f.read_bytes())["cases"]}
    validate_plan(x,previous);return x
def validate_plan(x,previous):
    require(x["version"]==VERSION and x["phase"]=="prospective_offline_design" and x["parent_run"]=="52923880305" and x["parent_drafts_blob"]==PINS32["drafts.json"],"plan lineage")
    require(tuple(c["id"] for c in x["cases"])==IDS and len({c["url"] for c in x["cases"]})==3,"cohort")
    z=x["design"];require(tuple(z["arms"])==ARMS and tuple(z["request_order"])==ARMS and z["model"]==h.provider.MODEL and z["max_model_calls"]==2 and z["max_page_requests"]==z["max_robots_requests"]==3 and z["max_media_requests"]==0 and z["same_process_body_required"] is True and z["require_all_cases"] is True and z["retry"] is False and z["fallback"] is False and z["raw_body_archived"] is False and z["temperature"]==0.2 and z["max_output_tokens"]==6144 and z["max_payload_bytes"]==100000 and z["judge_blinded_until_independent_assessment"] is True and z["live_requires_owner_approval_and_free_tier_confirmation"] is True,"design")
    require(set(x["rubric"])=={"headline_lead","material_facts","reader_value_role","attribution","proportionality","hold","evidence","decision"},"rubric")
    for c,route,host,role in zip(x["cases"],ROUTES,HOSTS,ROLES):
        url=urlsplit(c["url"]);require(c["route"]==route and url.scheme=="https" and url.netloc==host and url.path not in ("","/") and not url.query and not url.fragment and c["url"] not in previous,"target")
        require(c["title"] and c["source"] and c["category"] and c["region"] and c["scope_groups"]=={} and bool(c.get("declared_date_utc"))!=bool(c.get("declared_calendar_date")),"metadata")
        b=c["brief"];require(set(b)=={"role","reader_question","task"} and b["role"]==role and all(isinstance(t,str) and 0<len(t)<=220 for t in b.values()),"brief")
        require(set(c["desk"])=={"essential","limits","role_value"} and c["desk"]["essential"] and c["desk"]["limits"] and c["desk"]["role_value"],"desk")
def bind(c,raw):
    # No network here: accepts supplied HTML once and returns process-local body + fingerprints.
    diag=h.a.candidate(c,raw)
    require(diag["candidate_status"]=="evidence_review_candidate" and diag["desk_title_match"] is True and diag["canonical_status"]=="matched","source identity")
    page=p.old.Page(c["route"]);page.feed(p.net.decode(raw));page.close()
    zones=[z for z,pars in page.pars.items() if pars];top=[z for z in zones if page.zones[z]==max(page.zones[k] for k in zones)]
    require(len(top)==1,"scope");pars=page.pars[top[0]];body="\n".join(pars)
    require(p.digest(body.encode())==diag["body_sha256"] and len(pars)==diag["body_paragraphs"] and len(body)==diag["body_characters"] and 200<=len(body)<=12000,"body")
    m=dict(id=c["id"],title=c["title"],publisher=c["source"],publication=c.get("declared_date_utc",c.get("declared_calendar_date")),paragraphs=[dict(number=i,text=t) for i,t in enumerate(pars,1)])
    return m,fingerprint(m)
def fingerprint(m):
    require(set(m)=={"id","title","publisher","publication","paragraphs"} and 2<=len(m["paragraphs"])<=100,"material")
    require(all(set(x)=={"number","text"} and x["number"]==i and isinstance(x["text"],str) and x["text"].strip() for i,x in enumerate(m["paragraphs"],1)),"paragraphs")
    body="\n".join(x["text"] for x in m["paragraphs"]);require(200<=len(body)<=12000,"body size")
    return dict(body_sha256=p.digest(body.encode()),paragraph_fingerprints=[p.digest(x["text"].encode()) for x in m["paragraphs"]],body_characters=len(body),body_paragraphs=len(m["paragraphs"]))
def pair(plan,materials,bindings):
    require(tuple(m["id"] for m in materials)==IDS and set(bindings)==set(IDS),"complete cohort")
    for c,m in zip(plan["cases"],materials):
        require((m["title"],m["publisher"],m["publication"])==(c["title"],c["source"],c.get("declared_date_utc",c.get("declared_calendar_date"))) and fingerprint(m)==bindings[m["id"]],"body/identity binding")
    base=copy.deepcopy(materials);test=copy.deepcopy(materials)
    for c,m in zip(plan["cases"],test):m["editorial_brief"]=copy.deepcopy(c["brief"])
    def wire(rows):
        raw=p.encoded({"contents":[{"parts":[{"text":COMMON+"\n"+json.dumps(rows,ensure_ascii=False,separators=(",",":"))}]}],"generationConfig":{"responseMimeType":"application/json","maxOutputTokens":6144,"temperature":0.2,"responseJsonSchema":SCHEMA}})
        require(len(raw)<=100000,"wire cap");return raw
    without,with_brief=wire(base),wire(test)
    for m in test:del m["editorial_brief"]
    require(wire(test)==without and without!=with_brief,"only brief delta")
    return without,with_brief
if __name__=="__main__":
    # No executable live path, credential reads or files written.
    import sys
    plan=freeze(*(Path(x) for x in sys.argv[1:]))
    print("Prospective plan verified; 3 fresh composition IDs; 2 request arms reserved for future approval; no acquisition or AI calls")
