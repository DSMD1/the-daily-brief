"""V59.7.9b: unchanged edition-aware five-field Writer, two factual-reference cases.
Original narrative transfer not established; no source fetch, A/B or publication.
"""
import argparse,base64,copy,json,os,re,unittest,tempfile
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_integrated_fidelity_cohort as cohort
import test_edition_awareness as ea
import test_editorial_depth_h9_budget_live as prior

VERSION="59.7.9b"
PARENT="52667041086"
PARENT_SHA="c76ea7900222960b55f54af6e18e7e5f7dccec4f"
NOTES_SHA="039382f092f33497de7c84a772b6f9844e568655"
DAY="2026-12-30"
ORDER=("M1","M2")
RESERVE=3500
CAP=10000
current,iv=ea.current,ea.iv
need,sha,canonical=ea.need,ea.sha,ea.canonical
pair=prior.pair
FLAGS={**prior.FLAGS,"relevance_authorized":False}
SOURCE_TITLES=("《2024年食物內防腐劑（修訂）規例》過渡期今日結束","700 Ukrainian POWs to return home in Dec. 30 exchange, top negotiator says")
# Literal payload digests filled from the reviewed private notes, never from model output.
PINS=(('M1', '244313f33b483d8e9bcc658f47b19385067f671ab43daf416ddff8b72f225011', 6050), ('M2', 'f84166cc9c54c333f5110429447175c37ddbbf4d639bd96b156cdb98c50230be', 6168))

def verify_code(root):
    prior.pin_code(root)
    for name,pin in {"test_integrated_fidelity_cohort.py":"047e602bbc19b4b861219d8628b604b091de7575",
                     "test_edition_awareness.py":"e4dfe4c6c517459fda0968651e6216a659869796"}.items():
        need(cohort.base.blob((root/name).read_bytes())==pin,"Dependency drift")

def read_notes(folder):
    p,s=cohort.verify_outputs(folder)
    need(cohort.base.blob((folder/"discovery-private.json").read_bytes())==PARENT_SHA and p["run_id"]==PARENT and p["exact_scope_matches"]==2,"Prior result drift")
    raw=(folder/"factual-notes.json").read_bytes();need(cohort.base.blob(raw)==NOTES_SHA,"Note digest")
    n=json.loads(raw)
    need(n["version"]==VERSION and n["parent_run"]==PARENT and n["parent_private_blob"]==PARENT_SHA and n["reference_blob"]==cohort.PINS["editorial-reference.json"] and n["selection_blob"]==cohort.PINS["prospective-selection.json"] and n["edition_day"]==DAY,"Parent binding")
    need(not any(n[k] for k in ("publication_authorized","rank_authorized","model_authorized")),"Note authority")
    need(tuple(r["event"] for r in n["cases"])==ORDER and n["held"]==[{"event":"M3","reason":"headline_unconfirmed"}],"Case drift")
    for r,e in zip(n["cases"],p["cases"][:2]):
        need(r["event"]==e["id"] and r["url"]==e["target"] and e["status"]=="exact_desk_scope_observed" and r["lane"]=="factual_reference","Case evidence")
    need(p["cases"][2]["reason"]=="headline_unconfirmed","Prior hold drift")
    return n["cases"]

