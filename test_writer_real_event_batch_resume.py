"""V58.10.4: immutable partial batch replay, one unattempted Fosse case only.
Same D adapter and validator; no retries, repairs, retrieval, or publication.
"""
import argparse
import base64
import copy
import json
import os
import re
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import test_writer_real_event_batch_live as prior

VERSION = "58.10.4"
HISTORY_RUN = "51628962601"
HISTORY_HEAD = "b76f38f43eab2e5f2e5b446341654480ce8dab65"
HISTORY_PINS = {
    "manifest.json": "bb97ee5122120e6e3a8fb88ca8568e572064b6f5363dfc16566dc89f056747fe",
    "batch-summary.json": "70e9e63a7cc03d1ecbd1f27305e36c9d475f7aea0f7ffdcce0fbd5ab9367e01b",
    "batch-review-private.json": "b3e1432981da6a57d61bf0b85c19b240438a0e3e5bc7c76f5c87a867f6fb5739",
    "reader-drafts.json": "86077cccb3f4ee25465e7687bb7894b16f56dd3b1728978a7d2805f544006f26",
}
TARGET = prior.EVENTS[2]
NEED, SHA, CANON = prior.NEED, prior.SHA, prior.CANON
candidate, compat = prior.candidate, prior.compat
strict_json = prior.strict_json


def replay_history(root, bindings):
    NEED((root/"run-id.txt").read_bytes() == (HISTORY_RUN+"\n").encode(), "Historical reservation mismatch")
    docs = {}
    for n,pin in HISTORY_PINS.items():
        raw = (root/n).read_bytes()
        NEED(SHA(raw) == pin, "Historical evidence pin mismatch: "+n)
        docs[n] = (raw, strict_json(raw.decode("utf-8")))
    m = docs["manifest.json"][1]
    s = docs["batch-summary.json"][1]
    review = docs["batch-review-private.json"][1]
    drafts = docs["reader-drafts.json"][1]
    NEED(m["version"] == prior.VERSION and m["run_id"] == HISTORY_RUN and m["head_sha"] == HISTORY_HEAD and
         m["source_run"] == prior.SOURCE_RUN and m["publication_authorized"] is False and
         set(m["files"]) == set(HISTORY_PINS)-{"manifest.json"}, "Historical manifest identity")
    for n,v in m["files"].items():
        raw = docs[n][0]
        NEED(v == {"sha256":SHA(raw),"bytes":len(raw)}, "Historical manifest file mismatch")
    NEED(review["summary"] == s and s["version"] == prior.VERSION and s["run_id"] == HISTORY_RUN and
         s["head_sha"] == HISTORY_HEAD and s["source_run"] == prior.SOURCE_RUN and
         s["source_head_sha"] == prior.SOURCE_HEAD and s["source_packet_sha256"] == prior.PINS["source-batch-private.json"] and
         s["provider"] == candidate.PROVIDER and s["model"] == candidate.MODEL and
         s["request_ceiling"] == 3 and s["attempts_reserved"] == 2 and s["complete_responses"] == 1 and
         s["batch_complete"] is False and s["stop"] == "invalid_response" and s["not_attempted_events"] == [TARGET] and
         s["publisher_requests"] == s["gemini_requests"] == 0 and
         s["semantic_evaluation_complete"] is False and s["publication_authorized"] is False,
         "Historical batch scope")
    rows = review["rows"]
    NEED(len(rows) == len(s["rows"]) == 2 and tuple(r["event"] for r in rows) == prior.EVENTS[:2] and
         [r["outcome"] for r in rows] == ["structurally_accepted","invalid_response"],
         "Historical attempt census")
    NEED(s["initial_confirmed_planning_budget"] == 8000 and s["per_call_planning_reserve"] == prior.PER_CALL_RESERVE and
         s["usage_buffer_neurons"] == prior.USAGE_BUFFER and s["billing_verified"] is False, "Historical budget policy")
    remaining = s["initial_confirmed_planning_budget"]
    for i,(row,b) in enumerate(zip(rows,bindings[:2])):
        NEED(row["attempt"] == i+1 and row["stratum"] == prior.source.CASES[i]["stratum"] and
             all(row[k] == v for k,v in candidate.row_metadata(b).items()) and prior.safe_row(row) == s["rows"][i] and
             row["remaining_planning_before"] == remaining and row["reserve_neurons"] == prior.PER_CALL_RESERVE,
             "Historical row binding or ledger mismatch")
        raw = base64.b64decode(row["raw_response_base64"],validate=True)
        NEED(len(raw) <= candidate.MAX_RESPONSE and SHA(raw) == row["raw_response_sha256"], "Historical raw response mismatch")
        response = strict_json(raw.decode("utf-8"))
        replay = compat.assess(b,response,b.binding_id)
        NEED(all(row[k] == v for k,v in replay.items()) and compat.response_usage(response) == row["usage"],
             "Historical adapter replay mismatch")
        debit = prior.debit_for(row["usage"])
        NEED(debit is not None and debit == row["planning_debit"], "Historical debit mismatch")
        remaining = max(0,remaining-debit)
        NEED(remaining == row["remaining_planning_after"], "Historical remaining mismatch")
    NEED(remaining == s["remaining_planning_estimate"] == 6589, "Historical final ledger mismatch")
    NEED(drafts == {"version":prior.VERSION,"drafts":[{"event":rows[0]["event"],"stratum":rows[0]["stratum"],
         "draft":rows[0]["draft"],"draft_sha256":SHA(CANON(rows[0]["draft"]))}],"publication_authorized":False},
         "Historical reader draft mismatch")
    # Explicitly retain the rejection; prove the known error, never repair it.
    bad = strict_json(base64.b64decode(rows[1]["raw_response_base64"]).decode("utf-8"))
    inner = strict_json(compat.FENCE.fullmatch(bad["choices"][0]["message"]["content"]).group(1))
    NEED(set(inner) == candidate.contract.FIELDS and inner["relevance_days"] == 90 and
         rows[1]["native_outcome"] == "invalid_response" and rows[1]["normalization"] == "single_json_markdown_fence" and
         rows[1]["error_type"] == "ValueError","Historical rejection identity")
    return rows


