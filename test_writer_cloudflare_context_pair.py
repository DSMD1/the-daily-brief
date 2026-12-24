"""V58.9.2: fixed real-source pair on one candidate Cloudflare-hosted model.
No publisher access, Gemini, model switching, retries, routing or publication.
"""
import argparse
import base64
import json
import os
import re
import secrets
import time
import unittest
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from unittest.mock import patch

import test_writer_single_event_contract as contract
from test_writer_controlled_benchmark_live import NoRedirect, atomic

VERSION = "58.9.2"
SOURCE_RUN = "51612403719"
SOURCE_HEAD = "0ec194ec40fd8e9bbd544024e213f9c245222ad8"
EVENT = "UK-HOUSING-20261217"
MODEL = "@cf/qwen/qwen3.8-27b"
PROVIDER = "cloudflare_workers_ai_direct"
ARMS = ("baseline", "context")
LIMIT = 2
MAX_RESPONSE = 1_000_000
MAX_TOKENS = 12000
PINS = {
    "manifest.json": "0ae2deb3f95b23486960331ebb80f4b57769d0d9386aff44c3631eae09862750",
    "summary.json": "5afbc547ec8cc6a514dd5bc54937ebf1e0f1cde66e33304271bdd20033b7a88d",
    "source-pair-private.json": "1a52106eaef1a583c921c9bc7c1d944d60992b32829fef7ba0e02857fdf247c1",
}
CANDIDATE_PINS = (
    ("b4185c1ae0e18feb500c1d909a61458fa5e7312cb88fbad29ea7361a428eb7a6", "2987228d152c0c7b559bb695738c2dae9058a497ab3464802d2b87630e7a61d7"),
    ("d2a4d2f9d5cbfbe390b99b58ba5e0a8f627f37e038455c18607404564607ef89", "6399f9221c0cfeb540123c7cc2e7938ef1f372fcf7f77ca341193883354d9c89"),
)
need, sha, canonical = contract.need, contract.sha, contract.canonical

@dataclass(frozen=True)
class Candidate:
    arm: str
    original: contract.Binding
    payload: bytes
    payload_sha256: str
    binding_id: str

def from_original(arm, original):
    need(arm in ARMS and original.arm=="D_star" and sha(original.payload)==original.payload_sha256,
         "Original D binding required")
    data=contract.strict_json(original.payload.decode())
    need(data["generationConfig"]=={"responseMimeType":"application/json","temperature":0.2,"maxOutputTokens":MAX_TOKENS},
         "Original D configuration drift")
    text=data["contents"][0]["parts"][0]["text"]
    # Model-specific JSON mode is not established; existing D prompt requests only JSON.
    # Same settings between arms; reasoning_effort is a candidate-specific resource choice.
    req={"model":MODEL,"messages":[{"role":"user","content":text}],"temperature":0.2,
         "max_completion_tokens":MAX_TOKENS,"reasoning_effort":"low","n":1,
         "stream":False,"store":False}
    payload=canonical(req);digest=sha(payload)
    binding=sha(canonical({"version":VERSION,"provider":PROVIDER,"model":MODEL,"arm":arm,
                           "original_d_binding_id":original.binding_id,"payload_sha256":digest}))
    return Candidate(arm,original,payload,digest,binding)

def load_pair(root):
    docs={}
    for name,digest in PINS.items():
        raw=(root/name).read_bytes()
        need(sha(raw)==digest,"Archived input pin mismatch")
        docs[name]=(raw,contract.strict_json(raw.decode()))
    manifest=docs["manifest.json"][1]
    need(manifest["run_id"]==SOURCE_RUN and manifest["head_sha"]==SOURCE_HEAD and
         manifest["model_requests"]==0 and manifest["publication_authorized"] is False,"Source manifest identity")
    for name in ("summary.json","source-pair-private.json"):
        raw=docs[name][0];meta=manifest["files"][name]
        need(meta["sha256"]==sha(raw) and meta["bytes"]==len(raw),"Manifest replay")
    s=docs["summary.json"][1];d=docs["source-pair-private.json"][1]
    need(s==d["summary"] and s["version"]=="58.9.1" and s["event"]==EVENT and s["source_acquisition_complete"] is True
         and s["model_requests"]==0 and s["model_requests_authorized"] is False and
         s["publication_authorized"] is False,"Source packet scope")
    need(tuple(r["arm"] for r in s["arms"])==ARMS and set(d["views"])==set(ARMS),"Pair identity")
    a,b=(d["views"][arm] for arm in ARMS)
    need(len(a["sources"])==1 and len(b["sources"])==2 and len(a["evidence"])==6 and len(b["evidence"])==8
         and a["sources"]==b["sources"][:1] and a["evidence"]==b["evidence"][:6]
         and all(a[k]==b[k] for k in a.keys()-{"sources","evidence"}),"Baseline equality")
    result=[]
    for row in s["arms"]:
        original=contract.build(EVENT,"D_star",d["views"][row["arm"]])
        need(original.payload_sha256==row["payload_sha256"] and original.binding_id==row["binding_id"]
             and len(original.payload)==row["payload_bytes"],"Original D binding replay")
        result.append(from_original(row["arm"],original))
    return tuple(result)

