"""V59.7.9d: single synthetic availability observation; no news, no Writer evaluation."""
import argparse, json, os, re, tempfile, unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from io import BytesIO
from http.client import HTTPException
import test_integrated_fidelity_writer as w

VERSION="59.7.9d"
CAP=256
MIN_REMAINING=500
need,sha,canonical=w.need,w.sha,w.canonical
FLAGS={"publication_authorized":False,"rank_authorized":False,"semantic_evaluation_complete":False,
       "production_changed":False,"billing_verified":False,"source_requests":0,"writer_calls":0}
def binding():
    payload=canonical({"model":w.current.MODEL,"max_completion_tokens":CAP,"n":1,"reasoning_effort":"low",
        "store":False,"stream":False,"temperature":0.2,"messages":[{"role":"user","content":"Respond with OK."}]})
    h=sha(payload)
    return w.current.Binding("availability-probe","synthetic",payload,h,w.current.identity("availability-probe","synthetic",h))

def budget(v):
    need(type(v) is str and re.fullmatch(r"[0-9]{3,5}",v) and MIN_REMAINING<=int(v)<=10000,"Confirm Free actual remaining 500–10000")
    return int(v)

def classify(e):
    # Never save text/headers/body. Only narrowly allowlisted structured codes.
    out={"http_status":e.code,"provider_429_code":"unknown"} if e.code==429 else {"http_status":e.code}
    if e.code!=429:return out
    retry=(e.headers or {}).get("Retry-After","")
    if isinstance(retry,str) and re.fullmatch(r"[0-9]{1,6}",retry):out["retry_after_seconds"]=int(retry)
    try:
        raw=e.read(8193)
        if len(raw)>8192:return out
        j=json.loads(raw)
        if not isinstance(j,dict):return out
        nodes=([j["error"]] if isinstance(j.get("error"),dict) else [])+(j["errors"] if isinstance(j.get("errors"),list) else [])
        codes={str(x["code"]) for x in nodes if isinstance(x,dict) and type(x.get("code")) in (int,str)}
        if len(codes)==1 and codes<={"3036","3040"}:out["provider_429_code"]=next(iter(codes))
    except (OSError,HTTPException,ValueError,TypeError,AttributeError):pass
    return out

def execute(n,request,persist):
    need(type(n) is int and MIN_REMAINING<=n<=10000,"Budget")
    b=binding()
    p={**FLAGS,"version":VERSION,"parent_runs":["52668619437","52669587284"],"model":w.current.MODEL,
        "max_completion_tokens":CAP,"payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload),
        "initial_confirmed_remaining":n,"attempts_reserved":1,"status":"attempt_reserved","usage":{}}
    persist(dict(p))
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>w.prior.p.transport.adapter.MAX_RESPONSE:
            p["status"]="response_bound"
        else:
            j=w.current.contract.strict_json(raw.decode())
            if not isinstance(j,dict):raise ValueError("not object")
            p["usage"]=w.pair.compat.response_usage(j)
            choices=j.get("choices")
            if not isinstance(choices,list) or not choices or not isinstance(choices[0],dict) or not isinstance(choices[0].get("message"),dict):
                p["status"]="unexpected_response"
            else:
                msg=choices[0]["message"];content=msg.get("content")
                p["status"]="completion_received" if isinstance(content,str) and bool(content.strip()) else "completion_envelope_no_visible_text"
                p["exact_ok"]=isinstance(content,str) and content.strip()=="OK"
    except HTTPError as e:p.update(status="http_error",**classify(e))
    except (URLError,TimeoutError,OSError):p["status"]="transport_failure"
    except (ValueError,KeyError,TypeError,UnicodeError,AttributeError,IndexError):p["status"]="invalid_response"
    except Exception:p["status"]="local_error"
    persist(dict(p))
    return p

def write(folder,p):
    w.prior.p.adapter.atomic(folder/"probe-summary.json",p)
    raw=(folder/"probe-summary.json").read_bytes()
    w.prior.p.adapter.atomic(folder/"manifest.json",dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],
        files={"probe-summary.json":{"bytes":len(raw),"sha256":sha(raw)}}))

