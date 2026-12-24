"""V58.9.3: replay the exact archived baseline; one remaining context call only.
No retries, source acquisition, provider changes, content repair or publication.
"""
import argparse
import base64
import copy
import json
import math
import os
import re
import secrets
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import test_writer_cloudflare_context_pair as prior

VERSION = "58.9.3"
BASELINE_RUN = "51619653385"
BASELINE_HEAD = "b6e4d0becb623c5b22df6fb5615d8ba068f972d2"
RAW_PIN = "920d64c0191b217d9e314c435d0af1a6ed6e1ebbff487d186ff1a26a83033828"
PINS = {
    "run-id.txt": "5bced19ebfd5b2ae523f034d2c0b320ad9be3d4f2507170c4df73219fc1d338d",
    "manifest.json": "57313bff4e59943c37997cdf00423d2d7400c1fef95c872aa0ad325577c6077a",
    "paired-summary.json": "589fbc2b5019897fe7752c3355d792f0401016fa0adbb749e92a533eebf82c23",
    "paired-review.json": "7e1d5a76cd5856b86f9980875a9fe3fee0c59779fc4072e9a0077c097c03450b",
    "reader-label-key.json": "8a594df60e7f6dfd30dcc9fde3985e95beb62c27239fb49b5177c13edccf889d",
    "reader-draft-pairs.json": "98630691762b56a45a2916533b47aa231503f6591e157cd1edf81b9bb52f2dce",
}
need, sha, canonical = prior.need, prior.sha, prior.canonical
strict_json = prior.contract.strict_json
# One complete, explicitly JSON-labelled Markdown fence, no external prose.
FENCE = re.compile(r"[ \t\r\n]*```json[ \t]*\r?\n([\s\S]+?)\r?\n```[ \t]*[ \t\r\n]*")

def assess(b, response, observed_binding):
    """Same native validator for both arms; only unwrap an exact presentation envelope."""
    initial = prior.assess(b, response, observed_binding)
    result = {**initial, "native_outcome": initial["outcome"], "normalization": "none"}
    if initial["outcome"] != "invalid_response" or initial.get("error_type") != "JSONDecodeError":
        return result
    # The original validator reached its strict JSON parser, so all native transport checks passed.
    content = response["choices"][0]["message"]["content"]
    match = FENCE.fullmatch(content)
    if match is None:
        return result
    normalized = copy.deepcopy(response)
    normalized["choices"][0]["message"]["content"] = match.group(1)
    replay = prior.assess(b, normalized, observed_binding)
    return {**replay, "native_outcome": initial["outcome"],
            "native_error_type": initial["error_type"],
            "normalization": "single_json_markdown_fence",
            "inner_json_sha256": sha(match.group(1).encode("utf-8"))}

def response_usage(response):
    out = prior.usage_metrics(response)
    u = response.get("usage")
    if isinstance(u, dict):
        n = u.get("neurons")
        if type(n) in (int, float) and 0 <= n and math.isfinite(n):
            out["provider_reported_neurons"] = n
    return out

def public_row(row):
    return {k:v for k,v in row.items() if k not in
            {"raw_response_base64", "raw_response_sha256", "inner_json_sha256", "draft", "decoded"}}