def row_metadata(b):
    return {"arm":b.arm,"event":b.original.event,"original_d_payload_sha256":b.original.payload_sha256,
            "original_d_binding_id":b.original.binding_id,"candidate_payload_sha256":b.payload_sha256,
            "candidate_binding_id":b.binding_id,"payload_bytes":len(b.payload)}

def preflight(root):
    pair=load_pair(root)
    need(tuple(b.arm for b in pair)==ARMS,"Invalid arm order")
    need(tuple((b.payload_sha256,b.binding_id) for b in pair)==CANDIDATE_PINS,"Frozen candidate bindings drift")
    a,b=(contract.strict_json(x.payload.decode()) for x in pair)
    identical_a={k:v for k,v in a.items() if k!="messages"}
    identical_b={k:v for k,v in b.items() if k!="messages"}
    need(identical_a==identical_b,"Candidate config mismatch")
    return pair

def request_once(b,account,token):
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing/invalid Workers AI credentials")
    need(from_original(b.arm,b.original)==b,"Candidate binding drift")
    url=f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
    req=Request(url,data=b.payload,headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with build_opener(NoRedirect()).open(req,timeout=150) as response:
        raw=response.read(MAX_RESPONSE+1)
    return raw

def assess(b,response,observed_binding):
    """Validate native reply and reuse the existing editorial validator without a synthetic Gemini envelope."""
    try:
        need(from_original(b.arm,b.original)==b and observed_binding==b.binding_id,"Candidate request correlation")
        need(response.get("model")==MODEL,"Returned model identity mismatch")
        choices=response["choices"]
        need(isinstance(choices,list) and len(choices)==1,"Wrong candidate count")
        c=choices[0];need(c.get("finish_reason")=="stop","Incomplete response")
        msg=c["message"];need(msg.get("role")=="assistant" and not msg.get("tool_calls") and not msg.get("function_call")
                               and not msg.get("refusal"),"Unexpected message")
        content=msg["content"];need(isinstance(content,str),"Missing final text")
        parsed=contract.strict_json(content)
        need(isinstance(parsed,dict) and set(parsed)==contract.FIELDS,"Wrong original D output fields")
        draft=contract.live.writer.validate({"stories":[{"id":b.original.event,**parsed}]},b.original.event)
        return {"outcome":"structurally_accepted","draft":draft,"decoded":parsed,"semantic_evaluation_complete":False,
                "publication_authorized":False}
    except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
        return {"outcome":"invalid_response","error_type":type(e).__name__,"semantic_evaluation_complete":False,
                "publication_authorized":False}

def usage_metrics(r):
    u=r.get("usage")
    if not isinstance(u,dict):return {}
    keys=("prompt_tokens","completion_tokens","total_tokens")
    out={k:u[k] for k in keys if type(u.get(k)) is int and u[k]>=0}
    d=u.get("completion_tokens_details")
    if isinstance(d,dict) and type(d.get("reasoning_tokens")) is int and d["reasoning_tokens"]>=0:
        out["reasoning_tokens"]=d["reasoning_tokens"]
    if "prompt_tokens" in out and "completion_tokens" in out:
        # Published 40909 neurons/M input and 290909/M output; estimate, not charged usage.
        out["estimated_neurons"]=round((40909*out["prompt_tokens"]+290909*out["completion_tokens"])/1_000_000,2)
    return out

def blind_drafts(rows,key):
    found={r["arm"]:r for r in rows if r["outcome"]=="structurally_accepted"}
    return [{"label":label,"draft":found[arm]["draft"],"draft_sha256":sha(canonical(found[arm]["draft"]))}
            for label,arm in sorted(key.items()) if set(found)==set(ARMS)]

def execute(pair,request,save):
    need(tuple(x.arm for x in pair)==ARMS and all(from_original(b.arm,b.original)==b for b in pair),"Pair integrity")
    key=dict(zip(("A","B"),secrets.SystemRandom().sample(list(ARMS),2)))
    rows=[];stop="not_started";save(rows,key,stop)
    for i,b in enumerate(pair):
        need(i<LIMIT,"Request ceiling")
        row={**row_metadata(b),"attempt":i+1,"outcome":"attempt_reserved"}
        rows.append(row);save(rows,key,"attempt_reserved")
        start=time.monotonic()
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>MAX_RESPONSE:
                row["outcome"]="response_bound"
            else:
                row["raw_response_base64"]=base64.b64encode(raw).decode("ascii")
                row["raw_response_sha256"]=sha(raw)
                r=contract.strict_json(raw.decode("utf-8"))
                row["usage"]=usage_metrics(r)
                row.update(assess(b,r,b.binding_id))
        except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,TypeError,AttributeError,UnicodeError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        row["seconds"]=round(time.monotonic()-start,3)
        stop="complete" if row["outcome"]=="structurally_accepted" else row["outcome"]
        save(rows,key,"in_progress" if stop=="complete" and i==0 else stop)
        if stop!="complete":break
    return rows,key,stop

def run(root,out,reservation,confirmed):
    rid=os.environ.get("GITHUB_RUN_ID","")
    need(confirmed and rid.isdigit() and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text().strip()==rid,
         "Confirmed free account/use scope and fresh private reservation required")
    account=os.environ.get("CLOUDFLARE_ACCOUNT_ID","")
    token=os.environ.get("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    pair=preflight(root)
    out.mkdir(parents=True,exist_ok=False)
    def save(rows,key,stop):
        summary={"version":VERSION,"source_run":SOURCE_RUN,"source_pair_sha256":PINS["source-pair-private.json"],
                 "run_id":rid,"head_sha":os.environ.get("GITHUB_SHA"),"provider":PROVIDER,"model":MODEL,
                 "request_ceiling":LIMIT,"attempts_reserved":len(rows),"complete_responses":sum(x["outcome"]=="structurally_accepted" for x in rows),
                 "stop":stop,"publisher_requests":0,"gemini_requests":0,"billing_verified":False,
                 "semantic_evaluation_complete":False,"publication_authorized":False,
                 "rows":[{k:v for k,v in x.items() if k not in {"raw_response_base64","raw_response_sha256","draft","decoded"}} for x in rows]}
        atomic(out/"reader-label-key.json",{"version":VERSION,"labels":key})
        atomic(out/"reader-draft-pairs.json",{"version":VERSION,"drafts":blind_drafts(rows,key),"publication_authorized":False})
        atomic(out/"paired-review.json",{"summary":summary,"rows":rows})
        atomic(out/"paired-summary.json",summary)
    rows,key,stop=execute(pair,lambda b:request_once(b,account,token),save)
    print("Candidate attempts:",len(rows),"stop:",stop,flush=True)
    if stop!="complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def setUp(self):
        t=contract.Tests();v=t.view(EVENT)
        self.pair=tuple(from_original(a,contract.build(EVENT,"D_star",v)) for a in ARMS)
        self.calls=[];self.saved=[]
    def good(self):
        return {"model":MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":json.dumps(contract.Tests().draft())}}],
                "usage":{"prompt_tokens":100,"completion_tokens":200,"total_tokens":300}}
    def simulate(self,rs):
        def req(b):
            self.calls.append(b);r=rs[len(self.calls)-1]
            if isinstance(r,Exception):raise r
            return r
        return execute(self.pair,req,lambda rows,key,stop:self.saved.append((len(rows),stop)))
    def test_exact_original_prompt(self):
        for b in self.pair:
            old=json.loads(b.original.payload);new=json.loads(b.payload)
            self.assertEqual(old["contents"][0]["parts"][0]["text"],new["messages"][0]["content"])
            self.assertEqual(new["temperature"],0.2);self.assertEqual(new["max_completion_tokens"],12000)
            self.assertFalse(new["store"]);self.assertFalse(new["stream"]);self.assertNotIn("tools",new)
    def test_valid(self):
        b=self.pair[0];r=assess(b,self.good(),b.binding_id)
        self.assertEqual(r["outcome"],"structurally_accepted");self.assertEqual(r["draft"]["id"],EVENT)
    def test_wrong_model(self):
        b=self.pair[0];r=self.good();r["model"]="other"
        self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_wrong_binding(self):
        b,c=self.pair
        self.assertEqual(assess(b,self.good(),c.binding_id)["outcome"],"invalid_response")
    def test_truncated(self):
        b=self.pair[0];r=self.good();r["choices"][0]["finish_reason"]="length"
        self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_no_json_repair(self):
        b=self.pair[0];r=self.good();r["choices"][0]["message"]["content"]="```json\n"+r["choices"][0]["message"]["content"]+"\n```"
        self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_extra_fields_and_tool_calls(self):
        b=self.pair[0];r=self.good();r["choices"][0]["message"]["tool_calls"]=[{}]
        self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
        r=self.good();r["choices"][0]["message"]["content"]='{"id":"foreign"}'
        self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_duplicate_and_nonfinite_rejected(self):
        b=self.pair[0]
        for x in ('{"title":"a","title":"b"}','{"relevance_days":NaN}'):
            r=self.good();r["choices"][0]["message"]["content"]=x
            self.assertEqual(assess(b,r,b.binding_id)["outcome"],"invalid_response")
    def test_two_and_private_blind(self):
        raw=canonical(self.good());r,k,s=self.simulate([raw,raw])
        self.assertEqual(s,"complete");self.assertEqual(len(self.calls),2)
        self.assertEqual(sorted(k),["A","B"]);self.assertEqual(len(blind_drafts(r,k)),2)
        self.assertEqual([n for n,s in self.saved if s=="attempt_reserved"],[1,2])
    def test_first_http_error_no_retry(self):
        r,k,s=self.simulate([HTTPError("https://example.invalid",429,"",{},None)])
        self.assertEqual(s,"http_error");self.assertEqual(len(self.calls),1);self.assertEqual(r[0]["http_status"],429)
    def test_second_failure_no_complete_pair(self):
        r,k,s=self.simulate([canonical(self.good()),URLError("failure")])
        self.assertEqual(s,"transport_failure");self.assertEqual(len(self.calls),2);self.assertEqual(blind_drafts(r,k),[])
    def test_invalid_no_retry(self):
        r,k,s=self.simulate([b'{"invalid":true}'])
        self.assertEqual(s,"invalid_response");self.assertEqual(len(self.calls),1)
    def test_bound(self):
        r,k,s=self.simulate([b'x'*(MAX_RESPONSE+1)])
        self.assertEqual(s,"response_bound");self.assertNotIn("raw_response_base64",r[0])
    def test_transport_exact(self):
        b=self.pair[0]
        with patch(__name__+".build_opener") as mock:
            mock.return_value.open.return_value.__enter__.return_value.read.return_value=b"{}"
            self.assertEqual(request_once(b,"a"*32,"test-token"),b"{}")
            req=mock.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+"a"*32+"/ai/v1/chat/completions")
            self.assertEqual(req.data,b.payload);self.assertEqual(req.get_method(),"POST")
            self.assertEqual(mock.return_value.open.call_count,1)
    def test_unconfirmed_no_call(self):
        with patch(__name__+".request_once") as mock:
            with self.assertRaises(ValueError):run(Path("."),Path("unused"),Path("unused"),False)
            mock.assert_not_called()
    def test_bad_pin(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for n in PINS:(p/n).write_bytes(b"{}")
            with self.assertRaises(ValueError):load_pair(p)
    def test_no_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,None,None,"https://example.invalid"))
    def test_usage(self):
        self.assertAlmostEqual(usage_metrics(self.good())["estimated_neurons"],62.27,places=2)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--source",type=Path);p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    elif a.preflight:
        need(a.source is not None,"Source path required")
        print(json.dumps({"provider":PROVIDER,"model":MODEL,"source_run":SOURCE_RUN,"model_requests":0,
                          "candidate_bindings":[row_metadata(x) for x in preflight(a.source)]}),flush=True)
    else:
        need(a.source is not None and a.output is not None and a.reservation is not None,"Paths required")
        run(a.source,a.output,a.reservation,a.confirmed)
if __name__=="__main__":main()
