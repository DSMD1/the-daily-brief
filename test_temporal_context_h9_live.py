"""V59.7.7f: one H9 temporal diagnostic vs preserved actual V59.7.6f control.
Not held-out/new case, no baseline rerun, no production/publication.
"""
import argparse,base64,copy,json,os,re,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_editorial_depth_h9_budget_live as old
import test_temporal_context_writer as tw

VERSION="59.7.7f"
h9=old.c.h9
src=old.source
pair=old.pair
need,sha,canonical=tw.need,tw.sha,tw.canonical
CANDIDATE_PIN="7efbacc1642bd5dd133fa6c0305fc3af3be8d107be87f4767438bc824e424935"
AS_OF="2026-12-29"
FLAGS={**old.FLAGS,"relevance_authorized":False}
def bind(raw,headers):
    t=src.parse(raw,headers);need(t.canon==[h9.URL],"Canonical drift")
    nodes=list(t.root.walk())
    title=src.unique([n for n in nodes if n.tag=="h1" and n.text()==h9.TITLE]).text()
    outer=src.unique([n for n in nodes if n.has("gem-c-govspeak") and not n.hidden])
    root=src.unique([n for n in outer.walk() if n.has("govspeak") and not n.hidden])
    rows=[n.text() for n in root.walk() if n.tag in ("p","li") and not n.hidden]
    dd=[n.text() for n in nodes if n.tag=="dd" and n.has("gem-c-metadata__definition") and not n.hidden]
    need(dd.count(h9.ISSUER)==1 and dd.count("18 November 2026")==1,"Issuer/date drift")
    need(src.unique([n for n in nodes if n.tag=="span" and n.has("gem-c-heading__context") and not n.hidden]).text()=="Press release","Genre drift")
    v,ids=h9.make_view(rows,title,h9.DATE,h9.ISSUER,"Press release")
    return prepare(v,ids)
def prepare(v,ids):
    a,b=tw.prepare(v,ids,h9.VIEW_PIN,completion_cap=old.CAP)
    need(a==old.prepare(tw.iv.prepare(v,ids,h9.VIEW_PIN)[1]),"Prior exact control drift")
    need(b.payload_sha256==CANDIDATE_PIN and len(b.payload)==11806,"Candidate drift")
    return v,ids,a,b
def execute(n,get,request,save):
    need(type(n) is int and old.RESERVE<=n<=pair.MAX_BUDGET,"Admission")
    state={**FLAGS,"version":VERSION,"event":"H9","diagnostic_replay":True,"baseline_rerun":False,
           "historical_control_payload_sha256":old.PAYLOAD_PIN,"candidate_payload_sha256":CANDIDATE_PIN,
           "edition_calendar_day":AS_OF,"model":tw.current.MODEL,"max_completion_tokens":old.CAP,
           "status":"source_reserved","source_requests":0,"attempts_reserved":0,"rows":[],
           "initial_confirmed_planning_budget":n,"reserve_neurons":old.RESERVE,"remaining_planning_estimate":n}
    def persist():save(copy.deepcopy(state))
    persist()
    try:
        state["source_requests"]+=1;persist();src.allowed(*get("https://www.gov.uk/robots.txt"),h9.URL)
        state["source_requests"]+=1;persist();v,ids,a,b=bind(*get(h9.URL))
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,RecursionError,old.p.prior.source.FeedError):
        state["status"]="held_source";persist();return state
    row={"event":"H9","arm":"temporal","payload_sha256":b.payload_sha256,"binding_id":b.binding_id,"payload_bytes":len(b.payload),"outcome":"attempt_reserved"}
    state.update(rows=[row],attempts_reserved=1,status="attempt_reserved");persist()
    usage={}
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>pair.adapter.MAX_RESPONSE:row["outcome"]="response_bound"
        else:
            row.update(raw_response_base64=base64.b64encode(raw).decode(),raw_response_sha256=sha(raw))
            response=tw.current.contract.strict_json(raw.decode())
            usage=pair.compat.response_usage(response)
            row.update(tw.assess(v,ids,h9.VIEW_PIN,AS_OF,b,CANDIDATE_PIN,response,b.binding_id,completion_cap=old.CAP))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    debit=pair.budget_model.debit_for(usage)
    row.update(usage=usage,planning_debit=debit)
    state["remaining_planning_estimate"]=None if debit is None else max(0,n-debit)
    state["status"]=row["status"]=(row["outcome"] if row["outcome"] not in ("structurally_accepted","writer_abstained") else "usage_unverified" if debit is None else "usage_above_reserve" if debit>old.RESERVE else "held_for_semantic_review")
    persist();return state