def replay_baseline(root, b):
    docs = {}
    for filename, pin in PINS.items():
        raw = (root/filename).read_bytes()
        need(sha(raw) == pin, "Historical evidence pin mismatch: "+filename)
        docs[filename] = (raw, strict_json(raw.decode()) if filename.endswith(".json") else None)
    need(docs["run-id.txt"][0] == (BASELINE_RUN+"\n").encode(), "Historical reservation mismatch")
    m = docs["manifest.json"][1]
    summary = docs["paired-summary.json"][1]
    review = docs["paired-review.json"][1]
    need(m["version"] == prior.VERSION and m["run_id"] == BASELINE_RUN and
         m["head_sha"] == BASELINE_HEAD and m["source_run"] == prior.SOURCE_RUN and
         m["publication_authorized"] is False and set(m["files"]) == set(PINS)-{"manifest.json","run-id.txt"},
         "Historical manifest identity")
    for name, meta in m["files"].items():
        raw = docs[name][0]
        need(meta == {"sha256": sha(raw), "bytes": len(raw)}, "Historical manifest mismatch")
    need(review["summary"] == summary and summary["version"] == prior.VERSION and
         summary["run_id"] == BASELINE_RUN and summary["head_sha"] == BASELINE_HEAD and
         summary["source_run"] == prior.SOURCE_RUN and summary["source_pair_sha256"] == prior.PINS["source-pair-private.json"] and
         summary["provider"] == prior.PROVIDER and summary["model"] == prior.MODEL and
         summary["request_ceiling"] == 2 and summary["attempts_reserved"] == 1 and
         summary["complete_responses"] == 0 and summary["stop"] == "invalid_response" and
         summary["publisher_requests"] == summary["gemini_requests"] == 0 and
         summary["semantic_evaluation_complete"] is False and summary["publication_authorized"] is False,
         "Historical attempt scope")
    need(len(review["rows"]) == len(summary["rows"]) == 1, "Not a single baseline attempt")
    archived = review["rows"][0]
    need(b.arm == "baseline" and all(archived[k] == v for k,v in prior.row_metadata(b).items()) and
         archived["attempt"] == 1 and archived["outcome"] == "invalid_response" and
         archived["error_type"] == "JSONDecodeError" and
         {k:v for k,v in archived.items() if k not in {"raw_response_base64","raw_response_sha256","draft","decoded"}} == summary["rows"][0],
         "Original baseline binding or result mismatch")
    need(docs["reader-draft-pairs.json"][1] == {"version":prior.VERSION,"drafts":[],"publication_authorized":False},
         "Unexpected historical complete pair")
    raw = base64.b64decode(archived["raw_response_base64"], validate=True)
    need(len(raw) <= prior.MAX_RESPONSE and sha(raw) == archived["raw_response_sha256"] == RAW_PIN,
         "Original response digest mismatch")
    response = strict_json(raw.decode("utf-8"))
    result = assess(b, response, b.binding_id)
    need(result["native_outcome"] == "invalid_response" and result.get("native_error_type") == "JSONDecodeError" and
         result["normalization"] == "single_json_markdown_fence" and result["outcome"] == "structurally_accepted" and
         prior.usage_metrics(response) == archived["usage"], "Offline replay differs from verified result")
    return {**prior.row_metadata(b), "origin_run":BASELINE_RUN, "origin_head_sha":BASELINE_HEAD,
            "attempt":1, "new_request":False, "original_outcome":archived["outcome"],
            "original_error_type":archived["error_type"], "raw_response_base64":archived["raw_response_base64"],
            "raw_response_sha256":RAW_PIN, "usage":response_usage(response), "seconds":archived["seconds"], **result}

def preflight(source, history):
    pair = prior.preflight(source)
    baseline = replay_baseline(history, pair[0])
    return pair[1], baseline

def execute(context, baseline, request, save, rid, head):
    need(context.arm == "context" and prior.from_original(context.arm, context.original) == context and
         baseline["arm"] == "baseline" and baseline["outcome"] == "structurally_accepted" and
         baseline["origin_run"] == BASELINE_RUN and baseline["original_outcome"] == "invalid_response" and
         baseline["new_request"] is False, "Continuation scope")
    key = dict(zip(("A","B"), secrets.SystemRandom().sample(list(prior.ARMS), 2)))
    rows = [baseline]
    save(rows,key,"baseline_replayed")
    row = {**prior.row_metadata(context), "origin_run":rid,"origin_head_sha":head,
           "attempt":2,"new_request":True,"outcome":"attempt_reserved"}
    rows.append(row)
    save(rows,key,"attempt_reserved")   # No POST if this fails.
    start = time.monotonic()
    try:
        raw = request(context)
        if not isinstance(raw,bytes) or len(raw) > prior.MAX_RESPONSE:
            row["outcome"] = "response_bound"
        else:
            row["raw_response_base64"] = base64.b64encode(raw).decode("ascii")
            row["raw_response_sha256"] = sha(raw)
            response = strict_json(raw.decode("utf-8"))
            row["usage"] = response_usage(response)
            row.update(assess(context,response,context.binding_id))
    except HTTPError as e:
        row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):
        row["outcome"] = "transport_failure"
    except (ValueError,TypeError,AttributeError,UnicodeError):
        row["outcome"] = "invalid_response"
    except Exception:
        row["outcome"] = "local_error"
    row["seconds"] = round(time.monotonic()-start,3)
    stop = "complete" if row["outcome"] == "structurally_accepted" else row["outcome"]
    save(rows,key,stop)
    return rows,key,stop

