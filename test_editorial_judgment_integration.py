"""V60.22 offline diagnostic and advisory seam; no live request or authorization."""
import argparse
import base64
import json
from pathlib import Path
import test_editorial_judgment_evaluation as prior

VERSION = "60.22"
PINS = {
    "review.json": "2db9076caec48387d8fba608649068a2dd86c1b7",
    "summary.json": "6d33109186d326c59d93e3005bfadb66ee914067",
    "manifest.json": "f8d9893d459f949ce535323379bb8fb6c39e1aa1",
    "run-id.txt": "5902366f1b3544defd96217fc7f677bc467c41dc",
    "desk-adjudication.json": "b1447f5b1a29276e8b91ad0bb9cf73034c817659",
    "editorial-reference.json": "6f3643700bb4e18ab21d69383daecb946347cbdb",
}
RUN = "52774514262"
HEAD = "a1773dfa8051dde9c227443987c2e8ed00433572"
PAYLOAD = "ddbeb0726c2e92af07a91b2062f164c6f28db18f32c218e98c638dfe9ac164a8"
RAW = "c21d1fc2d45e3ea39510a658ee293d95cc0420ca67fa0f9049a2baf7f78ff09a"
FIELDS = {"id","role","time","scope","importance","reader_value","limitation","quote"}
FLAGS = dict(source_ready=False, evidence_authorized=False, importance_verified=False,
             event_identity_verified=False, independent_origin_verified=False,
             writer_authorized=False, rank_authorized=False, publication_authorized=False,
             registry_adopted=False)
require = prior.require


def unique_json(raw):
    def pairs(items):
        out = {}
        for k,v in items:
            require(k not in out,"duplicate JSON key")
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=pairs)


def unpack(raw):
    d = unique_json(raw)
    c = d["candidates"]
    require(type(c) is list and len(c)==1 and c[0].get("finishReason")=="STOP","provider incomplete")
    parts = c[0]["content"]["parts"]
    require(type(parts) is list and len(parts)==1 and isinstance(parts[0].get("text"),str),"provider parts")
    return unique_json(parts[0]["text"])


def diagnose(obj, rows, cap):
    require(cap in (120,240),"unapproved offline cap")
    require(type(obj) is dict and set(obj)=={"reviews"} and type(obj["reviews"]) is list,"schema")
    by = {r["id"]:r for r in rows}
    require(len(by)==len(rows),"duplicate input")
    result = {}
    for x in obj["reviews"]:
        require(type(x) is dict and set(x)==FIELDS,"fields")
        i=x["id"]
        require(isinstance(i,str) and i in by and i not in result,"case id")
        errors=[]
        for k,allowed in (("role",prior.ROLES),("time",prior.TIMES),("scope",prior.SCOPES),("importance",prior.IMPORTANCE)):
            if x[k] not in allowed: errors.append("invalid_"+k)
        if not all(isinstance(x[k],str) and 0<len(x[k].strip())<=180 for k in ("reader_value","limitation")):
            errors.append("bounded_rationale")
        q=x["quote"]; t=by[i]["body"]
        exact=None
        if not isinstance(q,str): errors.append("quote_type")
        elif not t:
            if (x["role"],x["scope"],x["time"],x["importance"],q)!=("uncertain","insufficient_material","unknown","uncertain",""):
                errors.append("headline_only_overclaim")
        elif x["scope"]=="insufficient_material":
            if q!="": errors.append("insufficient_quote")
        else:
            exact=q in t and bool(q.strip())
            if not 8<=len(q)<=cap: errors.append("quote_length")
            if not exact: errors.append("quote_not_exact")
        result[i]=dict(errors=errors,quote_chars=len(q) if isinstance(q,str) else None,exact=exact)
    require(set(result)==set(by),"missing case")
    return result


