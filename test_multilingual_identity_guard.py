"""V60.36b offline identity-span contract. No model, network or publishing.
An explicit occurrence ledger must be supplied by a trusted binding step.
The guard does not discover names, infer aliases, or decide semantic truth.
"""
import argparse,copy,json,re,unicodedata
from pathlib import Path
import test_multilingual_accuracy_baseline as b
import test_multilingual_accuracy_audit as a
c,p,q,h,require=b.c,b.p,b.q,b.h,b.require
VERSION="60.36b"
LEDGER_PIN="b8a135a55dc66ea3050df8155ffde21a7ad35590"
ROLES={"publisher","artist","work","event"}
PREFIX="__DBID_"
TOKEN=re.compile(r"__DBID_[0-9]{4}__")
# Any marker-like reserved text after substitution is a contract failure.
RESERVED=re.compile(r"DBID",re.I)
AUDIT_PINS={"run-id.txt":"310f8828b9a5eb41a07ef3fa9fd3fc9d0d373e9c","summary.json":"9a585977d41f64651ea8cf245904dd8c8a83e8de","manifest.json":"e6cb97fd092f682cecf049d00243c8f663e874d2","review.json":"05d66fd31cc4c99ac01ac3e7737f08a080483c3b"}
def digest(s):return p.digest(s.encode())
def clean_name(s):
    return type(s) is str and 0<len(s)<=150 and s.strip()==s and not RESERVED.search(s) and not any(unicodedata.category(ch).startswith("C") for ch in s)
def fields(d):return dict(c.text_fields(d))
def occurrence(text,start,end,span):
    require(type(start) is int and type(end) is int and 0<=start<end<=len(text) and text[start:end]==span,"exact bound occurrence")
def plan(d,bindings):
    """Return field payload and immutable restoration table, no substring search."""
    fs=fields(d)
    require(d["decision"]=="draft" and type(bindings) is list and 0<len(bindings)<1000 and all(not RESERVED.search(t) for t in fs.values()),"guard input")
    by={k:[] for k in fs};seen=set()
    for x in bindings:
        require(type(x) is dict and set(x)=={"id","field","role","start","end","span","canonical","basis","evidence"},"binding shape")
        require(type(x["id"]) is str and x["id"] not in seen and x["field"] in fs and x["role"] in ROLES and clean_name(x["span"]) and clean_name(x["canonical"]),"binding identity")
        require(x["basis"] in ("publisher_metadata","source_native","source_native_short_form") and (x["basis"]=="publisher_metadata")==(x["role"]=="publisher"),"binding basis")
        require(type(x["evidence"]) is list and all(type(n) is int and n>0 for n in x["evidence"]) and len(set(x["evidence"]))==len(x["evidence"]) and (bool(x["evidence"]) or x["basis"]=="publisher_metadata"),"binding evidence")
        occurrence(fs[x["field"]],x["start"],x["end"],x["span"])
        by[x["field"]].append(x);seen.add(x["id"])
    masked={};table={};idx=0
    for f,t in fs.items():
        out=[];pos=0;rows=[]
        for x in sorted(by[f],key=lambda x:x["start"]):
            require(x["start"]>=pos,"ambiguous overlapping span")
            idx+=1;token=f"{PREFIX}{idx:04d}__";out.extend([t[pos:x["start"]],token]);pos=x["end"]
            rows.append(dict(token=token,canonical=x["canonical"],id=x["id"],role=x["role"]))
        out.append(t[pos:]);masked[f]="".join(out);table[f]=rows
    return dict(draft_sha256=p.digest(p.encoded(d)),fields=masked,table=table)