def run(source,history,out,reservation,confirmed):
    rid = os.environ.get("GITHUB_RUN_ID","")
    head = os.environ.get("GITHUB_SHA","")
    need(confirmed and rid.isdigit() and rid != BASELINE_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF") == "refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT") == "1" and reservation.read_text() == rid+"\n",
         "Confirmed free account and new first-attempt reservation required")
    account, token = os.environ.get("CLOUDFLARE_ACCOUNT_ID",""), os.environ.get("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token), "Missing Workers AI credentials")
    context, baseline = preflight(source,history)
    out.mkdir(parents=True,exist_ok=False)
    def save(rows,key,stop):
        new = sum(r["new_request"] for r in rows)
        complete = sum(r["outcome"] == "structurally_accepted" for r in rows)
        summary = {"version":VERSION,"source_run":prior.SOURCE_RUN,"source_pair_sha256":prior.PINS["source-pair-private.json"],
                   "run_id":rid,"head_sha":head,"baseline_run":BASELINE_RUN,"baseline_head_sha":BASELINE_HEAD,
                   "provider":prior.PROVIDER,"model":prior.MODEL,"new_request_ceiling":1,"cumulative_request_ceiling":2,
                   "new_attempts_reserved":new,"cumulative_attempts_reserved":1+new,"complete_responses":complete,
                   "stop":stop,"pair_complete":complete==2,"cross_run_pair":True,"analyst_blinding_compromised":True,
                   "publisher_requests":0,"gemini_requests":0,"billing_verified":False,
                   "semantic_evaluation_complete":False,"publication_authorized":False,
                   "rows":[public_row(r) for r in rows]}
        prior.atomic(out/"reader-label-key.json",{"version":VERSION,"labels":key})
        prior.atomic(out/"reader-draft-pairs.json",{"version":VERSION,"drafts":prior.blind_drafts(rows,key),
                                                     "publication_authorized":False})
        prior.atomic(out/"paired-review.json",{"summary":summary,"rows":rows})
        prior.atomic(out/"paired-summary.json",summary)
    rows,key,stop = execute(context,baseline,lambda b:prior.request_once(b,account,token),save,rid,head)
    print("New attempt reservations:",sum(r["new_request"] for r in rows),"stop:",stop,flush=True)
    if stop != "complete":raise SystemExit(1)

class Tests(unittest.TestCase):
    def setUp(self):
        t = prior.contract.Tests()
        self.a,self.b = tuple(prior.from_original(arm,prior.contract.build(prior.EVENT,"D_star",t.view(prior.EVENT))) for arm in prior.ARMS)
        self.good = {"model":prior.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":json.dumps(t.draft())}}]}
        self.baseline = {**prior.row_metadata(self.a),"origin_run":BASELINE_RUN,"new_request":False,
                         "original_outcome":"invalid_response",**assess(self.a,self.good,self.a.binding_id)}
        self.calls = []
        self.saved = []
    def reply(self,content):
        r=copy.deepcopy(self.good);r["choices"][0]["message"]["content"]=content;return r
    def fenced(self,content=None):
        return "\n```json\n"+(self.good["choices"][0]["message"]["content"] if content is None else content)+"\n```\n"
    def check(self,content):
        return assess(self.b,self.reply(content),self.b.binding_id)
    def sim(self,response):
        def request(b):
            self.calls.append(b)
            if isinstance(response,Exception):raise response
            return response
        return execute(self.b,self.baseline,request,lambda r,k,s:self.saved.append((len(r),s)),"123","a"*40)
    def test_plain(self):
        self.assertEqual(assess(self.b,self.good,self.b.binding_id)["normalization"],"none")
        self.assertEqual(assess(self.b,self.good,self.b.binding_id)["outcome"],"structurally_accepted")
    def test_fence_exact(self):
        r=self.check(self.fenced());self.assertEqual(r["normalization"],"single_json_markdown_fence")
        self.assertEqual(r["outcome"],"structurally_accepted");self.assertEqual(r["native_outcome"],"invalid_response")
        self.assertEqual(r["decoded"],strict_json(self.good["choices"][0]["message"]["content"]))
    def test_no_outside_prose(self):
        for c in ("Explanation\n"+self.fenced(),self.fenced()+"\nExtra",self.fenced()+self.fenced()):
            self.assertEqual(self.check(c)["outcome"],"invalid_response")
    def test_no_repair(self):
        for c in ('{"title":1,}', '{"title":"x","title":"y"}','{"relevance_days":NaN}', '[{}]', '{"id":"foreign"}','{}'):
            self.assertEqual(self.check(self.fenced(c))["outcome"],"invalid_response")
    def test_wrong_id_and_field_type(self):
        d=prior.contract.Tests().draft()
        for update in ({"id":"foreign"},{"relevance_days":True},{"watch":[""]},{"full_story":" "}):
            self.assertEqual(self.check(self.fenced(json.dumps({**d,**update})))["outcome"],"invalid_response")
    def test_truncated_wrong_model_or_tool(self):
        for change in ("finish","model","tool","refusal","choices"):
            r=self.reply(self.fenced())
            if change=="finish":r["choices"][0]["finish_reason"]="length"
            if change=="model":r["model"]="other"
            if change=="tool":r["choices"][0]["message"]["tool_calls"]=[{}]
            if change=="refusal":r["choices"][0]["message"]["refusal"]="refusal"
            if change=="choices":r["choices"]*=2
            self.assertEqual(assess(self.b,r,self.b.binding_id)["outcome"],"invalid_response")
    def test_wrong_binding(self):
        r=self.reply(self.fenced());self.assertEqual(assess(self.b,r,self.a.binding_id)["outcome"],"invalid_response")
    def test_one_context_call(self):
        rows,key,stop=self.sim(canonical(self.reply(self.fenced())))
        self.assertEqual(stop,"complete");self.assertEqual(self.calls,[self.b])
        self.assertFalse(rows[0]["new_request"]);self.assertTrue(rows[1]["new_request"])
        self.assertEqual([s for _,s in self.saved],["baseline_replayed","attempt_reserved","complete"])
        self.assertEqual(len(prior.blind_drafts(rows,key)),2)
        self.assertNotIn("draft",public_row(rows[1]));self.assertNotIn("raw_response_base64",public_row(rows[1]))
    def test_failure_no_retry(self):
        for reply in (HTTPError("https://example.invalid",429,"",{},None),URLError("network"),b'{}',b'x'*(prior.MAX_RESPONSE+1)):
            self.calls.clear();rows,key,stop=self.sim(reply);self.assertNotEqual(stop,"complete")
            self.assertEqual(self.calls,[self.b]);self.assertEqual(prior.blind_drafts(rows,key),[])
    def test_no_baseline_request(self):
        with self.assertRaises(ValueError):
            execute(self.a,self.baseline,lambda b:self.calls.append(b),lambda *args:None,"123","a"*40)
        self.assertEqual(self.calls,[])
    def test_reservation_save_failure_no_request(self):
        def save(rows,key,stop):
            if stop=="attempt_reserved":raise OSError("storage")
        with self.assertRaises(OSError):
            execute(self.b,self.baseline,lambda b:self.calls.append(b),save,"123","a"*40)
        self.assertEqual(self.calls,[])
    def test_unconfirmed_no_call(self):
        with patch.object(prior,"request_once") as mock:
            with self.assertRaises(ValueError):run(Path("."),Path("."),Path("unused"),Path("unused"),False)
            mock.assert_not_called()
    def test_bad_historical_pin(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name in PINS:(p/name).write_bytes(b"{}")
            with self.assertRaises(ValueError):replay_baseline(p,self.a)
    def test_provider_neurons_separately(self):
        response={**self.good,"usage":{"prompt_tokens":100,"completion_tokens":200,"neurons":62.28}}
        self.assertEqual(response_usage(response)["provider_reported_neurons"],62.28)
        self.assertAlmostEqual(response_usage(response)["estimated_neurons"],62.27)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--source",type=Path);p.add_argument("--history",type=Path)
    p.add_argument("--output",type=Path);p.add_argument("--reservation",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        need(a.source is not None and a.history is not None,"Both frozen archives required")
        if a.preflight:
            context,baseline=preflight(a.source,a.history)
            print(json.dumps({"baseline_run":BASELINE_RUN,"baseline_replay":baseline["outcome"],
                              "normalization":baseline["normalization"],"context_binding":prior.row_metadata(context),
                              "model_requests":0,"new_request_ceiling":1}),flush=True)
        else:
            need(a.output is not None and a.reservation is not None,"Output and fresh reservation required")
            run(a.source,a.history,a.output,a.reservation,a.confirmed)
if __name__=="__main__":main()
