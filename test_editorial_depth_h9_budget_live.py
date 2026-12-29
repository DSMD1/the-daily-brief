"""V59.7.6f: approved H9-only output ceiling amendment.
F1 and original H9 preparation untouched. One actual model call maximum.
"""
import argparse,base64,copy,json,os,re,unittest
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_editorial_depth_controlled_live as old

c,source,p,pair=old.c,old.source,old.p,old.pair
need,sha,canonical=c.need,c.sha,c.canonical
VERSION="59.7.6f"
EVENT=c.h9.EVENT
RESERVE=3500
CAP=10000
PAYLOAD_PIN="711dc747b910f5861f718e08d287009602b62ad93263c4e80aa73dcd5ba5d3f2"
CONFIG_PIN="a3a3fb3e6ffded2f07d785942565a937e8043595a2c3478d1c503e9bc8e24dec"
FLAGS=old.FLAGS
def prepare(b):
    c.verify(b,EVENT)
    cfg,raw=c.iv.payload_parts(b,c.iv.REVISED_PROMPT)
    need(cfg["max_completion_tokens"]==12000,"Original cap drift")
    doc=c.iv.current.contract.strict_json(b.payload.decode())
    doc["max_completion_tokens"]=CAP
    payload=canonical(doc);digest=sha(payload)
    new=replace(b,payload=payload,payload_sha256=digest,binding_id=c.iv.current.identity(b.event,b.lane,digest))
    newcfg,newraw=c.iv.payload_parts(new,c.iv.REVISED_PROMPT)
    need(newraw==raw and newcfg=={**cfg,"max_completion_tokens":CAP},"Non-cap drift")
    need(digest==PAYLOAD_PIN and sha(canonical(newcfg))==CONFIG_PIN and len(payload)<=12000,"Amended pin drift")
    return new
def pin_code(root):
    old.pin_code(root)
    need(p.transport.blob((root/"test_editorial_depth_controlled_live.py").read_bytes())=="d3addbaa134fe4fe8a0c7d3deedea1e183022ed4","Historical runner drift")
def budget(value):
    need(isinstance(value,str) and re.fullmatch(r"[0-9]{4,5}",value) and RESERVE<=int(value)<=pair.MAX_BUDGET,"Confirm actual remaining 3500–10000 Free Neurons")
    return int(value)
def execute(n,get,request,save):
    need(type(n) is int and RESERVE<=n<=pair.MAX_BUDGET,"Admission")
    state={**FLAGS,"version":VERSION,"event":EVENT,"fictional_fixture":False,"model":c.iv.current.MODEL,"prompt_sha256":c.PROMPT_PIN,"config_sha256":CONFIG_PIN,
           "payload_sha256":PAYLOAD_PIN,"previous_payload_sha256":c.h9.PAYLOAD_PIN,"max_completion_tokens":CAP,"previous_max_completion_tokens":12000,
           "status":"source_reserved","source_requests":0,"attempts_reserved":0,"rows":[],"initial_confirmed_planning_budget":n,"reserve_neurons":RESERVE,"remaining_planning_estimate":n}
    def persist():save(copy.deepcopy(state))
    persist()
    try:
        state["source_requests"]+=1;persist();source.allowed(*get("https://www.gov.uk/robots.txt"),c.h9.URL)
        state["source_requests"]+=1;persist();b=prepare(source.bind9(*get(c.h9.URL)))
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,p.prior.source.FeedError):
        state["status"]="held_source";persist();return state
    row={"event":EVENT,"payload_sha256":b.payload_sha256,"binding_id":b.binding_id,"payload_bytes":len(b.payload),"outcome":"attempt_reserved"}
    state.update(rows=[row],attempts_reserved=1,status="attempt_reserved");persist()
    usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>pair.adapter.MAX_RESPONSE:row["outcome"]="response_bound"
        else:
            row.update(raw_response_base64=base64.b64encode(raw).decode(),raw_response_sha256=sha(raw))
            response=c.iv.current.contract.strict_json(raw.decode())
            usage=pair.compat.response_usage(response)
            row.update(c.iv.current.evaluate(b,response,b.binding_id))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    debit=pair.budget_model.debit_for(usage)
    row.update(usage=usage,planning_debit=debit)
    state["remaining_planning_estimate"]=None if debit is None else max(0,n-debit)
    state["status"]=row["status"]=(row["outcome"] if row["outcome"] not in ("structurally_accepted","writer_abstained") else "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review")
    persist();return state
