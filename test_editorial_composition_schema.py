"""V60.30c provider JSON schema experiment. Preserve V60.30b cohort and acceptance."""
import argparse,json,os,re
from pathlib import Path
import test_editorial_composition_diagnostic as d
w=d.w
h=d.h
p=d.p
require=d.require
VERSION="60.30c"
PINS30B={"run-id.txt":"e589b50c17488c067ae135325e2ab8c37705903e","summary.json":"252d5c5f8cf10a2f252598a49047d9a329324f65","manifest.json":"d50d6c0ad41d491edb6d17fbe5df8c4ef8b6fe4f","drafts.json":"db480751b4cabefb4d806cbea3fa2a921d0e1179"}
# Small provider-side schema; no conditional union, content-length requirement, or imposed number of sections.
# Strict draft-vs-hold, source refs, uniqueness, length and copy checks remain local.
TEXT={"type":"string"}
REFS={"type":"array","items":{"type":"integer"}}
BLOCK={"type":"object","properties":{"text":TEXT,"refs":REFS},"required":["text","refs"],"additionalProperties":False}
SECTION={"type":"object","properties":{"heading":TEXT,"text":TEXT,"refs":REFS},"required":["heading","text","refs"],"additionalProperties":False}
SCHEMA={"type":"object","properties":{"drafts":{"type":"array","items":{
    "type":"object","properties":{"id":{"type":"string","enum":list(h.IDS)},"decision":{"type":"string","enum":["draft","hold"]},"headline":BLOCK,"lead":BLOCK,"sections":{"type":"array","items":SECTION},"reason":TEXT},
    "required":["id","decision"],"additionalProperties":False}}},"required":["drafts"],"additionalProperties":False}
SCHEMA_SHA=p.digest(p.encoded(SCHEMA))
TYPES={"object","array","string","integer","number","boolean","null"}
def freeze(*args):
    cases,prior=d.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==v for k,v in PINS30B.items()),"V60.30b pins")
    r=d.verify(folder,cases,prior)
    require(r["run_id"]=="52912418639" and r["head_sha"]=="4ce6b37029430562b31d4ddc07c60e8672216bdd" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n","prior identity")
    require(r["replay_status"]=="exact_payload" and r["payload_sha256"]==d.PAYLOAD_SHA and r["diagnostics"]["stage"]=="inner_schema" and r["diagnostics"]["finish_reason"]=="STOP" and r["model_status"]=="held","prior result")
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
def kind(x):return {dict:"object",list:"array",str:"string",int:"integer",float:"number",bool:"boolean",type(None):"null"}[type(x)]
def root_shape(raw):
    # No unrestricted strings, JSON property names or text ever leave this function.
    try:
        env=h.unique_json(raw);c=env["candidates"]
        if type(c) is not list or len(c)!=1:return None
        parts=c[0]["content"]["parts"]
        if type(parts) is not list or len(parts)!=1 or type(parts[0].get("text")) is not str:return None
        obj=h.unique_json(parts[0]["text"])
        out={"root_type":kind(obj)}
        if type(obj) is dict:
            out.update(root_key_count=len(obj),drafts_key_present="drafts" in obj)
            if "drafts" in obj:
                x=obj["drafts"];out["drafts_type"]=kind(x)
                if type(x) is list:out["drafts_count"]=len(x)
        elif type(obj) is list:out["root_array_count"]=len(obj)
        return out
    except (ValueError,p.net.Hold,KeyError,TypeError,AttributeError,IndexError,RecursionError):return None
def observe(cases,prior,get,request,run,head):
    meta={}
    def schema_request(base):
        wire=transform(base);meta.update(wire_payload_sha256=p.digest(wire),wire_payload_bytes=len(wire))
        response=request(wire)
        s=root_shape(response)
        if s is not None:meta["root_shape"]=s
        return response
    r=d.observe(cases,prior,get,schema_request,run,head)
    r.update(version=VERSION,prior_diagnostic_blob=PINS30B["drafts.json"],schema_sha256=SCHEMA_SHA,**meta)
    validate(r,cases,prior);return r
def validate_shape(s):
    require(type(s) is dict and set(s)<={"root_type","root_key_count","drafts_key_present","drafts_type","drafts_count","root_array_count"} and s["root_type"] in TYPES,"root shape")
    for k in ("root_key_count","drafts_count","root_array_count"):
        if k in s:require(type(s[k]) is int and 0<=s[k]<=300000,"shape counts")
    if s["root_type"]=="object":
        require("root_key_count" in s and type(s.get("drafts_key_present")) is bool and "root_array_count" not in s,"object shape")
        if s["drafts_key_present"]:require(s.get("drafts_type") in TYPES and (("drafts_count" in s)==(s["drafts_type"]=="array")),"drafts type")
        else:require("drafts_type" not in s and "drafts_count" not in s,"missing key")
    elif s["root_type"]=="array":require(set(s)=={"root_type","root_array_count"},"array shape")
    else:require(set(s)=={"root_type"},"scalar shape")
def validate(r,cases,prior):
    require(r["version"]==VERSION and r["prior_diagnostic_blob"]==PINS30B["drafts.json"] and r["schema_sha256"]==SCHEMA_SHA,"schema binding")
    extra={"prior_diagnostic_blob","schema_sha256","wire_payload_bytes","wire_payload_sha256","root_shape"}
    base={k:v for k,v in r.items() if k not in extra};base["version"]=d.VERSION
    d.validate(base,cases,prior)
    if r["model_calls"]:
        require(re.fullmatch("[a-f0-9]{64}",r["wire_payload_sha256"]) and r["wire_payload_sha256"]!=r["payload_sha256"] and r["wire_payload_bytes"]==r["payload_bytes"]+schema_delta() and r["wire_payload_bytes"]<=100000,"wire binding")
        if "root_shape" in r:validate_shape(r["root_shape"]);require("response_sha256" in r,"shape binding")
        if r.get("diagnostics",{}).get("stage") in {"inner_schema","item_shape","foreign_id","duplicate_id","usage_shape","decoder_hold","accepted"}:require("root_shape" in r,"parsed shape")
    else:require(not ({"wire_payload_bytes","wire_payload_sha256","root_shape"}&set(r)),"no wire request")
def summary(r):
    s=d.summary(r);s.update(prior_diagnostic_blob=r["prior_diagnostic_blob"],schema_sha256=r["schema_sha256"])
    for k in ("wire_payload_bytes","wire_payload_sha256","root_shape"):
        if k in r:s[k]=r[k]
    return s
def verify(folder,cases,prior):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"drafts.json").read_bytes())
    for n in ("drafts.json","summary.json"):
        b=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases,prior);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser();keys=("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30","actual30b")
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