def preflight(source,history):
    bindings = prior.preflight(source)
    rows = replay_history(history,bindings)
    NEED(bindings[2].original.event == TARGET and
         (bindings[2].payload_sha256,bindings[2].binding_id) == prior.CANDIDATE_PINS[2], "Target binding mismatch")
    return bindings[2],rows


def execute(b,budget,request,save):
    NEED(b.original.event == TARGET and b.arm == prior.source.CASES[2]["arm"] and
         candidate.from_original(b.arm,b.original) == b and len(b.payload) <= prior.MAX_PAYLOAD_BYTES, "Unattempted target only")
    NEED(type(budget) is int and prior.PER_CALL_RESERVE <= budget <= prior.FREE_DAILY,"Unconfirmed budget")
    rows = []
    save(rows,budget,"not_started")
    row = {**candidate.row_metadata(b),"stratum":prior.source.CASES[2]["stratum"],"attempt":3,
           "outcome":"attempt_reserved","remaining_planning_before":budget,"reserve_neurons":prior.PER_CALL_RESERVE}
    rows.append(row)
    save(rows,budget,"attempt_reserved")  # No request if persistence fails.
    start = time.monotonic()
    usage = {}
    try:
        raw = request(b)
        if not isinstance(raw,bytes) or len(raw) > candidate.MAX_RESPONSE:
            row["outcome"] = "response_bound"
        else:
            row["raw_response_base64"] = base64.b64encode(raw).decode("ascii")
            row["raw_response_sha256"] = SHA(raw)
            response = strict_json(raw.decode("utf-8"))
            usage = compat.response_usage(response);row["usage"] = usage
            row.update(compat.assess(b,response,b.binding_id))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,TypeError,AttributeError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    row["seconds"] = round(time.monotonic()-start,3)
    debit = prior.debit_for(usage)
    remaining = None if debit is None else max(0,budget-debit)
    row.update(planning_debit=debit,remaining_planning_after=remaining)
    stop = row["outcome"] if row["outcome"] != "structurally_accepted" else (
        "usage_unverified" if debit is None else "usage_above_reserve" if debit > prior.PER_CALL_RESERVE else "complete")
    save(rows,remaining,stop)
    return rows,remaining,stop


def run(source,history,out,reservation,confirmed,available):
    rid,head = os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(confirmed and rid.isdigit() and rid != HISTORY_RUN and re.fullmatch(r"[0-9a-f]{40}",head) and
         os.environ.get("GITHUB_REF") == "refs/heads/dev/v58-writer" and os.environ.get("GITHUB_RUN_ATTEMPT") == "1" and
         reservation.read_text() == rid+"\n","Confirmed fresh continuation reservation required")
    budget = prior.validate_budget(available)
    account,token = os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")
    NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    b,historical = preflight(source,history)
    out.mkdir(parents=True,exist_ok=False)
    history_rows = [{**r,"origin_run":HISTORY_RUN,"new_request":False} for r in historical]
    def save(rows,remaining,stop):
        all_rows = history_rows + [{**r,"origin_run":rid,"new_request":True} for r in rows]
        done = prior.accepted_rows(all_rows)
        summary = {"version":VERSION,"run_id":rid,"head_sha":head,"source_run":prior.SOURCE_RUN,
                   "source_head_sha":prior.SOURCE_HEAD,"source_packet_sha256":prior.PINS["source-batch-private.json"],
                   "history_run":HISTORY_RUN,"history_head_sha":HISTORY_HEAD,"history_manifest_sha256":HISTORY_PINS["manifest.json"],
                   "model":candidate.MODEL,"provider":candidate.PROVIDER,"new_request_ceiling":1,"new_attempts_reserved":len(rows),
                   "total_attempts_reserved":len(all_rows),"total_structurally_accepted":len(done),
                   "all_events_attempted":len(all_rows)==3,
                   "all_events_structurally_accepted":len(done)==3,"stop":stop,
                   "not_attempted_events":[] if rows else [TARGET],
                   "initial_confirmed_planning_budget":budget,"per_call_planning_reserve":prior.PER_CALL_RESERVE,
                   "usage_buffer_neurons":prior.USAGE_BUFFER,"remaining_planning_estimate":remaining,
                   "billing_verified":False,"publisher_requests":0,"gemini_requests":0,
                   "semantic_evaluation_complete":False,"publication_authorized":False,
                   "rows":[prior.safe_row(r) for r in all_rows]}
        candidate.atomic(out/"reader-drafts.json",{"version":VERSION,"drafts":[{"event":r["event"],"stratum":r["stratum"],
             "draft":r["draft"],"draft_sha256":SHA(CANON(r["draft"]))} for r in done],"publication_authorized":False})
        candidate.atomic(out/"batch-review-private.json",{"summary":summary,"rows":all_rows})
        candidate.atomic(out/"batch-summary.json",summary)
    rows,remaining,stop = execute(b,budget,lambda binding:candidate.request_once(binding,account,token),save)
    print("New Writer attempts reserved:",len(rows),"stop:",stop,"remaining planning estimate:",remaining,flush=True)
    if stop != "complete":raise SystemExit(1)


