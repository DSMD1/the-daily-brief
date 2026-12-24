"""V58.7.2 bounded live Writer comparison for exact fictional benchmark.
No publisher requests, no Fidelity, no retries/fallback. Owner dispatch required.
"""
import argparse
import base64
import json
import os
import secrets
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
from unittest.mock import patch

import test_writer_controlled_benchmark as prep

VERSION = "58.7.2"
PLAN_PIN = "1014bad387b5e5e098655868d3b67fb10c67955f91a37ca571a1400cb292c198"
MODEL = prep.contract.live.MODEL
LIMIT = 4
MAX_RESPONSE = 2_000_000
ORDER = prep.ORDER
need, sha, canonical = prep.need, prep.sha, prep.canonical
USAGE = {"promptTokenCount", "candidatesTokenCount", "totalTokenCount", "thoughtsTokenCount",
         "cachedContentTokenCount", "toolUsePromptTokenCount"}

def preflight(root=prep.ROOT):
    raw = (root/"frozen-plan.json").read_bytes()
    need(sha(raw)==PLAN_PIN, "Frozen plan changed")
    plan=prep.contract.strict_json(raw.decode())
    cases=prep.prepare(*prep.load(root))
    need(prep.make_plan(cases)==plan and plan["model"]==MODEL and
         plan["planned_attempt_ceiling"]==LIMIT and plan["model_requests_authorized"] is False,
         "Frozen plan replay mismatch")
    return cases,plan

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def request_once(binding,key):
    """Exactly one POST, no redirect/retry or other model; private raw bytes retained."""
    need(bool(key),"Missing Gemini key")
    req=Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                data=binding.payload,headers={"Content-Type":"application/json","x-goog-api-key":key},method="POST")
    with build_opener(NoRedirect()).open(req,timeout=90) as response:
        raw=response.read(MAX_RESPONSE+1)
    return raw

def labels():
    rng=secrets.SystemRandom()
    return {e:dict(zip(("A","B"),rng.sample([prep.BASE,prep.NEW],2))) for e in prep.EVENTS}

def blind_pairs(rows,key):
    result=[]
    for e in prep.EVENTS:
        found={r["arm"]:r for r in rows if r["event"]==e and r["outcome"]=="structurally_accepted"}
        if set(found)=={prep.BASE,prep.NEW}:
            result.append({"event":e,"drafts":[{"label":label,"draft":found[arm]["draft"],
                         "draft_sha256":sha(canonical(found[arm]["draft"]))}
                         for label,arm in sorted(key[e].items())]})
    return result

def execute(cases,plan,request,save,wait=lambda:None):
    # Verify again immediately before attempting requests; no arbitrary payload.
    need(prep.make_plan(cases)==plan and sha((prep.ROOT/"frozen-plan.json").read_bytes())==PLAN_PIN,
         "Plan mismatch before execution")
    key=labels()
    rows=[]; stop="not_started"
    save(rows,key,stop)
    for idx,(event,arm) in enumerate(ORDER):
        b=cases[event]["pair"][arm]
        pinned=plan["bindings"][idx]
        need(idx<LIMIT and pinned["event"]==event and pinned["arm"]==arm and
             pinned["payload_sha256"]==b.payload_sha256==sha(b.payload) and
             pinned["binding_id"]==b.binding_id and pinned["payload_bytes"]==len(b.payload),
             "Request binding mismatch")
        if idx:wait()
        row={**pinned,"attempt":idx+1,"outcome":"attempt_reserved"}
        rows.append(row)
        # Save intent before request; process interruption does not imply no charge.
        save(rows,key,"attempt_reserved")
        start=time.monotonic()
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>MAX_RESPONSE:
                row["outcome"]="response_bound";stop="response_bound"
            else:
                row["raw_response_base64"]=base64.b64encode(raw).decode("ascii")
                row["raw_response_sha256"]=sha(raw)
                try:
                    response=prep.contract.strict_json(raw.decode("utf-8"))
                    usage=response.get("usageMetadata",{})
                    row["usage"]={k:v for k,v in usage.items() if k in USAGE and type(v) is int and v>=0} if isinstance(usage,dict) else {}
                    row.update(prep.contract.evaluate(b,response,b.binding_id))
                except (ValueError,TypeError,AttributeError,UnicodeError):
                    row["outcome"]="invalid_response"
                stop="complete" if row["outcome"]=="structurally_accepted" else "invalid_response"
        except HTTPError as e:
            row.update(outcome="http_error",http_status=e.code);stop="http_error"
        except (URLError,TimeoutError,OSError):
            row["outcome"]="transport_failure";stop="transport_failure"
        except Exception:
            row["outcome"]="local_error";stop="local_error"
        row["seconds"]=round(time.monotonic()-start,3)
        save(rows,key,stop if stop!="complete" or idx==LIMIT-1 else "in_progress")
        if stop!="complete":break
    return rows,key,stop

