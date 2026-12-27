"""V59.6.11 U2: one frozen government narrative with reviewed identity sidecar.
No model until exact reviewed narrative matches. Preserve separate offline anchors.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import time
import unittest
from html.parser import HTMLParser
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import test_editorial_intelligence_writer as prior
import test_editorial_identity_context as identity
import test_source_readiness_pilot as source
import test_writer_fresh_direct_writing as fresh
import test_writer_cloudflare_context_pair as adapter
import test_writer_cloudflare_context_resume as compat
import test_writer_real_event_batch_live as budget_model
from test_integrated_preview_live_writer import validate_budget

VERSION="59.6.11"
EVENT="U2"
LINK="https://www.gov.uk/government/news/unlicensed-gambling-firms-to-be-kicked-out-of-sport-in-time-for-the-202728-football-season"
TARGET=LINK.replace("www.gov.uk/","www.gov.uk/api/content/")
TITLE="Unlicensed gambling firms to be kicked out of sport in time for the 2027/28 football season"
DATE="2026-12-26"
BODY="64f17a5b65b3337cba96e3cd3256db57b657d3abe5a2264f854ff750904808fa"
REFERENCE_HASH="094eacc94597778bb26967b0bcf4d2dbec6d4337d01de8bdf1d388796e3c2878"
PARAGRAPHS=11
CHARACTERS=2589
RESERVE=prior.RESERVE
NEED=adapter.need
SHA=prior.SHA
ATTRIBUTION="Contains public sector information from GOV.UK (26 December 2026), licensed under the Open Government Licence v3.0 where applicable."
LICENCE=prior.LICENCE

def pin_code(root):
    prior.pin_code(root)
    for p,h in {"test_editorial_intelligence_writer.py":"0b8f098f1c434d8d07c30ad23787c75f769be6d6",
                "test_editorial_identity_context.py":"de83cd0a0467f898be54aa397a935d2bc02fc73f"}.items():
        b=(root/p).read_bytes()
        NEED(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==h,"Reviewed code drift: "+p)

def reference(raw):
    NEED(SHA(raw)==REFERENCE_HASH,"Frozen review drift")
    d=adapter.contract.strict_json(raw.decode("utf-8"))
    NEED((d["version"],d["case"],d["url"],d["date"],d["title"])==(f"V{VERSION}",EVENT,LINK,DATE,TITLE),"Frozen case mismatch")
    NEED(d["body"]["sha256"]==BODY and d["body"]["paragraph_count"]==PARAGRAPHS and d["body"]["characters"]==CHARACTERS,"Frozen body reference mismatch")
    NEED(d["authorizations"]["publication"] is False and d["authorizations"]["rank"] is False,"Scope drift")
    return d["identity"]  # review expectations never enter binder

class Narrative(HTMLParser):
    """Complete ordered set of visible narrative P elements; no quotations,
    list bullets, headings, table/caption or promotional content."""
    BLOCK={"blockquote","q","ul","ol","li","table","figure","figcaption","aside",
           "script","style","noscript","nav","header","footer","h1","h2","h3","h4","h5","h6"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.rows=[]
        self.parts=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        hidden=(bool(self.stack and self.stack[-1][1]) or tag in self.BLOCK
                or "hidden" in a or a.get("aria-hidden")=="true"
                or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or "",re.I)))
        if tag=="p" and not hidden:
            NEED(self.parts is None,"Overlapping paragraph")
            self.parts=[]
        if tag=="br" and self.parts is not None and not hidden:self.parts.append(" ")
        if tag not in source.VOID:self.stack.append((tag,hidden))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                if tag=="p" and not self.stack[i][1] and self.parts is not None:
                    row=" ".join("".join(self.parts).split());self.parts=None
                    if row:self.rows.append(row)
                del self.stack[i:]
                break
    def handle_data(self,data):
        if self.parts is not None and self.stack and not self.stack[-1][1]:
            self.parts.append(data)

def bind(raw,headers,scope):
    # Reuse existing exact API path, title/date, directive and exception checks.
    source.assess({"channel":"uk_press","title":TITLE,"date":DATE,"link":LINK},raw,headers)
    doc=adapter.contract.strict_json(raw.decode("utf-8-sig"))
    p=Narrative();p.feed(doc["details"]["body"]);p.close()
    rows=p.rows
    NEED(p.parts is None and len(rows)==PARAGRAPHS and sum(map(len,rows))==CHARACTERS
         and SHA("\n".join(rows).encode())==BODY,"Frozen narrative changed")
    sid=EVENT+"-S1"
    view=fresh.make_view({"event":EVENT,"title":TITLE,
        "sources":[{"source_id":sid,"publisher":"GOV.UK","title":TITLE,"published_at":DATE,"url":LINK}],
        "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":v} for i,v in enumerate(rows,1)]})
    enhanced,report=identity.prepare(view,[scope])
    NEED(report["original_body_units"]==PARAGRAPHS and report["identity_units"]==2,"Identity projection mismatch")
    rec=report["source_records"][0]
    NEED(rec["issuer_status"]=="explicit_description" and rec["genre_status"]=="official_release_label","Identity unresolved")
    b=adapter.from_original("baseline",adapter.contract.build(EVENT,"D_star",enhanced))
    NEED(len(b.payload)<=12000 and b==adapter.from_original(b.arm,b.original),"Bound baseline request")
    # Only hash/status metadata archived, never full source/identity text or prompt.
    metadata={k:report[k] for k in ("original_body_units","identity_units","identity_unit_links","baseline_payload_bytes","candidate_payload_bytes","baseline_payload_sha256","candidate_payload_sha256")}
    metadata.update(issuer_status=rec["issuer_status"],genre_status=rec["genre_status"],identity_observation_sha256=rec["observations_sha256"],
                    provenance="prior human-reviewed exact publisher page, bound to identical reviewed narrative; not API metadata extraction")
    return b,metadata

def execute(get,request,save,budget,scope):
    NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,"Free planning allowance")
    state={"source_requests":1,"model_attempts_reserved":0,"status":"source_reserved","binding":None,"identity":None,"row":None,"remaining_planning_estimate":budget}
    save(state)
    try:
        raw,headers=get(TARGET);b,metadata=bind(raw,headers,scope)
    except (ValueError,KeyError,TypeError,UnicodeError,source.FeedError,HTTPError,URLError,TimeoutError,OSError):
        state["status"]="held_source";save(state);return state
    state.update(binding=adapter.row_metadata(b),identity=metadata,model_attempts_reserved=1,status="attempt_reserved")
    save(state)
    row={"outcome":"attempt_reserved"};usage={};start=time.monotonic()
    try:
        raw=request(b)
        if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row["outcome"]="response_bound"
        else:
            row.update(raw_response_base64=base64.b64encode(raw).decode("ascii"),raw_response_sha256=SHA(raw))
            response=adapter.contract.strict_json(raw.decode("utf-8"));usage=compat.response_usage(response);row["usage"]=usage
            row.update(compat.assess(b,response,b.binding_id))
    except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError):row["outcome"]="invalid_response"
    except Exception:row["outcome"]="local_error"
    debit=budget_model.debit_for(usage)
    row.update(seconds=round(time.monotonic()-start,3),planning_debit=debit)
    state.update(row=row,remaining_planning_estimate=None if debit is None else max(0,budget-debit),
        status=row["outcome"] if row["outcome"]!="structurally_accepted" else "usage_unverified" if debit is None else "usage_above_reserve" if debit>RESERVE else "held_for_semantic_review")
    save(state);return state

def summary(state,rid,head,budget):
    return {**{k:v for k,v in state.items() if k!="row"},"row":compat.public_row(state["row"]) if state["row"] else None,
        "version":VERSION,"run_id":rid,"head_sha":head,"event":EVENT,"source_url":LINK,"source_date":DATE,"body_sha256":BODY,
        "reference_sha256":REFERENCE_HASH,"source_attribution":ATTRIBUTION,"licence_url":LICENCE,
        "scope":"11 exact government narrative paragraphs only; no direct quotations; reviewed identity metadata separately",
        "raw_source_archived":False,"model":adapter.MODEL,"provider":adapter.PROVIDER,"initial_confirmed_planning_budget":budget,
        "reserve_neurons":RESERVE,"billing_verified":False,"semantic_evaluation_complete":False,"publication_authorized":False,
        "rank_authorized":False,"production_changed":False,"reviewer_requests":0}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--self-test",action="store_true");ap.add_argument("--confirmed",action="store_true");ap.add_argument("--available-neurons");ap.add_argument("--reference",type=Path);ap.add_argument("--reservation",type=Path);ap.add_argument("--output",type=Path);a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.confirmed,"Owner confirmation required");rid,head=source.check_dispatch(os.environ,a.reservation.read_text());budget=validate_budget(a.available_neurons)
    pin_code(Path(__file__).resolve().parent);scope=reference(a.reference.read_bytes())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","");NEED(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing Workers AI credentials")
    a.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        s=summary(state,rid,head,budget)
        files={"writer-summary.json":s,"writer-private.json":{"summary":s,"row":state["row"]}}
        for n,v in files.items():adapter.atomic(a.output/n,v)
        manifest={"version":VERSION,"run_id":rid,"head_sha":head,"publication_authorized":False,"files":{n:{"sha256":SHA((a.output/n).read_bytes()),"bytes":(a.output/n).stat().st_size} for n in files}}
        adapter.atomic(a.output/"manifest.json",manifest)
    end=execute(source.fetch,lambda b:adapter.request_once(b,account,token),save,budget,scope)
    print("Writer attempts reserved:",end["model_attempts_reserved"],"status:",end["status"],flush=True)
    if end["status"]!="held_for_semantic_review":raise SystemExit(1)

class Tests(unittest.TestCase):
    def fixture(self):
        rows=["Synthetic policy paragraph "+str(i)+"x"*200 for i in range(PARAGRAPHS)]
        rows[-1]+="y"*(CHARACTERS-sum(map(len,rows)))
        body="<ul><li>Omitted bullet.</li></ul><h2>Minister said:</h2>"+"".join("<p>"+r+"</p>" for r in rows)+"<blockquote><p>Omitted quoted statement.</p></blockquote>"
        raw=json.dumps({"base_path":LINK.split("www.gov.uk")[1],"title":TITLE,"first_published_at":DATE,"details":{"body":body}}).encode()
        scope={"source_id":"U2-S1","page_url":LINK,"published_at":DATE,"channel":"uk_press","observations":[
            {"kind":"issuer_statement","locator":"same_page_explicit_issuer","text":"Example government department and ministers"},
            {"kind":"visible_genre","locator":"same_page_visible_genre","text":"Press release"}]}
        return rows,raw,scope
    def test_pins(self):pin_code(Path(__file__).resolve().parent)
    def test_binding(self):
        rows,raw,scope=self.fixture()
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            b,r=bind(raw,{},scope)
        self.assertEqual((r["original_body_units"],r["identity_units"]),(11,2))
        self.assertEqual(r["candidate_payload_sha256"],b.payload_sha256)
        self.assertNotIn("Omitted quoted statement",b.payload.decode())
        self.assertNotIn("independent_review_expectations",b.payload.decode())
        self.assertIn("Example government department",b.payload.decode())
    def test_drift_no_call(self):
        _,raw,scope=self.fixture();calls=[]
        state=execute(lambda _:(raw,{}),lambda b:calls.append(b),lambda s:None,5000,scope)
        self.assertEqual((state["status"],calls),("held_source",[]))
    def test_header_hold(self):
        rows,raw,scope=self.fixture()
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            with self.assertRaises(source.FeedError):bind(raw,{"X-Robots-Tag":"noai"},scope)
    def test_scope_mismatch(self):
        rows,raw,scope=self.fixture();scope["page_url"]="https://example.invalid/other"
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            with self.assertRaises(ValueError):bind(raw,{},scope)
    def test_one_native_held(self):
        rows,raw,scope=self.fixture();calls=[];snapshots=[]
        draft={"title":"測試標題","summary":"測試摘要。","full_story":"測試內容。","importance":"測試分析。","watch":["後續測試"],"relevance_days":1}
        response={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":json.dumps(draft)}}],"usage":{"prompt_tokens":1000,"completion_tokens":500,"neurons":700}}
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            state=execute(lambda _:(raw,{}),lambda b:(calls.append(b) or json.dumps(response).encode()),lambda s:snapshots.append(s["status"]),5000,scope)
        self.assertEqual(state["status"],"held_for_semantic_review")
        self.assertEqual(len(calls),1);self.assertIn("attempt_reserved",snapshots)
        self.assertNotIn("draft",summary(state,"1","a"*40,5000)["row"])
    def test_reference_drift(self):
        with self.assertRaises(ValueError):reference(b"{}")
    def test_budget_hold(self):
        with self.assertRaises(ValueError):execute(None,None,None,4999,None)

if __name__=="__main__":main()
