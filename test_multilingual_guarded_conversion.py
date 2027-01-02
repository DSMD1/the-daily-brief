"""V60.36c: one bounded live conversion using sealed role/occurrence markers."""
import argparse,json,os,re
from pathlib import Path
from urllib.error import HTTPError,URLError
import test_multilingual_identity_guard as g
b,a,c,p,q,h,require=g.b,g.a,g.c,g.p,g.q,g.h,g.require
v=c.v
VERSION="60.36c"
KEYS=a.KEYS+("visible","claim-map","audit","ledger","guard-summary")
GUARD_SUMMARY_PIN="ba4e654ffb5391c86e0ea8bdfeac57bd1ee7fc00"
ADDENDUM="""\n名稱標記保護：資料中形如 __DBID_0001__ 的字串是由程式管理的專有名稱位置。把標記視為不可變的專有名詞，保留每個標記的完整 ASCII 字串、所在欄位及先後順序；不得翻譯、刪除、重複、移到別欄、交換或添加標記，也不要猜測、補充或展開它代表的名稱。翻譯標記以外的韓文敘事為自然繁體中文，保留原有語意、關係和歸因。"""
PROMPT=c.PROMPT+ADDENDUM
def freeze(*paths):
    cases,w,d,visible,m=b.freeze(*paths[:-3]);b.verify(cases,w,d,visible,m)
    audit,ledger_path,summary_path=paths[-3:]
    require(all(q.blob((audit/n).read_bytes())==sha for n,sha in g.AUDIT_PINS.items()) and q.blob(ledger_path.read_bytes())==g.LEDGER_PIN and q.blob(summary_path.read_bytes())==GUARD_SUMMARY_PIN,"guard ancestry")
    a.verify(audit,cases,w,d)
    ledger=h.unique_json(ledger_path.read_bytes());summary=g.verify_ledger(ledger,cases,w,d,m);summary["ledger_blob"]=g.LEDGER_PIN
    require(summary==h.unique_json(summary_path.read_bytes()),"guard replay equality")
    return w,d,ledger
def plans(w,ledger):
    out={}
    for ix,i in enumerate(v.IDS):
        draft=w["arm"]["rows"][i]["draft"];z=g.plan(draft,ledger["cases"][i]["bindings"])
        # Distinct marker namespace per case, not just per field.
        forward={r["token"]:f"__DBID_{int(r['token'][7:11])+1000*ix:04d}__" for rows in z["table"].values() for r in rows}
        raw={k:g.TOKEN.sub(lambda m:forward[m.group()],t) for k,t in z["fields"].items()}
        out[i]=dict(fields=raw,reverse={v0:k for k,v0 in forward.items()},count=len(forward))
    all_tokens=[n for x in out.values() for n in x["reverse"]]
    require(len(all_tokens)==len(set(all_tokens)) and len(all_tokens)>0,"marker cohort")
    return out
def input_fields(w,ledger):
    z=plans(w,ledger)
    return [dict(id=i,decision="draft",fields=[dict(field=f,text=t) for f,t in z[i]["fields"].items()]) for i in v.IDS]
def wire(w,ledger):
    raw=p.encoded({"contents":[{"parts":[{"text":PROMPT+"\n"+json.dumps(input_fields(w,ledger),ensure_ascii=False,separators=(",",":"))}]}],"generationConfig":{"responseMimeType":"application/json","responseJsonSchema":c.SCHEMA,"maxOutputTokens":4096,"temperature":0.2}})
    require(0<len(raw)<=40000,"payload cap");return raw