def summary(rows,key,stop,run_id,head):
    return {"version":VERSION,"scope":"fictional_paired_writer_only","run_id":run_id,"head_sha":head,
        "frozen_plan_sha256":PLAN_PIN,"model":MODEL,"request_ceiling":LIMIT,
        "attempts_reserved":len(rows),"completed_responses":sum(r["outcome"]=="structurally_accepted" for r in rows),
        "matched_pairs":len(blind_pairs(rows,key)),"stop":stop,"publisher_requests":0,
        "fidelity_executed":False,"semantic_evaluation_complete":False,"publication_authorized":False,
        "billing_verified":False,
        "rows":[{k:r[k] for k in ("event","arm","attempt","payload_sha256","binding_id","outcome","http_status","seconds","usage") if k in r} for r in rows]}

def atomic(path,data):
    tmp=path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n")
    os.replace(tmp,path)

def run(output,confirmed,reservation):
    need(confirmed,"Explicit free-tier and fictional data-use confirmation required")
    run_id=os.environ.get("GITHUB_RUN_ID","")
    head=os.environ.get("GITHUB_SHA","")
    need(run_id.isdigit() and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         reservation.read_text().strip()==run_id,"Fresh reserved workflow required")
    key=os.environ.get("GEMINI_API_KEY")
    need(bool(key),"Missing Gemini key")
    cases,plan=preflight()
    output.mkdir(parents=True,exist_ok=False)
    def save(rows,mapping,stop):
        s=summary(rows,mapping,stop,run_id,head)
        atomic(output/"reader-label-key.json",{"version":VERSION,"labels":mapping})
        atomic(output/"reader-draft-pairs.json",{"version":VERSION,"pairs":blind_pairs(rows,mapping),
                                               "fictional":True,"publication_authorized":False})
        atomic(output/"paired-review.json",{"summary":s,"rows":rows})
        atomic(output/"paired-summary.json",s)
    rows,mapping,stop=execute(cases,plan,lambda b:request_once(b,key),save,lambda:time.sleep(15))
    print("Fictional paired Writer attempts:",len(rows),"stop:",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def setUp(self):
        self.cases,self.plan=preflight()
        self.calls=[];self.snap=[]
    def simulate(self,responses):
        def req(b):
            self.calls.append(b)
            r=responses[len(self.calls)-1]
            if isinstance(r,Exception):raise r
            return r
        return execute(self.cases,self.plan,req,lambda r,k,s:self.snap.append((len(r),s)))
    def good(self):
        return json.dumps(prep.contract.Tests().response()).encode()
    def test_four_frozen_calls(self):
        rows,key,stop=self.simulate([self.good()]*4)
        self.assertEqual(stop,"complete");self.assertEqual(len(rows),4)
        self.assertEqual([sha(b.payload) for b in self.calls],[r["payload_sha256"] for r in self.plan["bindings"]])
        self.assertEqual(len(blind_pairs(rows,key)),2)
    def test_attempt_saved_before_each_call(self):
        self.simulate([self.good()]*4)
        self.assertEqual([n for n,s in self.snap if s=="attempt_reserved"],[1,2,3,4])
    def test_http_stop_first(self):
        rows,key,stop=self.simulate([HTTPError("https://example.invalid",503,"",{},None)])
        self.assertEqual(stop,"http_error");self.assertEqual(len(self.calls),1)
    def test_transport_stop_after_pair(self):
        rows,key,stop=self.simulate([self.good(),self.good(),URLError("timeout")])
        self.assertEqual(stop,"transport_failure");self.assertEqual(len(blind_pairs(rows,key)),1)
    def test_invalid_no_retry(self):
        rows,key,stop=self.simulate([b'{"broken":true}'])
        self.assertEqual(stop,"invalid_response");self.assertEqual(len(self.calls),1)
        self.assertEqual(base64.b64decode(rows[0]["raw_response_base64"]),b'{"broken":true}')
    def test_bad_json(self):
        rows,_,stop=self.simulate([b'{"x":'])
        self.assertEqual(stop,"invalid_response");self.assertEqual(rows[0]["raw_response_sha256"],sha(b'{"x":'))
    def test_wrong_shape_stops(self):
        rows,_,stop=self.simulate([json.dumps({"candidates":[]}).encode()])
        self.assertEqual(stop,"invalid_response");self.assertEqual(len(rows),1)
    def test_oversized_stops(self):
        rows,_,stop=self.simulate([b'x'*(MAX_RESPONSE+1)])
        self.assertEqual(stop,"response_bound");self.assertNotIn("raw_response_base64",rows[0])
    def test_plan_mismatch_zero_calls(self):
        self.plan["bindings"][0]["payload_sha256"]="bad"
        with self.assertRaises(ValueError):self.simulate([])
        self.assertEqual(self.calls,[])
    def test_blind_output_no_labels_key(self):
        rows,key,stop=self.simulate([self.good()]*4)
        self.assertNotIn("D_star",json.dumps(blind_pairs(rows,key)))
        self.assertNotIn("D_integrated",json.dumps(blind_pairs(rows,key)))
    def test_public_summary_omits_content(self):
        rows,key,stop=self.simulate([self.good()]*4)
        s=summary(rows,key,stop,"1","abc")
        self.assertNotIn("raw_response",json.dumps(s));self.assertNotIn("full_story",json.dumps(s))
        self.assertFalse(s["billing_verified"]);self.assertFalse(s["publication_authorized"])
    def test_no_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,None,None,"https://example.invalid"))
    def test_provider_exact_post(self):
        b=self.cases[ORDER[0][0]]["pair"][ORDER[0][1]]
        with patch(__name__+".build_opener") as mock:
            mock.return_value.open.return_value.__enter__.return_value.read.return_value=self.good()
            self.assertEqual(request_once(b,"fixture-key"),self.good())
            req=mock.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent")
            self.assertEqual(req.data,b.payload);self.assertEqual(req.get_method(),"POST")
            self.assertEqual(mock.return_value.open.call_count,1)
    def test_unconfirmed_zero_calls(self):
        with patch(__name__+".request_once") as mock:
            with self.assertRaises(ValueError):run(Path("unused"),False,Path("unused"))
            mock.assert_not_called()
    def test_wrong_reservation_zero_calls(self):
        with patch.dict(os.environ,{"GITHUB_RUN_ID":"1","GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1"}):
            with patch(__name__+".request_once") as mock:
                with self.assertRaises(ValueError):run(Path("unused"),True,Path("unused"))
                mock.assert_not_called()
    def test_stop_on_failed_save_before_request(self):
        with self.assertRaises(OSError):
            execute(self.cases,self.plan,lambda b:self.calls.append(b),lambda *x:(_ for _ in ()).throw(OSError()))
        self.assertEqual(self.calls,[])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true")
    p.add_argument("--reservation",type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    if args.self_test:
        unittest.main(argv=[__file__])
    elif args.preflight:
        preflight();print("Frozen fictional plan verified; no calls")
    else:
        need(args.output is not None and args.reservation is not None,"Run paths required")
        run(args.output,args.confirmed,args.reservation)

if __name__=="__main__":main()