def verify(folder):
    raw=(folder/"probe-summary.json").read_bytes();p=json.loads(raw);m=json.loads((folder/"manifest.json").read_bytes())
    need(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],files={"probe-summary.json":{"bytes":len(raw),"sha256":sha(raw)}}),"Manifest")
    b=binding()
    need(all(p[k]==v for k,v in FLAGS.items()) and p["version"]==VERSION and p["parent_runs"]==["52668619437","52669587284"]
         and p["attempts_reserved"]==1 and p["payload_sha256"]==b.payload_sha256 and p["payload_bytes"]==len(b.payload)
         and p["model"]==w.current.MODEL and p["max_completion_tokens"]==CAP,"Binding")
    need(set(p)<=(set(FLAGS)|{"version","parent_runs","model","max_completion_tokens","payload_sha256","payload_bytes",
        "initial_confirmed_remaining","attempts_reserved","status","usage","run_id","head_sha","exact_ok","http_status","provider_429_code","retry_after_seconds"}),"Unexpected fields")
    need(p["status"] in ("attempt_reserved","response_bound","unexpected_response","completion_received","completion_envelope_no_visible_text","http_error","transport_failure","invalid_response","local_error"),"Status")
    if p.get("http_status")==429:need(p.get("provider_429_code") in ("3036","3040","unknown"),"429 code")
    return p

def main():
    a=argparse.ArgumentParser();a.add_argument("--output",type=Path);a.add_argument("--reservation",type=Path);a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--verify",type=Path);x=a.parse_args()
    if x.verify:verify(x.verify);return
    w.verify_code(Path(__file__).resolve().parent)
    need(x.confirmed and x.output and x.reservation,"Free confirmation required");n=budget(x.available_neurons)
    rid,head=w.prior.p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    p=execute(n,lambda b:w.prior.p.transport.native_request(b,account,token),lambda p:write(x.output,{**p,"run_id":rid,"head_sha":head}))
    verify(x.output);print(p["status"])

class Tests(unittest.TestCase):
    def err(self,b,headers=None):return HTTPError("https://example.invalid",429,"error",headers or {},BytesIO(b))
    def test_payload(self):
        j=json.loads(binding().payload);self.assertEqual(j["messages"],[{"role":"user","content":"Respond with OK."}]);self.assertEqual(j["max_completion_tokens"],256)
    def test_budget(self):
        self.assertEqual(budget("500"),500)
        for v in ("499","10001","1.5",""):
            with self.assertRaises(ValueError):budget(v)
    def test_codes(self):
        for raw,code in [(b'{"errors":[{"code":3036}]}',"3036"),(b'{"error":{"code":"3040","message":"secret"}}',"3040"),(b'{"errors":[{"code":3036},{"code":3040}]}',"unknown"),(b'bad',"unknown"),(b'x'*8193,"unknown")]:
            self.assertEqual(classify(self.err(raw))["provider_429_code"],code)
    def test_one_attempt(self):
        calls=[];saved=[]
        def req(b):calls.append(b);raise self.err(b'{"error":{"code":3040,"message":"private"}}',{"Retry-After":"2"})
        p=execute(500,req,saved.append)
        self.assertEqual(len(calls),1);self.assertEqual(p["provider_429_code"],"3040");self.assertEqual(p["retry_after_seconds"],2)
        self.assertEqual(p["usage"],{});self.assertEqual(saved[0]["status"],"attempt_reserved");self.assertNotIn("private",json.dumps(p))
    def test_success_and_manifest(self):
        p=execute(500,lambda b:b'{"choices":[{"message":{"content":"OK"}}]}',lambda p:None)
        self.assertEqual(p["status"],"completion_received");self.assertTrue(p["exact_ok"])
        with tempfile.TemporaryDirectory() as d:
            q=Path(d);write(q,{**p,"run_id":"1","head_sha":"a"*40});verify(q)
    def test_envelope_without_text(self):
        p=execute(500,lambda b:b'{"choices":[{"message":{"content":null}}]}',lambda p:None)
        self.assertEqual(p["status"],"completion_envelope_no_visible_text")
    def test_error_envelope(self):
        p=execute(500,lambda b:b'{"error":{"message":"private"}}',lambda p:None)
        self.assertEqual(p["status"],"unexpected_response")
if __name__=="__main__":main()