def parse(z,w,ledger):
    expected=plans(w,ledger)
    require(type(z) is dict and set(z)=={"cases"} and type(z["cases"]) is list and len(z["cases"])==len(v.IDS),"response census")
    restored=[];screens={};marker_counts={}
    for i,row in zip(v.IDS,z["cases"]):
        require(type(row) is dict and set(row)=={"id","decision","fields"} and row["id"]==i and row["decision"]=="draft","case identity")
        plan=expected[i];fs=plan["fields"]
        require(type(row["fields"]) is list and len(row["fields"])==len(fs),"field census")
        marked={};narrative={};count=0
        for (k,t),x in zip(fs.items(),row["fields"]):
            require(type(x) is dict and set(x)=={"field","text"} and x["field"]==k and type(x["text"]) is str,"field identity")
            s=x["text"];require((s=="" if not t else bool(s.strip())) and len(s)<=max(400,5*len(t)),"marked field length")
            tokens=g.TOKEN.findall(s);require(tokens==g.TOKEN.findall(t) and not g.RESERVED.search(g.TOKEN.sub("",s)),"cohort marker contract")
            count+=len(tokens);marked[k]=g.TOKEN.sub(lambda m:plan["reverse"][m.group()],s)
            if s:narrative[k]=c.lang.field_screen(g.TOKEN.sub("",s))
        require(count==plan["count"],"marker count");marker_counts[i]=count
        original=w["arm"]["rows"][i]["draft"];texts=g.restore(original,ledger["cases"][i]["bindings"],marked)
        restored.append(dict(id=i,decision="draft",fields=[dict(field=k,text=t) for k,t in texts.items()]))
        statuses={x["status"] for x in narrative.values()}
        screens[i]=dict(status="wrong_language" if "wrong_language" in statuses else "review_needed" if "review_needed" in statuses else "zh_script_candidate",fields=narrative)
    rows=c.merge(w,{"cases":restored})
    return rows,screens,marker_counts
def decode(raw,w,ledger):
    obj=h.unique_json(raw);cs=obj["candidates"]
    require(type(cs) is list and len(cs)==1 and cs[0].get("finishReason")=="STOP","conversion finish")
    parts=cs[0]["content"]["parts"];require(type(parts) is list and len(parts)==1 and type(parts[0].get("text")) is str and not parts[0].get("thought"),"conversion parts")
    z=h.unique_json(parts[0]["text"]);rows,screens,counts=parse(z,w,ledger)
    return z,rows,screens,counts
def observe(w,d,ledger,request,run,head):
    raw=wire(w,ledger);z=plans(w,ledger)
    r=dict(version=VERSION,run_id=run,head_sha=head,writer_run=w["run_id"],baseline_conversion_run=d["run_id"],ledger_blob=g.LEDGER_PIN,guard_summary_blob=GUARD_SUMMARY_PIN,model=w["model"],payload=c.lang.recovery.fingerprint(raw),baseline_payload=c.lang.recovery.fingerprint(c.wire(w)),source_draft_hashes={i:p.digest(p.encoded(w["arm"]["rows"][i]["draft"])) for i in v.IDS},expected_marker_counts={i:z[i]["count"] for i in v.IDS},new_model_calls=1,new_writer_calls=0,robots_requests=0,page_requests=0,media_requests=0,status="response_held",usage={},marked=None,rows={},narrative_screen={},restored_screen={},marker_counts={},raw_body_archived=False,**h.FLAGS)
    try:
        resp=request(raw);r["response_sha256"]=p.digest(resp);r["usage"]=c.usage(resp)
        marked,rows,screens,counts=decode(resp,w,ledger)
        r.update(status="response_reviewed",marked=marked,rows=rows,narrative_screen=screens,restored_screen={i:c.lang.screen_row(x) for i,x in rows.items()},marker_counts=counts)
    except HTTPError as e:r["reason"]="http_"+str(e.code)
    except (URLError,OSError,TimeoutError):r["reason"]="transport_failure"
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):r["reason"]="guarded_conversion_contract_held"
    validate(r,w,d,ledger);return r
