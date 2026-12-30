"""V59.7.9c: one bounded continuation following the actual 429 stop.
Reuse exact payloads and unchanged transport; only allowlisted HTTP429 code.
"""
import argparse,base64,json,os,re,tempfile,unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
import test_integrated_fidelity_writer as original

VERSION="59.7.9c"
PARENT="52668619437"
PARENT_BLOB="5c11f38c268a07e163016456697e9e2a0ec4babb"
PARENT_MANIFEST="1a213c3f2afc73b02975161ef1ec78adddb24ca7"
need,sha=original.need,original.sha

def preflight(folder,parent):
    original.verify_code(Path(__file__).resolve().parent)
    need(original.cohort.base.blob(Path(__file__).with_name("test_integrated_fidelity_writer.py").read_bytes())=="1f9cee1e0459d05f6e721e78f968b3721af25fd6","Original code drift")
    s,p=original.verify_outputs(parent)
    need(original.cohort.base.blob((parent/"writer-private.json").read_bytes())==PARENT_BLOB and original.cohort.base.blob((parent/"manifest.json").read_bytes())==PARENT_MANIFEST,"Parent digest")
    need(p["run_id"]==PARENT and p["attempts_reserved"]==1 and p["status"]=="http_error" and p["rows"][0]["http_status"]==429 and p["rows"][0]["event"]=="M1" and p["remaining_planning_estimate"] is None and "raw_response_base64" not in p["rows"][0],"Parent outcome")
    return original.bind(folder)

def error_code(exc):
    if exc.code!=429:return None
    try:
        raw=exc.read(8193)
        if len(raw)>8192:return "unknown"
        obj=json.loads(raw)
        errors=obj.get("errors",[])
        if not isinstance(errors,list):return "unknown"
        codes={e.get("code") for e in errors if isinstance(e,dict) and type(e.get("code")) is int}
        return str(next(iter(codes))) if len(codes)==1 and codes<={3036,3040} else "unknown"
    except (OSError,ValueError,TypeError,AttributeError):return "unknown"

def execute(bs,n,request,save):
    codes={}
    def wrapped(b):
        try:return request(b)
        except HTTPError as e:
            code=error_code(e)
            if code is not None:codes[b.event]=code
            raise
    def augment(p):
        p={**p,"version":VERSION,"prior_writer_run":PARENT,"recovery":True}
        for r in p["rows"]:
            if r["event"] in codes and r.get("http_status")==429:r["provider_429_code"]=codes[r["event"]]
        return p
    result=original.execute(bs,n,wrapped,lambda p:save(augment(p)))
    return augment(result)

def public(p):
    s=original.public(p)
    for a,b in zip(s["rows"],p["rows"]):
        if "provider_429_code" in b:a["provider_429_code"]=b["provider_429_code"]
    return s

def write(folder,p):
    for f,v in (("writer-summary.json",public(p)),("writer-private.json",p)):
        original.prior.p.adapter.atomic(folder/f,v)
    original.prior.p.adapter.atomic(folder/"manifest.json",{"version":VERSION,"run_id":p["run_id"],"head_sha":p["head_sha"],"publication_authorized":False,
        "files":{f:{"bytes":(folder/f).stat().st_size,"sha256":sha((folder/f).read_bytes())} for f in ("writer-summary.json","writer-private.json")}})

def verify_outputs(folder):
    fs={f:(folder/f).read_bytes() for f in ("writer-summary.json","writer-private.json")};s,p=map(json.loads,fs.values())
    manifest=json.loads((folder/"manifest.json").read_bytes())
    need(manifest=={"version":VERSION,"run_id":p["run_id"],"head_sha":p["head_sha"],"publication_authorized":False,"files":{f:{"bytes":len(b),"sha256":sha(b)} for f,b in fs.items()}},"Manifest")
    need(s==public(p) and p["version"]==VERSION and p["prior_writer_run"]==PARENT and p["recovery"] is True and p["parent_run"]==original.PARENT and p["notes_blob"]==original.NOTES_SHA and p["edition_day"]==original.DAY,"Binding")
    need(all(p[k] is False for k in original.FLAGS) and p["source_requests"]==0 and p["held"]==[{"event":"M3","reason":"headline_unconfirmed"}],"Authority")
    need(p["attempts_reserved"]==len(p["rows"])<=2 and tuple((r["event"],r["payload_sha256"],r["payload_bytes"]) for r in p["rows"])==original.PINS[:len(p["rows"])],"Request census")
    for r in p["rows"]:
        need(r["lane"]=="factual_reference","Lane")
        if r.get("http_status")==429:need(r.get("provider_429_code") in ("3036","3040","unknown"),"Missing safe error classification")
        else:need("provider_429_code" not in r,"Unexpected error code")
        if "raw_response_base64" in r:need(sha(base64.b64decode(r["raw_response_base64"],validate=True))==r["raw_response_sha256"],"Raw digest")
    return s,p

def main():
    a=argparse.ArgumentParser();a.add_argument("--input",type=Path);a.add_argument("--parent",type=Path);a.add_argument("--output",type=Path);a.add_argument("--reservation",type=Path);a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--verify",type=Path);x=a.parse_args()
    if x.verify:verify_outputs(x.verify);return
    bs=preflight(x.input,x.parent)
    if not x.output and not x.reservation:return
    need(x.confirmed and x.output and x.reservation,"Explicit Free confirmation");n=original.budget(x.available_neurons)
    rid,head=original.prior.p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    result=execute(bs,n,lambda b:original.prior.p.transport.native_request(b,account,token),lambda p:write(x.output,{**p,"run_id":rid,"head_sha":head}))
    verify_outputs(x.output);print(result["status"])

class Tests(unittest.TestCase):
    def err(self,body,code=429):
        from io import BytesIO
        return HTTPError("https://example.invalid",code,"error",{},BytesIO(body))
    def test_allowlist(self):
        for b,expected in [(b'{"errors":[{"code":3036,"message":"private"}]}',"3036"),(b'{"errors":[{"code":3040}]}',"3040"),(b'{"errors":[{"code":9999}]}',"unknown"),(b'{"errors":[{"code":3036},{"code":3040}]}',"unknown"),(b'x'*8193,"unknown"),(b'bad',"unknown")]:
            self.assertEqual(error_code(self.err(b)),expected)
        self.assertIsNone(error_code(self.err(b'{}',500)))
    def test_stop_and_archive_code(self):
        bs=original.Tests().fake();calls=[]
        def req(b):calls.append(b);raise self.err(b'{"errors":[{"code":3040,"message":"private"}]}')
        p=execute(bs,8500,req,lambda _:None)
        self.assertEqual(calls,list(bs[:1]));self.assertEqual(p["rows"][0]["provider_429_code"],"3040")
        self.assertIsNone(p["remaining_planning_estimate"])
        with tempfile.TemporaryDirectory() as d:
            q=Path(d);write(q,{**p,"run_id":"1","head_sha":"a"*40});s,_=verify_outputs(q);self.assertNotIn("private",json.dumps(s))
    def test_success_no_extra_call(self):
        bs=original.Tests().fake();calls=[]
        with patch.object(original.current,"evaluate",return_value={"outcome":"structurally_accepted","draft":"private"}),patch.object(original.pair.compat,"response_usage",return_value={}),patch.object(original.pair.budget_model,"debit_for",return_value=600):
            p=execute(bs,8500,lambda b:(calls.append(b) or b"{}"),lambda _:None)
        self.assertEqual(calls,list(bs));self.assertEqual(p["status"],"cohort_held_for_semantic_review");self.assertNotIn("provider_429_code",p["rows"][0])
if __name__=="__main__":main()
