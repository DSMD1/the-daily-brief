"""V60.36 offline claim-map verifier. No model call, acquisition or publishing."""
import argparse,collections,json,re
from pathlib import Path
import test_multilingual_writer_conversion as c
v,p,q,h,require=c.v,c.p,c.q,c.h,c.require
VERSION="60.36"
CONVERSION_RUN="53282970430"
CONVERSION_HEAD="3a5a30260908150aa0f704260f688df0f5ea1206"
CONVERSION_PINS={"run-id.txt":"dcbab4254c111ba242d612e5411fb39a10271843","summary.json":"9342115bec6fddab8e04100fd9d8471a323b9a52","manifest.json":"47e3c956f5170db59598ece38cbad26e35298790","review.json":"5a36fbd8b659dafffda876fd8f00856133083d24"}
VISIBLE_PIN="969be552595497568760264a0e9c42772c17ecd6"
MAP_PIN="dc67f27c439bc9a9debdf91c30fdd748287509b8"
SOURCE_STATES={"supported","partial","unsupported"}
IDENTITY_STATES={"exact","alias_unverified_here","identity_regression"}
def freeze(*paths):
    cases,writer=c.freeze(*paths[:-3]);conversion,visible,claim_map=paths[-3:]
    require(all(q.blob((conversion/n).read_bytes())==sha for n,sha in CONVERSION_PINS.items()),"conversion pins")
    r=c.verify(conversion,writer)
    require(r["run_id"]==CONVERSION_RUN and r["head_sha"]==CONVERSION_HEAD and (conversion/"run-id.txt").read_text()==CONVERSION_RUN+"\n" and r["status"]=="response_reviewed" and all(x["status"]=="zh_script_candidate" for x in r["screen"].values()),"conversion lineage")
    require(q.blob(visible.read_bytes())==VISIBLE_PIN and q.blob(claim_map.read_bytes())==MAP_PIN,"manual evidence pins")
    return cases,writer,r,h.unique_json(visible.read_bytes()),h.unique_json(claim_map.read_bytes())
def field_refs(d,field):
    if field in ("headline","lead"):return d[field]["refs"]
    m=re.fullmatch(r"section_([1-9][0-9]*)_text",field)
    require(m is not None and int(m.group(1))<=len(d["sections"]),"field identity")
    return d["sections"][int(m.group(1))-1]["refs"]
def coverage(required,provided):
    if not required:return "no_support_identified"
    n=len(set(required)&set(provided))
    return "all_required" if n==len(required) else "some_required" if n else "none_required"
def verify_visible(cases,writer,visible):
    require(set(visible)==set(v.IDS),"visible census")
    census={}
    for (case,_,inspection),row in zip(cases,writer["cases"]):
        i=case["id"];expected=v.expected_hashes(case,inspection);observed=visible[i]
        require(type(observed) is list and len(observed)==len(expected) and [v0["observed_sha256"] for v0 in observed]==expected==row["block_hashes"],"visible exact body")
        require(all(set(x)=={"block","web_line","match","observed_sha256"} and type(x["block"]) is int and x["block"]==j and type(x["web_line"]) is int and x["web_line"]>0 and x["match"] is True for j,x in enumerate(observed,1)),"visible row")
        lines=[x["web_line"] for x in observed];require(lines==sorted(set(lines)),"visible order")
        census[i]=len(expected)
    return census
def check_blocks(xs,n):
    require(type(xs) is list and len(xs)==len(set(xs)) and all(type(x) is int and 1<=x<=n for x in xs),"block references")
def verify(cases,writer,converted,visible,m):
    census=verify_visible(cases,writer,visible)
    require(m["version"]==VERSION and m["writer_run"]==writer["run_id"] and m["conversion_run"]==converted["run_id"] and m["conversion_review_blob"]==CONVERSION_PINS["review.json"] and m["visible_blocks_blob"]==VISIBLE_PIN and set(m["cases"])==set(v.IDS),"map identity")
    out={}
    for i in v.IDS:
        d=converted["rows"][i]["draft"];w=writer["arm"]["rows"][i]["draft"];z=m["cases"][i];n=census[i]
        require(z["draft_sha256"]==p.digest(p.encoded(d)) and z["writer_sha256"]==p.digest(p.encoded(w)) and c.skeleton(d)==c.skeleton(w),"draft binding")
        fields=dict(c.text_fields(d));cs=collections.Counter();rs=collections.Counter();ids=collections.Counter();details=[]
        for j,x in enumerate(z["claims"],1):
            require(x["id"]==f"{i}-C{j:02d}" and x["source_status"] in SOURCE_STATES and x["origin"]=="writer","claim identity")
            require(bool(x["claim"].strip()) and bool(x["note"].strip()),"reason")
            check_blocks(x["required"],n);check_blocks(x["related"],n)
            require(not set(x["required"])&set(x["related"]) and bool(x["required"])==(x["source_status"]!="unsupported"),"required support")
            refs=field_refs(d,x["field"]);check_blocks(refs,n);state=coverage(x["required"],refs)
            cs[x["source_status"]]+=1;rs[state]+=1;details.append({"id":x["id"],"field":x["field"],"source_status":x["source_status"],"reference_coverage":state,"cited":refs,"required":x["required"],"missing":[k for k in x["required"] if k not in refs]})
        for j,x in enumerate(z["identities"],1):
            require(x["id"]==f"{i}-I{j:02d}" and x["status"] in IDENTITY_STATES and x["role"] in ("artist","work","publisher","event"),"identity row")
            require(type(x["fields"]) is list and bool(x["fields"]) and len(x["fields"])==len(set(x["fields"])) and all(f in fields and x["converted"] in fields[f] for f in x["fields"]),"identity occurrence")
            check_blocks(x["evidence"],n);require(bool(x["evidence"]) and bool(x["native_or_verified"].strip()),"identity basis")
            require((x["converted"]==x["native_or_verified"])==(x["status"]=="exact"),"identity status")
            ids[x["status"]]+=1
        # Complete text-field coverage means every substantive text block has a
        # manual claim, not proof the reviewer enumerated every atomic claim.
        require(set(x["field"] for x in z["claims"])=={"headline","lead"}|{f"section_{j}_text" for j in range(1,len(d["sections"])+1)},"claim field census")
        out[i]={"visible_matched_blocks":n,"claim_groups":len(z["claims"]),"source_status":dict(cs),"reference_coverage":dict(rs),"identity_observations":dict(ids),"claims":details}
    return {"version":VERSION,"cases":out,"manual_semantic_labels":True,"automatic_semantic_proof":False,"model_calls":0,"publication_grants":0}
def main():
    a=argparse.ArgumentParser()
    keys=("plan","original","parent","review","prior","recovery-plan","comparison","assessment","language-plan","writer","conversion-plan","conversion","visible","claim-map")
    for k in keys:a.add_argument("--"+k,type=Path,required=True)
    a.add_argument("--output",type=Path);z=a.parse_args();args=[getattr(z,k.replace("-","_")) for k in keys];r=verify(*freeze(*args))
    if z.output:
        require(not z.output.exists(),"output exists");z.output.write_bytes(p.encoded(r))
    print(json.dumps({i:{k:x for k,x in row.items() if k!="claims"} for i,row in r["cases"].items()},sort_keys=True))
if __name__=="__main__":main()
