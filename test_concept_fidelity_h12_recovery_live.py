"""V59.7.8c H12 bounded two-arm actual experiment. No retries or publication."""
import argparse,base64,copy,json,os,re,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_editorial_depth_h9_budget_live as old
import test_concept_fidelity_h12_rebind as h12
import test_concept_fidelity_h12_diagnostic as diagnosis
import test_concept_fidelity as cf

VERSION="59.7.8c"
PRIOR_HELD_RUN="52657179183"
SOURCE_DIAGNOSIS_RUN="52663002362"
src=old.source
pair=old.pair
need,sha=cf.need,cf.sha
RESERVE=3500
MIN_BUDGET=7000
FLAGS={**old.FLAGS,"relevance_authorized":False}
def budget(value):
    need(isinstance(value,str) and re.fullmatch(r"[0-9]{4,5}",value) and MIN_BUDGET<=int(value)<=pair.MAX_BUDGET,"Confirm actual remaining 7000–10000 Free Neurons")
    return int(value)
def execute(n,get,request,save):
    need(type(n) is int and MIN_BUDGET<=n<=pair.MAX_BUDGET,"Admission")
    state={**FLAGS,"version":VERSION,"event":h12.EVENT,"novel_case":True,"diagnostic_replay":False,"prior_held_run":PRIOR_HELD_RUN,"source_diagnosis_run":SOURCE_DIAGNOSIS_RUN,
           "edition_calendar_day":h12.AS_OF,"payload_sha256":list(h12.PINS),"payload_bytes":list(h12.SIZES),
           "model":cf.current.MODEL,"max_completion_tokens":10000,"status":"source_reserved",
           "source_requests":0,"attempts_reserved":0,"rows":[],"initial_confirmed_planning_budget":n,
           "reserve_neurons":RESERVE,"minimum_admission_neurons":MIN_BUDGET,"remaining_planning_estimate":n}
    def persist():save(copy.deepcopy(state))
    persist()
    try:
        state["source_requests"]+=1;persist();src.allowed(*get(h12.ROBOTS),h12.URL)
        state["source_requests"]+=1;persist();v,ids,bound=h12.bind(*get(h12.URL))
        cf.verify(bound,h12.AS_OF)
        need(tuple(b.payload_sha256 for b in bound)==h12.PINS,"Frozen pair drift")
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,RecursionError,old.p.prior.source.FeedError) as exc:
        d=diagnosis.classify(exc)
        if isinstance(exc,ValueError) and str(exc) in ("Author multiplicity drift","Author identity conflict"):
            d={"reason":"author_multiplicity_drift" if str(exc)=="Author multiplicity drift" else "author_identity_conflict"}
        state.update(status="held_source",source_failure=d);persist();return state
    for arm,b in zip(cf.ORDER,bound):
        if state["remaining_planning_estimate"] is None or state["remaining_planning_estimate"]<RESERVE:
            state["status"]="budget_hold";persist();break
        row={"event":h12.EVENT,"arm":arm,"payload_sha256":b.payload_sha256,"binding_id":b.binding_id,
             "payload_bytes":len(b.payload),"outcome":"attempt_reserved","reserve_neurons":RESERVE}
        state["rows"].append(row);state["attempts_reserved"]+=1;state["status"]="attempt_reserved";persist()
        usage={}
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>pair.adapter.MAX_RESPONSE:row["outcome"]="response_bound"
            else:
                row.update(raw_response_base64=base64.b64encode(raw).decode(),raw_response_sha256=sha(raw))
                response=cf.current.contract.strict_json(raw.decode())
                usage=pair.compat.response_usage(response)
                row.update(cf.assess(v,ids,h12.VIEW_PIN,h12.AS_OF,bound,h12.PINS,arm,response,b.binding_id))
        except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        debit=pair.budget_model.debit_for(usage)
        row.update(usage=usage,planning_debit=debit)
        state["remaining_planning_estimate"]=None if debit is None else max(0,state["remaining_planning_estimate"]-debit)
        valid=row["outcome"] in ("structurally_accepted","writer_abstained")
        row["status"]=row["outcome"] if not valid else "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review"
        state["status"]=row["status"];persist()
        if row["status"]!="held_for_semantic_review":break
    if len(state["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in state["rows"]):
        state["status"]="pair_held_for_semantic_review";persist()
    return state
def public_summary(s):
    fields=("event","arm","payload_sha256","binding_id","payload_bytes","outcome","error_type","http_status","normalization","usage","planning_debit","reserve_neurons","status")
    return {**{k:v for k,v in s.items() if k!="rows"},"rows":[{k:r[k] for k in fields if k in r} for r in s["rows"]]}
def verify_outputs(folder):
    raw={n:(folder/n).read_bytes() for n in ("writer-summary.json","writer-private.json")}
    s,p=(json.loads(raw[n]) for n in raw)
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"event":h12.EVENT,"publication_authorized":False,"files":{n:{"bytes":len(b),"sha256":sha(b)} for n,b in raw.items()}},"Manifest mismatch")
    need(s==public_summary(p) and s["version"]==VERSION and s["event"]==h12.EVENT,"Projection mismatch")
    need(all(s[k] is False for k in FLAGS) and s["novel_case"] is True and s["diagnostic_replay"] is False,"Authority drift")
    need(s["prior_held_run"]==PRIOR_HELD_RUN and s["source_diagnosis_run"]==SOURCE_DIAGNOSIS_RUN,"Recovery identity drift")
    need(s["payload_sha256"]==list(h12.PINS) and s["payload_bytes"]==list(h12.SIZES) and s["edition_calendar_day"]==h12.AS_OF and s["max_completion_tokens"]==10000 and s["reserve_neurons"]==RESERVE and s["minimum_admission_neurons"]==MIN_BUDGET,"Binding drift")
    need(0<=s["source_requests"]<=2 and s["attempts_reserved"]==len(s["rows"])<=2 and tuple(r["arm"] for r in s["rows"])==cf.ORDER[:len(s["rows"])],"Request census")
    for i,r in enumerate(p["rows"]):
        need(r["event"]==h12.EVENT and r["payload_sha256"]==h12.PINS[i] and r["payload_bytes"]==h12.SIZES[i],"Row binding")
        if "raw_response_base64" in r:
            b=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(b)<=pair.adapter.MAX_RESPONSE and sha(b)==r["raw_response_sha256"],"Response digest")
    if s["status"]=="pair_held_for_semantic_review":
        need(len(s["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in s["rows"]),"Pair status drift")
    return s,p
def write_state(folder,p):
    for name,data in (("writer-summary.json",public_summary(p)),("writer-private.json",p)):
        old.p.adapter.atomic(folder/name,data)
    old.p.adapter.atomic(folder/"manifest.json",{"version":VERSION,"run_id":p["run_id"],"head_sha":p["head_sha"],
        "event":h12.EVENT,"publication_authorized":False,"files":{n:{"bytes":(folder/n).stat().st_size,"sha256":sha((folder/n).read_bytes())} for n in ("writer-summary.json","writer-private.json")}})
def main():
    a=argparse.ArgumentParser();a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    need(x.confirmed,"Explicit Free confirmation");n=budget(x.available_neurons);old.pin_code(Path(__file__).resolve().parent)
    rid,head=old.p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(s):write_state(x.output,{**s,"run_id":rid,"head_sha":head})
    result=execute(n,src.fetch_source,lambda b:old.p.transport.native_request(b,account,token),save)
    verify_outputs(x.output);print(result["status"])
    if result["status"]!="pair_held_for_semantic_review":raise SystemExit(1)
class Tests(unittest.TestCase):
    def fixture(self):
        from types import SimpleNamespace
        return tuple(SimpleNamespace(payload_sha256=p,binding_id=str(i),payload=b"x"*size) for i,(p,size) in enumerate(zip(h12.PINS,h12.SIZES)))
    def get(self,url):return b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}
    def test_robots_hold(self):
        calls=[]
        r=execute(7000,lambda u:(calls.append(u) or (b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"})),lambda _:self.fail(),lambda _:None)
        self.assertEqual(calls,[h12.ROBOTS]);self.assertEqual(r["attempts_reserved"],0)
    def test_budget(self):
        for n in ("6999","10001","7000.0"):
            with self.assertRaises(ValueError):budget(n)
        self.assertEqual(budget("10000"),10000)
    def test_two_calls_and_safe_outputs(self):
        import tempfile
        calls=[];b=self.fixture()
        with patch.object(h12,"bind",return_value=(None,[],b)),patch.object(cf,"verify"),patch.object(cf,"assess",return_value={"outcome":"structurally_accepted","draft":"private"}),patch.object(pair.compat,"response_usage",return_value={}),patch.object(pair.budget_model,"debit_for",return_value=600):
            s=execute(7000,self.get,lambda v:(calls.append(v) or b"{}"),lambda _:None)
        self.assertEqual(calls,list(b));self.assertEqual(s["status"],"pair_held_for_semantic_review")
        self.assertEqual(s["remaining_planning_estimate"],5800)
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);write_state(folder,{**s,"run_id":"1","head_sha":"a"*40})
            pub,priv=verify_outputs(folder)
            self.assertNotIn("draft",pub["rows"][0]);self.assertNotIn("raw_response_base64",pub["rows"][0])
            self.assertEqual(priv["rows"][0]["draft"],"private")
    def test_failure_does_not_retry_or_run_second(self):
        calls=[];b=self.fixture()
        def request(x):calls.append(x);raise URLError("test")
        with patch.object(h12,"bind",return_value=(None,[],b)),patch.object(cf,"verify"):
            r=execute(7000,self.get,request,lambda _:None)
        self.assertEqual(calls,[b[0]]);self.assertEqual(r["status"],"transport_failure")
    def test_unknown_or_excess_usage_holds_second(self):
        b=self.fixture()
        for debit in (None,3501):
            calls=[]
            with patch.object(h12,"bind",return_value=(None,[],b)),patch.object(cf,"verify"),patch.object(cf,"assess",return_value={"outcome":"structurally_accepted"}),patch.object(pair.compat,"response_usage",return_value={}),patch.object(pair.budget_model,"debit_for",return_value=debit):
                r=execute(7000,self.get,lambda v:(calls.append(v) or b"{}"),lambda _:None)
            self.assertEqual(calls,[b[0]]);self.assertIn(r["status"],("usage_unverified","usage_above_reserve"))
if __name__=="__main__":main()