def verify_outputs(folder):
    files={n:(folder/n).read_bytes() for n in ("writer-summary.json","writer-private.json")}
    s,d=(json.loads(x) for x in files.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"event":EVENT,"publication_authorized":False,"files":{n:{"bytes":len(x),"sha256":sha(x)} for n,x in files.items()}},"Manifest drift")
    need(s==pair.public_summary(d) and s["version"]==VERSION and s["event"]==EVENT,"Projection drift")
    need(all(s[k] is False for k in FLAGS) and s["fictional_fixture"] is False,"Authority drift")
    need(s["payload_sha256"]==PAYLOAD_PIN and s["previous_payload_sha256"]==c.h9.PAYLOAD_PIN and s["config_sha256"]==CONFIG_PIN and s["max_completion_tokens"]==CAP and s["reserve_neurons"]==RESERVE,"Amendment drift")
    need(s["attempts_reserved"]==len(s["rows"])<=1 and 0<=s["source_requests"]<=2,"Request census")
    for r in d["rows"]:
        need(r["event"]==EVENT and r["payload_sha256"]==PAYLOAD_PIN,"Row drift")
        if "raw_response_base64" in r:
            raw=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(raw)<=pair.adapter.MAX_RESPONSE and sha(raw)==r["raw_response_sha256"],"Response digest")
    return s,d
def main():
    a=argparse.ArgumentParser();a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    need(x.confirmed,"Explicit Free confirmation")
    n=budget(x.available_neurons);pin_code(Path(__file__).resolve().parent)
    rid,head=p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        private={**state,"run_id":rid,"head_sha":head}
        for name,data in (("writer-summary.json",pair.public_summary(private)),("writer-private.json",private)):p.adapter.atomic(x.output/name,data)
        p.adapter.atomic(x.output/"manifest.json",{"version":VERSION,"run_id":rid,"head_sha":head,"event":EVENT,"publication_authorized":False,"files":{name:{"bytes":(x.output/name).stat().st_size,"sha256":sha((x.output/name).read_bytes())} for name in ("writer-summary.json","writer-private.json")}})
    result=execute(n,source.fetch_source,lambda b:p.transport.native_request(b,account,token),save)
    verify_outputs(x.output);print(result["status"])
    if result["status"]!="held_for_semantic_review":raise SystemExit(1)
class Tests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(budget("3500"),3500)
        self.assertEqual(budget("3660"),3660)
        for x in ("3499","10001","-1","3500.1"):
            with self.assertRaises(ValueError):budget(x)
    def test_no_f1(self):
        with self.assertRaises(ValueError):prepare(c.prepare_fixture())
    def test_robots(self):
        seen=[]
        r=execute(3500,lambda url:(seen.append(url) or (b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"})),lambda _:self.fail("No model"),lambda _:None)
        self.assertEqual(seen,["https://www.gov.uk/robots.txt"]);self.assertEqual(r["attempts_reserved"],0)
    def mocked(self,request):
        from types import SimpleNamespace
        b=SimpleNamespace(event=EVENT,payload_sha256=PAYLOAD_PIN,binding_id="test",payload=b"fake")
        seen=[];states=[]
        def get(url):seen.append(url);return b"User-agent: *\nDisallow:",{"Content-Type":"text/plain"}
        with patch.object(source,"bind9",return_value=object()),patch(__name__+".prepare",return_value=b):
            r=execute(3500,get,request,states.append)
        self.assertEqual(seen,["https://www.gov.uk/robots.txt",c.h9.URL])
        self.assertEqual(r["attempts_reserved"],1)
        self.assertEqual(states[-2]["status"],"attempt_reserved")
        return r
    def test_no_retry(self):
        seen=[]
        def req(b):seen.append(b);raise URLError("mock")
        r=self.mocked(req);self.assertEqual(len(seen),1);self.assertEqual(r["status"],"transport_failure")
    def test_cap_violation_fails(self):
        # Native validator rejects non-stop completion even with valid JSON.
        original=c.iv.current.Tests().response(finish_reason="length")
        r=self.mocked(lambda _:json.dumps(original).encode())
        self.assertEqual(r["status"],"invalid_response")
if __name__=="__main__":main()
