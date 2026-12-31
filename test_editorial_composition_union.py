"""V60.30d provider draft/hold union aligned to unchanged local contract."""
import argparse,json,os,re
from pathlib import Path
import test_editorial_composition_schema as c
import test_editorial_composition_diagnostic as d
w=d.w
h=d.h
p=d.p
require=d.require
VERSION="60.30d"
PINS30C={"run-id.txt":"b2d20775b82d0a6fadcec6f8cba168b9badf6fe2","summary.json":"a9189d793fa990de13348aa24f5e8eb3f47da920","manifest.json":"d444326671a85618765895e8470545aa843a24e7","drafts.json":"b71bff4bdde468a1f987a940f3410b04f416f841"}
# Standalone anyOf, no sibling type. Disjoint decision enums and self-contained objects.
# Structural requirements equal V60.30 local draft/hold contract; semantic/length/ref checks remain local.
ID={"type":"string","enum":list(h.IDS)}
DRAFT={"type":"object","properties":{"id":ID,"decision":{"type":"string","enum":["draft"]},"headline":c.BLOCK,"lead":c.BLOCK,"sections":{"type":"array","items":c.SECTION}},"required":["id","decision","headline","lead","sections"],"additionalProperties":False}
HOLD={"type":"object","properties":{"id":ID,"decision":{"type":"string","enum":["hold"]},"reason":c.TEXT},"required":["id","decision","reason"],"additionalProperties":False}
SCHEMA={"type":"object","properties":{"drafts":{"type":"array","items":{"anyOf":[DRAFT,HOLD]}}},"required":["drafts"],"additionalProperties":False}
SCHEMA_SHA=p.digest(p.encoded(SCHEMA))
KNOWN_FIELDS={"id","decision","headline","lead","sections","reason"}
TYPES=c.TYPES
def freeze(*args):
    cases,prior=c.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==v for k,v in PINS30C.items()),"V60.30c pins")
    r=c.verify(folder,cases,prior)
    require(r["run_id"]=="52913934669" and r["head_sha"]=="a950c08bf8effb9c90e3c69afdbe6ec204e42985" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n","prior identity")
    require(r["replay_status"]=="exact_payload" and r["payload_sha256"]==d.PAYLOAD_SHA and r["diagnostics"]["stage"]=="accepted" and r["root_shape"]=={"root_type":"object","root_key_count":1,"drafts_key_present":True,"drafts_type":"array","drafts_count":4} and r["model_status"]=="response_reviewed","prior root result")
    require(r["diagnostics"]["row_reasons"]=={"B01":"invalid_fields","H01":"accepted","H02":"invalid_fields","H03":"invalid_fields"} and all(x["draft_status"]!="research_draft_candidate" for x in r["cases"]),"prior row result")
    return cases,prior
def transform(raw):
    require(len(raw)==d.PAYLOAD_BYTES and p.digest(raw)==d.PAYLOAD_SHA,"exact base payload")
    obj=h.unique_json(raw)
    require(type(obj) is dict and set(obj)=={"contents","generationConfig"} and obj["generationConfig"]=={"responseMimeType":"application/json","maxOutputTokens":6144,"temperature":0.2} and p.encoded(obj)==raw,"canonical base")
    obj["generationConfig"]["responseJsonSchema"]=SCHEMA
    wire=p.encoded(obj);require(len(wire)<=100000,"wire cap")
    # Prove only responseJsonSchema changed, not prompt/content or generation caps.
    del obj["generationConfig"]["responseJsonSchema"];require(p.encoded(obj)==raw,"only schema")
    return wire
def schema_delta():
    a={"generationConfig":{"responseMimeType":"application/json","maxOutputTokens":6144,"temperature":0.2},"contents":[]}
    before=len(p.encoded(a));a["generationConfig"]["responseJsonSchema"]=SCHEMA
    return len(p.encoded(a))-before
def row_shapes(raw):
    # Record only fixed known field types, counts, and enumerated decisions/IDs. No arbitrary keys or content.
    try:
        env=h.unique_json(raw);cs=env["candidates"]
        if type(cs) is not list or len(cs)!=1:return None
        parts=cs[0]["content"]["parts"]
        if type(parts) is not list or len(parts)!=1 or type(parts[0].get("text")) is not str:return None
        obj=h.unique_json(parts[0]["text"])
        if type(obj) is not dict or type(obj.get("drafts")) is not list:return None
        rows=obj["drafts"];out=[]
        for x in rows[:8]:
            row={"item_type":c.kind(x)}
            if type(x) is dict:
                row.update(key_count=len(x),known_field_types={k:c.kind(x[k]) for k in sorted(KNOWN_FIELDS & set(x))},unknown_key_count=len(set(x)-KNOWN_FIELDS))
                i=x.get("id");v=x.get("decision")
                row["id"]=i if type(i) is str and i in h.IDS else "missing" if "id" not in x else "other_or_unknown"
                row["decision"]=v if type(v) is str and v in {"draft","hold"} else "missing" if "decision" not in x else "other_or_unknown"
            out.append(row)
        return {"item_count":len(rows),"truncated":len(rows)>8,"items":out}
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):return None
def validate_rows(r):
    require(type(r) is dict and set(r)=={"item_count","truncated","items"} and type(r["item_count"]) is int and 0<=r["item_count"]<=300000 and type(r["truncated"]) is bool and r["truncated"]==(r["item_count"]>8) and type(r["items"]) is list and len(r["items"])==min(r["item_count"],8),"row shape census")
    for x in r["items"]:
        require(type(x) is dict and x["item_type"] in TYPES,"row shape item")
        if x["item_type"]!="object":require(set(x)=={"item_type"},"scalar item");continue
        require(set(x)=={"item_type","key_count","known_field_types","unknown_key_count","id","decision"} and type(x["known_field_types"]) is dict and set(x["known_field_types"])<=KNOWN_FIELDS and all(v in TYPES for v in x["known_field_types"].values()),"known fields")
        require(type(x["key_count"]) is int and type(x["unknown_key_count"]) is int and 0<=x["unknown_key_count"]<=x["key_count"]<=300000 and x["key_count"]==len(x["known_field_types"])+x["unknown_key_count"],"key census")
        require(x["id"] in set(h.IDS)|{"missing","other_or_unknown"} and x["decision"] in {"draft","hold","missing","other_or_unknown"},"enum")
        for k in ("id","decision"):
            require((x[k]=="missing")== (k not in x["known_field_types"]),"presence")
