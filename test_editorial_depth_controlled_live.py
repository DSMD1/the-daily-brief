"""V59.7.6e: one independently reserved research observation per dispatch."""
import argparse,base64,copy,json,os,re,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_editorial_depth_controlled as c
import test_editorial_depth_contrast_source_live as source

p=source.prev
pair=p.pair
need,sha=c.need,c.sha
CASES=(c.EVENT,c.h9.EVENT)
PINS={c.EVENT:c.PAYLOAD_PIN,c.h9.EVENT:c.h9.PAYLOAD_PIN}
FLAGS=dict(semantic_evaluation_complete=False,publication_authorized=False,rank_authorized=False,billing_verified=False,production_changed=False,raw_source_archived=False,raw_payload_archived=False)
def pin_code(root):
    source.pin_code(root)
    for name,pin in {"test_editorial_depth_controlled.py":"e9bd3fb29bb9c95085c7c861c52dfb0956e4a3b7","test_editorial_depth_contrast_source_live.py":"9428ec803e0d5747eb719f2386b2ce527868e602"}.items():
        need(p.transport.blob((root/name).read_bytes())==pin,"Reviewed dependency drift")
def budget(value):
    need(isinstance(value,str) and re.fullmatch(r"[0-9]{4,5}",value) and pair.RESERVE<=int(value)<=pair.MAX_BUDGET,"Confirm actual remaining 4100–10000 Free Neurons")
    return int(value)
def execute(event,n,get,request,save):
    need(event in CASES and type(n) is int and pair.RESERVE<=n<=pair.MAX_BUDGET,"Admission")
    state={**FLAGS,"version":c.VERSION,"event":event,"fictional_fixture":event==c.EVENT,"model":c.iv.current.MODEL,"prompt_sha256":c.PROMPT_PIN,"config_sha256":c.CONFIG_PIN,
           "payload_sha256":PINS[event],"status":"source_reserved","source_requests":0,"attempts_reserved":0,"rows":[],"initial_confirmed_planning_budget":n,
           "reserve_neurons":pair.RESERVE,"remaining_planning_estimate":n}
    def persist():save(copy.deepcopy(state))
    persist()
    try:
        if event==c.EVENT:b=c.prepare_fixture()
        else:
            state["source_requests"]+=1;persist();source.allowed(*get("https://www.gov.uk/robots.txt"),c.h9.URL)
            state["source_requests"]+=1;persist();b=source.bind9(*get(c.h9.URL))
        c.verify(b,event)
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,p.prior.source.FeedError):
        state["status"]="held_source";persist();return state
    row={"event":event,"payload_sha256":b.payload_sha256,"binding_id":b.binding_id,"payload_bytes":len(b.payload),"outcome":"attempt_reserved"}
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
    state["status"]=row["status"]=(row["outcome"] if row["outcome"] not in ("structurally_accepted","writer_abstained") else "usage_unverified" if debit is None else "usage_above_reserve" if debit>pair.RESERVE else "held_for_semantic_review")
    persist();return state
def verify_outputs(folder):
    files={n:(folder/n).read_bytes() for n in ("writer-summary.json","writer-private.json")}
    s,d=(json.loads(x) for x in files.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":c.VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"event":s["event"],"publication_authorized":False,"files":{n:{"bytes":len(x),"sha256":sha(x)} for n,x in files.items()}},"Manifest drift")
    need(s==pair.public_summary(d) and s["version"]==c.VERSION and s["event"] in CASES,"Projection drift")
    need(all(s[k] is False for k in FLAGS) and s["fictional_fixture"]==(s["event"]==c.EVENT),"Authority drift")
    need(s["payload_sha256"]==PINS[s["event"]] and s["attempts_reserved"]==len(s["rows"])<=1 and 0<=s["source_requests"]<=(0 if s["fictional_fixture"] else 2),"Request census")
    for r in d["rows"]:
        need(r["event"]==s["event"] and r["payload_sha256"]==PINS[s["event"]],"Row drift")
        if "raw_response_base64" in r:
            raw=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(raw)<=pair.adapter.MAX_RESPONSE and sha(raw)==r["raw_response_sha256"],"Response digest")
    return s,d
def main():
    a=argparse.ArgumentParser();a.add_argument("--event",choices=CASES);a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    need(x.confirmed and x.event in CASES,"Explicit Free confirmation")
    n=budget(x.available_neurons);pin_code(Path(__file__).resolve().parent)
    rid,head=p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        private={**state,"run_id":rid,"head_sha":head}
        for name,data in (("writer-summary.json",pair.public_summary(private)),("writer-private.json",private)):p.adapter.atomic(x.output/name,data)
        p.adapter.atomic(x.output/"manifest.json",{"version":c.VERSION,"run_id":rid,"head_sha":head,"event":x.event,"publication_authorized":False,"files":{name:{"bytes":(x.output/name).stat().st_size,"sha256":sha((x.output/name).read_bytes())} for name in ("writer-summary.json","writer-private.json")}})
    result=execute(x.event,n,source.fetch_source,lambda b:p.transport.native_request(b,account,token),save)
    verify_outputs(x.output);print(result["status"])
    if result["status"]!="held_for_semantic_review":raise SystemExit(1)

class Tests(unittest.TestCase):
    def response(self,b):
        # Provider shape mocked; no real usage or editorial evidence.
        r=c.iv.current.Tests().response();r["usage"]={"prompt_tokens":100,"completion_tokens":100}
        return json.dumps(r).encode()
    def test_fixture_zero_fetch_one_call(self):
        seen=[];states=[]
        def request(b):seen.append(b.event);return self.response(b)
        r=execute(c.EVENT,4100,lambda _:self.fail("No source fetch"),request,states.append)
        self.assertEqual(seen,[c.EVENT]);self.assertEqual(r["source_requests"],0);self.assertEqual(r["attempts_reserved"],1)
        self.assertEqual(states[-2]["status"],"attempt_reserved");self.assertFalse(r["publication_authorized"])
    def test_h9_guard(self):
        seen=[]
        r=execute(c.h9.EVENT,4100,lambda url:(seen.append(url) or (b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"})),lambda _:self.fail("No model"),lambda _:None)
        self.assertEqual(seen,["https://www.gov.uk/robots.txt"]);self.assertEqual(r["attempts_reserved"],0)
    def test_missing_budget(self):
        for s in ("4099","10001","-1","4100.0"):
            with self.assertRaises(ValueError):budget(s)
    def test_failure_not_retried(self):
        seen=[]
        def req(b):seen.append(b.event);raise URLError("mock")
        r=execute(c.EVENT,4100,lambda _:None,req,lambda _:None)
        self.assertEqual(seen,[c.EVENT]);self.assertEqual(r["status"],"transport_failure")
    def test_model_wrong(self):
        r=execute(c.EVENT,4100,lambda _:None,lambda _:b'{}',lambda _:None)
        self.assertEqual(r["status"],"invalid_response")
    def test_unknown_usage(self):
        raw=json.dumps(c.iv.current.Tests().response()).encode()
        r=execute(c.EVENT,4100,lambda _:None,lambda _:raw,lambda _:None)
        self.assertEqual(r["status"],"usage_unverified")
if __name__=="__main__":main()