class Tests(unittest.TestCase):
    def setUp(self):
        old = prior.Tests();old.setUp()
        self.b = old.bindings[2];self.other = old.bindings[:2];self.good = old.good
        self.calls=[];self.saved=[]
    def sim(self,reply,budget=4500,b=None):
        def req(binding):
            self.calls.append(binding.original.event)
            if isinstance(reply,Exception):raise reply
            return reply
        return execute(self.b if b is None else b,budget,req,lambda *a:self.saved.append(copy.deepcopy(a)))
    def test_success_once(self):
        rows,left,stop=self.sim(self.good(700,wrapped=True))
        self.assertEqual((self.calls,left,stop),([TARGET],3700,"complete"))
        self.assertEqual(rows[0]["attempt"],3)
        self.assertEqual(rows[0]["normalization"],"single_json_markdown_fence")
        self.assertEqual([s[2] for s in self.saved],["not_started","attempt_reserved","complete"])
    def test_no_previous_events(self):
        for b in self.other:
            with self.assertRaises(ValueError):self.sim(self.good(),b=b)
        self.assertEqual(self.calls,[])
    def test_invalid_preserved_not_retried(self):
        x=strict_json(self.good().decode())
        p=strict_json(x["choices"][0]["message"]["content"]);p["relevance_days"]=90
        x["choices"][0]["message"]["content"]="```json\n"+json.dumps(p)+"\n```"
        rows,left,stop=self.sim(CANON(x))
        self.assertEqual((len(self.calls),stop),(1,"invalid_response"))
        self.assertIn("raw_response_base64",rows[0]);self.assertNotIn("draft",rows[0])
    def test_no_usage(self):
        rows,left,stop=self.sim(self.good(usage=False))
        self.assertEqual((len(self.calls),left,stop),(1,None,"usage_unverified"))
    def test_http_error(self):
        rows,left,stop=self.sim(HTTPError("https://example.invalid",429,"",{},None))
        self.assertEqual((len(self.calls),left,stop),(1,None,"http_error"))
    def test_above_reserve(self):
        rows,left,stop=self.sim(self.good(4500))
        self.assertEqual((len(self.calls),stop),(1,"usage_above_reserve"))
    def test_budget_bound(self):
        for n in (4499,10001,True):
            with self.assertRaises(ValueError):self.sim(self.good(),n)
        self.assertEqual(self.calls,[])
    def test_reservation_write_failure(self):
        def save(rows,n,stop):
            if stop=="attempt_reserved":raise OSError("disk")
        with self.assertRaises(OSError):execute(self.b,4500,lambda b:self.calls.append(b),save)
        self.assertEqual(self.calls,[])
    def test_unconfirmed_no_call(self):
        with patch.object(candidate,"request_once") as req:
            with self.assertRaises(ValueError):run(Path("."),Path("."),Path("unused"),Path("unused"),False,"4500")
            req.assert_not_called()
    def test_history_pin_failure(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"run-id.txt").write_text(HISTORY_RUN+"\n")
            for n in HISTORY_PINS:(p/n).write_text("{}")
            with self.assertRaises(ValueError):replay_history(p,())


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true");p.add_argument("--preflight",action="store_true")
    p.add_argument("--confirmed",action="store_true");p.add_argument("--available-neurons")
    for n in ("source","history","output","reservation"):p.add_argument("--"+n,type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.source is not None and a.history is not None,"Frozen source and history required")
    if a.preflight:
        b,rows=preflight(a.source,a.history)
        print(json.dumps({"history_run":HISTORY_RUN,"history_attempts":len(rows),"model_requests":0,
              "new_request_ceiling":1,"target":candidate.row_metadata(b)},ensure_ascii=False),flush=True)
    else:
        NEED(a.output is not None and a.reservation is not None,"Output and private reservation required")
        run(a.source,a.history,a.output,a.reservation,a.confirmed,a.available_neurons)


if __name__=="__main__":main()