def make(r):
    event=r["event"];sid=event+"-S1";idx=ORDER.index(event)
    notes=r["notes"];need(len(notes)==5 and all(x["role"] in ("core_candidate","detail_candidate","reader_candidate","context_candidate") and x["locator"].startswith("paragraph") for x in notes),"Note shape")
    material=[{"unit_id":f"{sid}-P{i}","source_id":sid,"text":x["text"],"candidate_roles":[x["role"]],"qualifications":["獨立撰寫的事實筆記，並非原文或獨立查證。"]} for i,x in enumerate(notes,1)]
    meta={"unit_id":sid+"-P6","source_id":sid,"text":r["issuer"],"candidate_roles":["context_candidate"],"qualifications":["來源身份，並非事件證據。"]}
    v={"id":event,"original_event":r["title"],"sources":[{"source_id":sid,"publisher":r["publisher"],"title":SOURCE_TITLES[idx],"published_at":r["date"],"url":r["url"]}],
       "evidence":material+[meta],"editorial_cautions":["本次只有已審閱事實筆記，並非直接閱讀原文；保留消息歸因及資料日期，不代表獨立查證。"]}
    _,a=current.build(v,"factual_reference",[meta["unit_id"]])
    cfg,source=iv.payload_parts(a,current.PROMPT)
    need(cfg["max_completion_tokens"]==12000,"Prior cap drift")
    cfg["max_completion_tokens"]=CAP
    payload=canonical({**cfg,"messages":[{"role":"user","content":ea.prompt(DAY)+iv.DELIMITER+source}]})
    d=sha(payload);b=replace(a,payload=payload,payload_sha256=d,binding_id=current.identity(event,a.lane,d))
    actual_cfg,actual_source=iv.payload_parts(b,ea.prompt(DAY))
    need(actual_cfg==cfg and actual_source==source and len(payload)<=12000,"Prompt/source/config drift")
    return b

def bind(folder):
    bs=tuple(make(r) for r in read_notes(folder))
    need(tuple((b.event,b.payload_sha256,len(b.payload)) for b in bs)==PINS,"Pinned input drift")
    return bs

def budget(value):
    need(isinstance(value,str) and re.fullmatch(r"[0-9]{4,5}",value) and 7000<=int(value)<=10000,"Confirm actual remaining 7000–10000 Free Neurons")
    return int(value)