def public_summary(s):
    # Explicit allowlist; temporal context contains protected verbatim source spans.
    fields=("event","arm","payload_sha256","binding_id","payload_bytes","outcome","error_type","http_status","normalization","context_status","context_error_type","usage","planning_debit","status")
    return {**{k:v for k,v in s.items() if k!="rows"},"rows":[{k:r[k] for k in fields if k in r} for r in s["rows"]]}
def verify_outputs(folder):
    files={n:(folder/n).read_bytes() for n in ("writer-summary.json","writer-private.json")}
    s,p=(json.loads(x) for x in files.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"event":"H9","publication_authorized":False,"files":{n:{"bytes":len(x),"sha256":sha(x)} for n,x in files.items()}},"Manifest drift")
    need(s==public_summary(p) and s["version"]==VERSION and s["event"]=="H9","Projection drift")
    need(all(s[k] is False for k in FLAGS) and s["diagnostic_replay"] is True and s["baseline_rerun"] is False,"Authority drift")
    need(s["historical_control_payload_sha256"]==old.PAYLOAD_PIN and s["candidate_payload_sha256"]==CANDIDATE_PIN and s["max_completion_tokens"]==old.CAP and s["reserve_neurons"]==old.RESERVE,"Binding drift")
    need(s["attempts_reserved"]==len(s["rows"])<=1 and 0<=s["source_requests"]<=2,"Request census")
    for r in p["rows"]:
        need(r["payload_sha256"]==CANDIDATE_PIN and r["arm"]=="temporal","Row drift")
        if "raw_response_base64" in r:
            raw=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(raw)<=pair.adapter.MAX_RESPONSE and sha(raw)==r["raw_response_sha256"],"Response digest")
    return s,p
def main():
    a=argparse.ArgumentParser();a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    need(x.confirmed,"Explicit Free confirmation")
    n=old.budget(x.available_neurons);old.pin_code(Path(__file__).resolve().parent)
    rid,head=old.p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(s):
        p={**s,"run_id":rid,"head_sha":head}
        for name,d in (("writer-summary.json",public_summary(p)),("writer-private.json",p)):old.p.adapter.atomic(x.output/name,d)
        old.p.adapter.atomic(x.output/"manifest.json",{"version":VERSION,"run_id":rid,"head_sha":head,"event":"H9","publication_authorized":False,"files":{name:{"bytes":(x.output/name).stat().st_size,"sha256":sha((x.output/name).read_bytes())} for name in ("writer-summary.json","writer-private.json")}})
    result=execute(n,src.fetch_source,lambda b:old.p.transport.native_request(b,account,token),save)
    verify_outputs(x.output);print(result["status"])
    if result["status"]!="held_for_semantic_review":raise SystemExit(1)
class Tests(unittest.TestCase):
    def test_robots_hold(self):
        calls=[]
        r=execute(3500,lambda u:(calls.append(u) or (b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"})),lambda _:self.fail(),lambda _:None)
        self.assertEqual(len(calls),1);self.assertEqual(r["attempts_reserved"],0)
    def test_budget(self):
        with self.assertRaises(ValueError):execute(3499,lambda _:self.fail(),lambda _:self.fail(),lambda _:None)
    def test_public_context_redaction(self):
        r=public_summary({"rows":[{"context":{"span":"private"},"decoded":{"watch":[]},"context_status":"declared_bound","draft":"private","raw_response_base64":"private"}]})
        self.assertEqual(r["rows"],[{"context_status":"declared_bound"}])
    def test_cap_identity(self):
        v=tw.temporal.fixture();pin=sha(canonical(v))
        a,b=tw.prepare(v,[],pin,completion_cap=10000)
        cfg,_=tw.iv.payload_parts(b,tw.PROMPT)
        self.assertEqual(cfg["max_completion_tokens"],10000)
        res=tw.current.Tests().response(tw.current.Tests().draft(temporal_context=[]))
        self.assertEqual(tw.assess(v,[],pin,AS_OF,b,b.payload_sha256,res,b.binding_id,completion_cap=10000)["outcome"],"structurally_accepted")
        self.assertEqual(tw.assess(v,[],pin,AS_OF,b,b.payload_sha256,res,b.binding_id)["outcome"],"invalid_response")
    def test_no_retry(self):
        from types import SimpleNamespace
        b=SimpleNamespace(event="H9",payload_sha256=CANDIDATE_PIN,binding_id="x",payload=b"x")
        calls=[]
        def req(x):calls.append(x);raise URLError("test")
        with patch(__name__+".bind",return_value=(None,[],None,b)):
            r=execute(3500,lambda _:(b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}),req,lambda _:None)
        self.assertEqual(len(calls),1);self.assertEqual(r["status"],"transport_failure")
if __name__=="__main__":main()
