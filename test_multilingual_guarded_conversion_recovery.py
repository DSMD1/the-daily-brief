"""V60.36d: separately authorized exact-wire recovery of V60.36c HTTP 503."""
import argparse,json,os
from pathlib import Path
import test_multilingual_guarded_conversion as x
c,p,q,h,require=x.c,x.p,x.q,x.h,x.require
VERSION="60.36d"
KEYS=x.KEYS+("failed",)
FAILED_RUN="53294833179"
FAILED_HEAD="a2f9d552117fe88eb741ff4f5af6d58415a690e5"
FAILED_PINS={"run-id.txt":"48de4209f200a507540406ceb2a92ff195cca456","summary.json":"8d9154178ae87bf4c6982f681e2ba8d9b4ede145","manifest.json":"e38fb72ca948b8a9566f27ee1d69d89e019795cb","review.json":"69a7b3bfd7c191fda0d65ad58367491e0f567566"}
WIRE={"payload_bytes":8232,"payload_sha256":"778601b15921aebaa8f5a13c7e5f11e6d5220ede20462b0593c0cb7744475266"}
def check_parent(w,d,l,prior):
    x.validate(prior,w,d,l)
    require(prior["status"]=="response_held" and prior["reason"]=="http_503" and prior["usage"]=={} and "response_sha256" not in prior and prior["marked"] is None and prior["rows"]=={} and prior["marker_counts"]=={},"503 transport-only parent")
    require(prior["payload"]==c.lang.recovery.fingerprint(x.wire(w,l)),"identical request")
def freeze(*paths):
    w,d,l=x.freeze(*paths[:-1]);folder=paths[-1]
    require(all(q.blob((folder/n).read_bytes())==sha for n,sha in FAILED_PINS.items()),"failed parent pins")
    prior=x.verify(folder,w,d,l);check_parent(w,d,l,prior)
    require(prior["run_id"]==FAILED_RUN and prior["head_sha"]==FAILED_HEAD and (folder/"run-id.txt").read_text()==FAILED_RUN+"\n" and prior["payload"]==WIRE and prior["expected_marker_counts"]=={"K02":12,"K03":12},"failed parent lineage")
    return w,d,l,prior
def observe(w,d,l,prior,request,run,head):
    check_parent(w,d,l,prior);require(run!=prior["run_id"],"new run only")
    seen=[]
    def exact_request(raw):
        require(not seen and c.lang.recovery.fingerprint(raw)==prior["payload"],"one exact request")
        seen.append(True);return request(raw)
    result=x.observe(w,d,l,exact_request,run,head)
    require(len(seen)==1,"one request attempted")
    r=dict(version=VERSION,failed_run=prior["run_id"],failed_head=prior["head_sha"],failed_review_blob=FAILED_PINS["review.json"],failed_usage_unknown=True,result=result)
    validate(r,w,d,l,prior);return r
def validate(r,w,d,l,prior):
    check_parent(w,d,l,prior)
    require(set(r)=={"version","failed_run","failed_head","failed_review_blob","failed_usage_unknown","result"} and r["version"]==VERSION and r["failed_run"]==prior["run_id"] and r["failed_head"]==prior["head_sha"] and r["failed_review_blob"]==FAILED_PINS["review.json"] and r["failed_usage_unknown"] is True,"recovery identity")
    z=r["result"];x.validate(z,w,d,l)
    require(z["run_id"]!=prior["run_id"] and z["payload"]==prior["payload"] and z["model"]==prior["model"] and z["expected_marker_counts"]==prior["expected_marker_counts"],"same treatment/new run")
def summary(r,w,d):
    s=x.summary(r["result"],w,d);s.update(version=VERSION,engine_version=x.VERSION,failed_run=r["failed_run"],failed_head=r["failed_head"],failed_review_blob=r["failed_review_blob"],failed_usage_unknown=True)
    return s
def write(folder,r,w,d):
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r,w,d))}
    z=r["result"];docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=z["run_id"],head_sha=z["head_sha"],files={n:{"bytes":len(s),"sha256":p.digest(s)} for n,s in docs.items()}))
    folder.mkdir(mode=0o700)
    for n,s in docs.items():(folder/n).write_bytes(s)
def verify(folder,w,d,l,prior):
    m=h.unique_json((folder/"manifest.json").read_bytes());require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])=={"summary.json","review.json"},"manifest")
    docs={}
    for n in m["files"]:
        raw=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(raw),"sha256":p.digest(raw)},"manifest hash");docs[n]=h.unique_json(raw)
    r=docs["review.json"];validate(r,w,d,l,prior);z=r["result"]
    require(m["version"]==VERSION and m["run_id"]==z["run_id"] and m["head_sha"]==z["head_sha"] and docs["summary.json"]==summary(r,w,d),"manifest binding");return r
def main():
    ap=argparse.ArgumentParser()
    for k in KEYS:ap.add_argument("--"+k,type=Path,required=True)
    for k in ("reservation","output"):ap.add_argument("--"+k,type=Path)
    ap.add_argument("--preflight",action="store_true");z=ap.parse_args()
    w,d,l,prior=freeze(*(getattr(z,k.replace("-","_")) for k in KEYS))
    if z.preflight:
        print(json.dumps(dict(failed_run=prior["run_id"],payload=prior["payload"],expected_marker_counts=prior["expected_marker_counts"],max_new_calls=1,source_requests=0),sort_keys=True));return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"credential")
    os.umask(0o077);r=observe(w,d,l,prior,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    write(z.output,r,w,d);verify(z.output,w,d,l,prior);print(json.dumps(summary(r,w,d),sort_keys=True))
if __name__=="__main__":main()