def execute(bs,n,request,save):
    need(tuple((b.event,b.payload_sha256,len(b.payload)) for b in bs)==PINS and 7000<=n<=10000,"Admission")
    p={**FLAGS,"version":VERSION,"parent_run":PARENT,"notes_blob":NOTES_SHA,"edition_day":DAY,"model":current.MODEL,"max_completion_tokens":CAP,
        "source_requests":0,"held":[{"event":"M3","reason":"headline_unconfirmed"}],"attempts_reserved":0,"rows":[],"initial_confirmed_planning_budget":n,"reserve_neurons":RESERVE,
        "remaining_planning_estimate":n,"status":"ready"}
    def persist():save(copy.deepcopy(p))
    persist()
    for b in bs:
        if p["remaining_planning_estimate"] is None or p["remaining_planning_estimate"]<RESERVE:
            p["status"]="budget_hold";persist();break
        r={"event":b.event,"lane":b.lane,"payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload),"binding_id":b.binding_id,"outcome":"attempt_reserved"}
        p["rows"].append(r);p["attempts_reserved"]+=1;p["status"]="attempt_reserved";persist()
        usage={}
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>pair.adapter.MAX_RESPONSE:r["outcome"]="response_bound"
            else:
                r.update(raw_response_base64=base64.b64encode(raw).decode(),raw_response_sha256=sha(raw))
                response=current.contract.strict_json(raw.decode())
                usage=pair.compat.response_usage(response)
                r.update(current.evaluate(b,response,b.binding_id))
        except HTTPError as e:r.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):r["outcome"]="transport_failure"
        except (ValueError,KeyError,TypeError,UnicodeError,AttributeError,IndexError):r["outcome"]="invalid_response"
        except Exception:r["outcome"]="local_error"
        debit=pair.budget_model.debit_for(usage)
        r.update(usage=usage,planning_debit=debit)
        p["remaining_planning_estimate"]=None if debit is None else max(0,p["remaining_planning_estimate"]-debit)
        r["status"]=r["outcome"] if r["outcome"] not in ("structurally_accepted","writer_abstained") else "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review"
        p["status"]=r["status"];persist()
        if r["status"]!="held_for_semantic_review":break
    if len(p["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in p["rows"]):
        p["status"]="cohort_held_for_semantic_review";persist()
    return p

def public(p):
    fields=("event","lane","payload_sha256","payload_bytes","binding_id","outcome","normalization","http_status","error_type","usage","planning_debit","status")
    return {**p,"rows":[{k:r[k] for k in fields if k in r} for r in p["rows"]]}

def save(folder,p):
    for name,data in (("writer-summary.json",public(p)),("writer-private.json",p)):
        prior.p.adapter.atomic(folder/name,data)
    prior.p.adapter.atomic(folder/"manifest.json",{"version":VERSION,"run_id":p["run_id"],"head_sha":p["head_sha"],"publication_authorized":False,
        "files":{f:{"bytes":(folder/f).stat().st_size,"sha256":sha((folder/f).read_bytes())} for f in ("writer-summary.json","writer-private.json")}})

def verify_outputs(folder):
    files={f:(folder/f).read_bytes() for f in ("writer-summary.json","writer-private.json")}
    s,p=map(json.loads,files.values())
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":p["run_id"],"head_sha":p["head_sha"],"publication_authorized":False,"files":{f:{"bytes":len(b),"sha256":sha(b)} for f,b in files.items()}},"Manifest")
    need(s==public(p) and p["version"]==VERSION and p["parent_run"]==PARENT and p["notes_blob"]==NOTES_SHA and p["edition_day"]==DAY,"Projection")
    need(all(p[k] is False for k in FLAGS) and p["source_requests"]==0 and p["held"]==[{"event":"M3","reason":"headline_unconfirmed"}],"Authority")
    need(p["attempts_reserved"]==len(p["rows"])<=2 and tuple((r["event"],r["payload_sha256"],r["payload_bytes"]) for r in p["rows"])==PINS[:len(p["rows"])],"Request census")
    for r in p["rows"]:
        need(r["lane"]=="factual_reference","Lane drift")
        if "raw_response_base64" in r:need(sha(base64.b64decode(r["raw_response_base64"],validate=True))==r["raw_response_sha256"],"Raw digest")
    return s,p

def main():
    a=argparse.ArgumentParser();a.add_argument("--input",type=Path);a.add_argument("--output",type=Path);a.add_argument("--reservation",type=Path);a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--verify",type=Path);x=a.parse_args()
    verify_code(Path(__file__).resolve().parent)
    if x.verify:verify_outputs(x.verify);return
    bs=bind(x.input)
    if not x.output and not x.reservation:return
    need(x.confirmed and x.output and x.reservation,"Explicit Free admission");n=budget(x.available_neurons)
    rid,head=prior.p.prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    result=execute(bs,n,lambda b:prior.p.transport.native_request(b,account,token),lambda p:save(x.output,{**p,"run_id":rid,"head_sha":head}))
    verify_outputs(x.output);print(result["status"])

class Tests(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(budget("8500"),8500)
        for x in ("6999","10001","7000.0"):
            with self.assertRaises(ValueError):budget(x)
    def fake(self):
        from types import SimpleNamespace
        return tuple(SimpleNamespace(event=e,lane="factual_reference",payload_sha256=h,payload=b"x"*n,binding_id=e) for e,h,n in PINS)
    def test_two_calls_and_hold(self):
        bs=self.fake();calls=[]
        with patch.object(current,"evaluate",return_value={"outcome":"structurally_accepted","draft":"private"}),patch.object(pair.compat,"response_usage",return_value={}),patch.object(pair.budget_model,"debit_for",return_value=600):
            p=execute(bs,7000,lambda b:(calls.append(b) or b"{}"),lambda _:None)
        self.assertEqual(calls,list(bs));self.assertEqual(p["status"],"cohort_held_for_semantic_review");self.assertEqual(p["remaining_planning_estimate"],5800)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);save(path,{**p,"run_id":"1","head_sha":"a"*40});s,_=verify_outputs(path);self.assertNotIn("draft",s["rows"][0])
    def test_stop_unknown_usage(self):
        bs=self.fake();calls=[]
        with patch.object(current,"evaluate",return_value={"outcome":"structurally_accepted"}),patch.object(pair.compat,"response_usage",return_value={}),patch.object(pair.budget_model,"debit_for",return_value=None):
            p=execute(bs,7000,lambda b:(calls.append(b) or b"{}"),lambda _:None)
        self.assertEqual(calls,list(bs[:1]));self.assertEqual(p["status"],"usage_unverified")
if __name__=="__main__":main()