def observe(cases,prior,get,request,run,head):
    meta={}
    def schema_request(base):
        wire=transform(base);meta.update(wire_payload_sha256=p.digest(wire),wire_payload_bytes=len(wire))
        response=request(wire)
        s=c.root_shape(response)
        if s is not None:meta["root_shape"]=s
        rows=row_shapes(response)
        if rows is not None:meta["row_shapes"]=rows
        return response
    r=d.observe(cases,prior,get,schema_request,run,head)
    r.update(version=VERSION,prior_schema_blob=PINS30C["drafts.json"],schema_sha256=SCHEMA_SHA,**meta)
    validate(r,cases,prior);return r
def validate(r,cases,prior):
    require(r["version"]==VERSION and r["prior_schema_blob"]==PINS30C["drafts.json"] and r["schema_sha256"]==SCHEMA_SHA,"schema binding")
    extra={"prior_schema_blob","schema_sha256","wire_payload_bytes","wire_payload_sha256","root_shape","row_shapes"}
    base={k:v for k,v in r.items() if k not in extra};base["version"]=d.VERSION
    d.validate(base,cases,prior)
    if r["model_calls"]:
        require(re.fullmatch("[a-f0-9]{64}",r["wire_payload_sha256"]) and r["wire_payload_sha256"]!=r["payload_sha256"] and r["wire_payload_bytes"]==r["payload_bytes"]+schema_delta() and r["wire_payload_bytes"]<=100000,"wire binding")
        if "root_shape" in r:c.validate_shape(r["root_shape"]);require("response_sha256" in r,"shape binding")
        if r.get("diagnostics",{}).get("stage") in {"inner_schema","item_shape","foreign_id","duplicate_id","usage_shape","decoder_hold","accepted"}:require("root_shape" in r,"parsed shape")
        if "row_shapes" in r:
            validate_rows(r["row_shapes"]);require(r.get("root_shape",{}).get("drafts_type")=="array" and r["root_shape"]["drafts_count"]==r["row_shapes"]["item_count"],"row shape binding")
        if r.get("root_shape",{}).get("drafts_type")=="array":require("row_shapes" in r,"parsed rows")
    else:require(not ({"wire_payload_bytes","wire_payload_sha256","root_shape","row_shapes"}&set(r)),"no wire request")
def summary(r):
    s=d.summary(r);s.update(prior_schema_blob=r["prior_schema_blob"],schema_sha256=r["schema_sha256"])
    for k in ("wire_payload_bytes","wire_payload_sha256","root_shape","row_shapes"):
        if k in r:s[k]=r[k]
    return s
def verify(folder,cases,prior):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"drafts.json").read_bytes())
    for n in ("drafts.json","summary.json"):
        b=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases,prior);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser();keys=("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30","actual30b","actual30c")
    for k in keys+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args()
    cases,prior=freeze(*(getattr(z,k) for k in keys))
    if z.preflight:print("4 sealed originals; exact prior base payload plus pinned JSON schema, up to 1 Gemini call");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"model key")
    os.umask(0o077);r=observe(cases,prior,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for k,b in docs.items():(z.output/k).write_bytes(b)
    verify(z.output,cases,prior);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