def restore(d,bindings,translated):
    """Fail closed for missing, repeated, swapped, unknown or malformed tokens.
    No partial restore; only exact token positions are replaced.
    """
    z=plan(d,bindings)
    require(type(translated) is dict and list(translated)==list(z["fields"]),"field census/order")
    out={}
    for f,t in translated.items():
        orig=z["fields"][f];rows=z["table"][f]
        require(type(t) is str and bool(t.strip())==bool(orig.strip()) and len(t)<=max(400,5*len(orig)),"field content")
        require(TOKEN.findall(t)==[r["token"] for r in rows] and not RESERVED.search(TOKEN.sub("",t)),"token census/order")
        # One exact restoration per matched token, no global name replacement.
        names={r["token"]:r["canonical"] for r in rows}
        out[f]=TOKEN.sub(lambda m:names[m.group()],t)
        require(not RESERVED.search(out[f]),"reserved text")
    return out
def replace_fields(d,texts):
    row=copy.deepcopy(d)
    require(list(texts)==list(fields(d)),"field order")
    for k in ("headline","lead"):row[k]["text"]=texts[k]
    for i,s in enumerate(row["sections"],1):s["heading"]=texts[f"section_{i}_heading"];s["text"]=texts[f"section_{i}_text"]
    require(c.skeleton(row)==c.skeleton(d),"non-text mutation")
    return row
def replay(d,translated,bindings,observed):
    """Oracle replay for the two fixed samples only, using paired explicit spans.
    Not model output, not a measurement of real token compliance.
    """
    z=plan(d,bindings);fs=fields(translated)
    require(list(fs)==list(z["fields"]) and c.skeleton(d)==c.skeleton(translated),"paired structure")
    require(type(observed) is list and len(observed)==len(bindings),"paired span census")
    ids={x["id"]:x for x in bindings};by={k:[] for k in fs};seen=set()
    for x in observed:
        require(set(x)=={"id","field","start","end","span"} and x["id"] in ids and x["id"] not in seen and x["field"]==ids[x["id"]]["field"],"paired role/field")
        occurrence(fs[x["field"]],x["start"],x["end"],x["span"])
        by[x["field"]].append(x);seen.add(x["id"])
    masked={}
    for f,t in fs.items():
        table=z["table"][f];rows=sorted(by[f],key=lambda x:x["start"])
        require([x["id"] for x in rows]==[x["id"] for x in table],"paired order")
        out=[];pos=0
        for x,r in zip(rows,table):
            require(x["start"]>=pos,"overlapping paired spans")
            out.extend([t[pos:x["start"]],r["token"]]);pos=x["end"]
        out.append(t[pos:]);masked[f]="".join(out)
    restored=restore(d,bindings,masked)
    return replace_fields(translated,restored),masked
def fault_trials(d,bindings,marked):
    z=plan(d,bindings);counts={"missing":0,"duplicate":0,"cross_field":0,"swap":0}
    def held(kind,trial):
        try:restore(d,bindings,trial)
        except q.net.Hold:counts[kind]+=1;return
        raise AssertionError("fault not held: "+kind)
    for f,rows in z["table"].items():
        target=next(k for k,t in marked.items() if k!=f and t.strip())
        for r in rows:
            token=r["token"]
            x=dict(marked);x[f]=x[f].replace(token,"",1);held("missing",x)
            x=dict(marked);x[f]+=token;held("duplicate",x)
            x=dict(marked);x[f]=x[f].replace(token,"",1);x[target]+=token;held("cross_field",x)
        for r,t in zip(rows,rows[1:]):
            x=dict(marked);mapping={r["token"]:t["token"],t["token"]:r["token"]}
            x[f]=TOKEN.sub(lambda m:mapping.get(m.group(),m.group()),x[f]);held("swap",x)
    return counts