def checked(parent, actual):
    require(prior.blob(Path(prior.__file__).read_bytes())=="20e961d728005df4b128606d9cfe7660de3919e9","original code pin")
    rows=prior.prepare(parent)
    require(prior.sha(prior.payload(rows))==PAYLOAD,"payload")
    data={n:(actual/n).read_bytes() for n in PINS}
    require(all(prior.blob(data[n])==h for n,h in PINS.items()),"archive pin")
    m,r,s,d,ref=(unique_json(data[n]) for n in ("manifest.json","review.json","summary.json","desk-adjudication.json","editorial-reference.json"))
    require(data["run-id.txt"]==(RUN+"\n").encode(),"reservation")
    for v in (m,r,s): require(v["run_id"]==RUN and v["head_sha"]==HEAD,"run/head")
    for n in ("review.json","summary.json"):
        require(m["files"][n]=={"bytes":len(data[n]),"sha256":prior.sha(data[n])},"manifest")
    require(s==prior.summary(r)|{"run_id":RUN,"head_sha":HEAD},"summary projection")
    require(r["status"]=="held" and r["reviews"] is None and r["payload_sha256"]==PAYLOAD and r["attempts_reserved"]==1,"original hold")
    require(all(r[k] is False for k in ("writer_authorized","rank_authorized","publication_authorized")),"parent grants")
    raw=base64.b64decode(r["raw_response_b64"],validate=True)
    require(prior.sha(raw)==r["raw_response_sha256"]==RAW,"raw")
    try: prior.decode(raw,rows)
    except ValueError as e: require(str(e)=="unbound quote","original hold reason")
    else: raise ValueError("original no longer held")
    require(d["parent_run"]==RUN and d["review_blob"]==PINS["review.json"] and d["reference_blob"]==PINS["editorial-reference.json"] and d["raw_response_sha256"]==RAW and d["payload_sha256"]==ref["payload_sha256"]==PAYLOAD,"desk identity")
    source={x["candidate_id"]:x for x in unique_json((parent/"fresh-acquisition.json").read_bytes())["rows"]}
    return rows,unpack(raw),[source[k] for k in prior.ORDER],d,ref


def project(rows,obj,sources,desk,ref):
    strict=diagnose(obj,rows,120); candidate=diagnose(obj,rows,240)
    by={x["id"]:x for x in obj["reviews"]}
    ids=[r["id"] for r in rows]
    require(ids==[d["id"] for d in desk["cases"]]==[r["id"] for r in ref["cases"]],"case lineage")
    require(len(sources)==len(ids),"source census")
    out=[]
    for i,src,d,r in zip(ids,sources,desk["cases"],ref["cases"]):
        x=by[i]; a=strict[i]; b=candidate[i]
        require(src["candidate_id"]==r["parent"] and src["source_evidence_authorized"] is False and src["publication_authorized"] is False,"source lineage or grants")
        require(a["quote_chars"]==d["quote_chars"] and a["exact"]==d["exact"],"desk diagnostic mismatch")
        require(a["errors"]==([] if d["structural"]=="pass" else ["quote_length"]),"desk status mismatch")
        require((x["role"]==r["role_preferred"])==(d["role"]=="matches"),"desk role mismatch")
        out.append(dict(id=i,parent_candidate=src["candidate_id"],technical_status=src["status"],
                        evidence_level=rows[ids.index(i)]["evidence_level"], source_body_verified=False,
                        source_reliability_assessment="not_independently_assessed",
                        original_contract_status="held_batch", strict_errors=a["errors"],candidate_errors=b["errors"],
                        quote_chars=a["quote_chars"],exact_quote=a["exact"],
                        advisory_role=x["role"], advisory_time=x["time"],advisory_scope=x["scope"],
                        advisory_importance=x["importance"],desk_role_match=d["role"]=="matches",
                        desk_review_ref=PINS["desk-adjudication.json"]+":"+i,
                        model_output_ref=RAW+":"+i, editorial_value_verified=False,
                        event_ledger_action="none",placement="unassigned",**FLAGS))
    return dict(version=VERSION,original_batch_status="held",original_accepted=0,
                candidate_cap=240,candidate_batch_status="offline_structural_candidate" if all(not x["candidate_errors"] for x in out) else "held",
                model_calls=0,source_requests=0,source_ready_packets=0,rows=out)


def summary(r):
    rows=r["rows"]
    return {k:v for k,v in r.items() if k!="rows"}|dict(
        cases=len(rows), strict_row_pass=sum(not x["strict_errors"] for x in rows),
        candidate_row_pass=sum(not x["candidate_errors"] for x in rows),
        exact_body_quotes=sum(x["exact_quote"] is True for x in rows),
        matched_roles=sum(x["desk_role_match"] for x in rows),
        writer_grants=sum(x["writer_authorized"] for x in rows),
        rank_grants=sum(x["rank_authorized"] for x in rows),
        publication_grants=sum(x["publication_authorized"] for x in rows),
        editorial_readiness_verified=False)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--parent",type=Path,required=True)
    p.add_argument("--actual",type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(summary(project(*checked(args.parent,args.actual))),sort_keys=True,indent=2))
if __name__=="__main__": main()