def validate(r,w,d,ledger):
    keys={"version","run_id","head_sha","writer_run","baseline_conversion_run","ledger_blob","guard_summary_blob","model","payload","baseline_payload","source_draft_hashes","expected_marker_counts","new_model_calls","new_writer_calls","robots_requests","page_requests","media_requests","status","usage","marked","rows","narrative_screen","restored_screen","marker_counts","raw_body_archived"}|set(h.FLAGS)
    require(keys<=set(r)<=keys|{"response_sha256","reason"},"review fields")
    require(r["version"]==VERSION and r["writer_run"]==w["run_id"] and r["baseline_conversion_run"]==d["run_id"] and r["run_id"] not in (w["run_id"],d["run_id"]) and r["ledger_blob"]==g.LEDGER_PIN and r["guard_summary_blob"]==GUARD_SUMMARY_PIN and r["model"]==w["model"],"lineage")
    require(r["payload"]==c.lang.recovery.fingerprint(wire(w,ledger)) and r["baseline_payload"]==c.lang.recovery.fingerprint(c.wire(w)) and r["payload"]!=r["baseline_payload"],"wire binding")
    require(r["source_draft_hashes"]=={i:p.digest(p.encoded(w["arm"]["rows"][i]["draft"])) for i in v.IDS} and r["expected_marker_counts"]=={i:x["count"] for i,x in plans(w,ledger).items()},"draft and marker binding")
    require(r["new_model_calls"]==1 and all(r[k]==0 for k in ("new_writer_calls","robots_requests","page_requests","media_requests")) and all(r[k] is False for k in set(h.FLAGS)|{"raw_body_archived"}),"scope")
    require(set(r["usage"])<=v.d.USAGE and all(type(x) is int and x>=0 for x in r["usage"].values()),"usage")
    if "response_sha256" in r:require(v.HASH.fullmatch(r["response_sha256"]),"response hash")
    if r["status"]=="response_reviewed":
        require("reason" not in r and "response_sha256" in r,"reviewed")
        rows,screen,counts=parse(r["marked"],w,ledger)
        require(r["rows"]==rows and r["narrative_screen"]==screen and r["marker_counts"]==counts and r["restored_screen"]=={i:c.lang.screen_row(x) for i,x in rows.items()},"exact restoration")
    else:
        require(r["status"]=="response_held" and r["marked"] is None and all(r[k]=={} for k in ("rows","narrative_screen","restored_screen","marker_counts")) and (r["reason"] in ("transport_failure","guarded_conversion_contract_held") or re.fullmatch(r"http_[1-5][0-9]{2}",r["reason"])),"held")
def summary(r,w,d):
    s={k:r[k] for k in ("version","run_id","head_sha","writer_run","baseline_conversion_run","ledger_blob","guard_summary_blob","model","payload","baseline_payload","expected_marker_counts","marker_counts","new_model_calls","new_writer_calls","robots_requests","page_requests","media_requests","status","usage","raw_body_archived")}
    s.update(narrative_screen={i:x["status"] for i,x in r["narrative_screen"].items()},restored_screen={i:x["status"] for i,x in r["restored_screen"].items()},prior_writer_usage=w["arm"]["usage"],prior_conversion_usage=d["usage"],writer_grants=0,publication_grants=0)
    if "reason" in r:s["reason"]=r["reason"]
    return s
def write(folder,r,w,d):
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r,w,d))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={n:{"bytes":len(x),"sha256":p.digest(x)} for n,x in docs.items()}))
    folder.mkdir(mode=0o700)
    for n,x in docs.items():(folder/n).write_bytes(x)
def verify(folder,w,d,ledger):
    m=h.unique_json((folder/"manifest.json").read_bytes());require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])=={"review.json","summary.json"},"manifest")
    docs={}
    for n in m["files"]:
        x=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(x),"sha256":p.digest(x)},"manifest hash");docs[n]=h.unique_json(x)
    r=docs["review.json"];validate(r,w,d,ledger)
    require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and docs["summary.json"]==summary(r,w,d),"manifest binding");return r
def main():
    ap=argparse.ArgumentParser()
    for k in KEYS:ap.add_argument("--"+k,type=Path,required=True)
    for k in ("reservation","output"):ap.add_argument("--"+k,type=Path)
    ap.add_argument("--preflight",action="store_true");z=ap.parse_args()
    w,d,ledger=freeze(*(getattr(z,k.replace("-","_")) for k in KEYS));raw=wire(w,ledger)
    if z.preflight:
        print(json.dumps(dict(payload=c.lang.recovery.fingerprint(raw),baseline_payload=c.lang.recovery.fingerprint(c.wire(w)),marker_counts={i:x["count"] for i,x in plans(w,ledger).items()},max_new_calls=1,source_requests=0),sort_keys=True));return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(w,d,ledger,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    write(z.output,r,w,d);verify(z.output,w,d,ledger);print(json.dumps(summary(r,w,d),sort_keys=True))
if __name__=="__main__":main()