def verify_ledger(ledger,cases,writer,converted,manual):
    require(ledger["version"]==VERSION and ledger["baseline_blob"]==b.MAP_PIN and ledger["conversion_review_blob"]==b.CONVERSION_PINS["review.json"] and set(ledger["cases"])==set(b.v.IDS),"ledger lineage")
    results={}
    for case,_,_ in cases:
        i=case["id"];w=writer["arm"]["rows"][i]["draft"];d=converted["rows"][i]["draft"];z=ledger["cases"][i]
        require(z["writer_sha256"]==p.digest(p.encoded(w)) and z["draft_sha256"]==p.digest(p.encoded(d)),"ledger exact draft")
        identities={x["id"]:x for x in manual["cases"][i]["identities"]}
        n=next(x["block_count"] for x in writer["cases"] if x["id"]==i)
        seen=set();seen_short=0;status_counts={}
        observed={x["id"]:x for x in z["observed"]};require(len(observed)==len(z["observed"]),"paired ids")
        for x in z["bindings"]:
            key=x["id"].split(":")
            require(len(key)==3 and key[0] in identities and key[1]==x["field"] and key[2] in ("1","2"),"manual identity binding")
            ref=identities[key[0]]
            require(x["role"]==ref["role"] and x["field"] in ref["fields"] and x["evidence"]==ref["evidence"],"source role/evidence")
            b.check_blocks(x["evidence"],n)
            if x["basis"]=="publisher_metadata":
                require(x["span"] in case["publisher_names"] and x["canonical"] in case["publisher_names"],"canonical publisher metadata")
            elif x["basis"]=="source_native_short_form":
                # Explicit reviewer-bound short-form of same identity; cannot infer a new alias.
                require(key[2]=="2" and x["span"]==x["canonical"] and x["span"] in ref["native_or_verified"] and observed[x["id"]]["span"] in ref["converted"],"short form")
                seen_short+=1
            else:
                require(key[2]=="1" and x["span"]==x["canonical"]==ref["native_or_verified"],"source-native identity")
            if key[2]=="1":
                require(observed[x["id"]]["span"]==ref["converted"],"converted identity occurrence")
                seen.add((key[0],x["field"]))
            old=observed[x["id"]]["span"];k="unchanged" if old==x["canonical"] else "publisher_mismatch" if x["role"]=="publisher" else "source_native_restored"
            status_counts[k]=status_counts.get(k,0)+1
        require(seen=={(r["id"],f) for r in identities.values() for f in r["fields"]},"manual occurrence census")
        out,masked=replay(w,d,z["bindings"],z["observed"])
        # Independent exact roundtrip of mask/restoration on source itself.
        srcplan=plan(w,z["bindings"]);restore(w,z["bindings"],srcplan["fields"])
        results[i]=dict(occurrences=len(z["bindings"]),short_forms=seen_short,status_counts=status_counts,oracle_restored_candidate_sha256=p.digest(p.encoded(out)),marked_source_sha256=p.digest(p.encoded(srcplan["fields"])),oracle_marked_target_sha256=p.digest(p.encoded(masked)),structure_preserved=True,fault_trials_held=fault_trials(w,z["bindings"],masked),publication_grants=0)
    return dict(version=VERSION,cases=results,manual_binding=True,oracle_replay=True,live_model_compliance_tested=False,unbound_identity_detection=False,semantic_truth_verified=False,model_calls=0,source_requests=0,publication_grants=0)
def main():
    ap=argparse.ArgumentParser()
    keys=a.KEYS+("visible","claim-map","audit","ledger")
    for k in keys:ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--output",type=Path);z=ap.parse_args()
    args=[getattr(z,k.replace("-","_")) for k in keys]
    cases,w,d,visible,m=b.freeze(*args[:-2]);b.verify(cases,w,d,visible,m)
    audit=args[-2];require(all(q.blob((audit/n).read_bytes())==sha for n,sha in AUDIT_PINS.items()),"audit pins")
    a.verify(audit,cases,w,d)
    require(q.blob(args[-1].read_bytes())==LEDGER_PIN,"sealed occurrence ledger")
    ledger=h.unique_json(args[-1].read_bytes());result=verify_ledger(ledger,cases,w,d,m)
    result["ledger_blob"]=q.blob(args[-1].read_bytes())
    if z.output:
        require(not z.output.exists(),"output exists");z.output.write_bytes(p.encoded(result))
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
