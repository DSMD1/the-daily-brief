"""V59.6.13 N1: one frozen VOA translated report; bounded non-UK Writer pilot.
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
import test_newsroom_source_preparation as prep
import test_source_readiness_pilot as source
import test_writer_fresh_direct_writing as fresh
import test_writer_cloudflare_context_pair as adapter
import test_writer_cloudflare_context_resume as compat
import test_writer_real_event_batch_live as budget_model
from test_integrated_preview_live_writer import validate_budget

VERSION="59.6.13"
EVENT="N1"
LINK="https://www.voanews.com/a/un-humanitarian-funding-for-north-korea-falls-to-2-14-million-just-5-of-2019-peak/8240354.html"
ORIGINAL="https://www.voakorea.com/a/un-humanitarian-aid-north-korea-2026/8239248.html"
ROBOTS="https://www.voanews.com/robots.txt"
TARGET=LINK
TITLE="UN Humanitarian Funding for North Korea Falls to $2.14 Million, Just 5% of 2019 Peak"
DATE="2026-12-26"
BODY="15b00b8a38c9619be4258f3978c40b0eb204d432f976d0b20d76af2ac44e28df"
REFERENCE_HASH="304524bb1d230d4557ed49ebff30fa567dc3f340014ed90c529ecc6c040c6718"
PARAGRAPHS=19
CHARACTERS=3373
RESERVE=prior.RESERVE
NEED=adapter.need
SHA=prior.SHA
ATTRIBUTION="Voice of America (VOA), Jinwoo Cho; English translation of original VOA Korean reporting."
LICENCE="https://www.voanews.com/p/5338.html"
NOTE="Editor's note: this story was translated from the original VOA Korean article."
CAUTION="Preserve material scope, modality and attribution in headline and summary as well as story. Give grounded reader implications only; omit unsupported optional importance or watch items. Do not imply independent corroboration from a translated version."
LINEAGE="Publisher identifies this English article as a translation of the original VOA Korean report (same reporting family, original dated 2026-12-24). English publication date is not event time. Attribute reporting to VOA, author Jinwoo Cho."

def pin_code(root):
    prior.pin_code(root)
    for p,h in {"test_editorial_intelligence_writer.py":"0b8f098f1c434d8d07c30ad23787c75f769be6d6",
                "test_newsroom_source_preparation.py":"d168a54cc033338524e67ad805c762322a1ea1b4"}.items():
        b=(root/p).read_bytes()
        NEED(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==h,"Reviewed code drift: "+p)

def reference(raw):
    NEED(SHA(raw)==REFERENCE_HASH,"Frozen review drift")
    d=adapter.contract.strict_json(raw.decode("utf-8"))
    NEED((d["version"],d["case"],d["url"],d["date"],d["title"])==(f"V{VERSION}",EVENT,LINK,DATE,TITLE),"Frozen case mismatch")
    NEED(d["body"]["sha256"]==BODY and d["body"]["paragraph_count"]==PARAGRAPHS and d["body"]["characters"]==CHARACTERS,"Frozen body mismatch")
    NEED(all(d["authorizations"][k] is False for k in ("publication","rank","production")),"Scope drift")
    return None  # no review anchor or original Korean body enters binder

def norm(s):return " ".join(s.split())

class Narrative(HTMLParser):
    """Observed direct wsw paragraphs with BR-delimited text, no page fallback."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.roots=0;self.root=None;self.parts=None;self.groups=[]
        self.canonical=[];self.headings=[];self.times=[];self.authors=[];self.original_links=[]
        self.directive=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);cl=set((a.get("class") or "").split())
        hidden=(bool(self.stack and self.stack[-1][1]) or tag in {"script","style","noscript","nav","footer","aside","figure"}
            or "hidden" in a or a.get("aria-hidden")=="true" or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or "",re.I)))
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot") and prep.DIRECTIVE.search(a.get("content") or ""):self.directive=True
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split():self.canonical.append(a.get("href"))
        if not hidden and tag=="div" and "wsw" in cl and self.stack and {"content-floated-wrap","fb-quotable"}<=self.stack[-1][2]:
            self.roots+=1;self.root=len(self.stack)+1
        if not hidden and self.root is not None and len(self.stack)==self.root and tag=="p":
            NEED(self.parts is None,"Overlapping prose");self.parts=[]
        if self.parts is not None and not hidden:
            if tag=="br":self.parts.append("\n")
            if tag=="a" and a.get("href")==ORIGINAL:self.original_links.append(ORIGINAL)
        cap=None
        if not hidden:
            if tag=="h1":cap=self.headings
            if tag=="time":cap=self.times
            if tag=="a" and (a.get("href") or "").startswith("/author/jinwoo-cho/"):cap=self.authors
        if tag not in source.VOID:self.stack.append((tag,hidden,cl,cap,[]))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                if self.stack[i][3] is not None:self.stack[i][3].append(norm("".join(self.stack[i][4])))
                if self.root is not None and i+1==self.root+1 and tag=="p" and self.parts is not None:
                    self.groups.append([norm(v) for v in "".join(self.parts).split("\n") if norm(v)]);self.parts=None
                if i+1==self.root:self.root=None
                del self.stack[i:];break
    def handle_data(self,data):
        if not self.stack or self.stack[-1][1]:return
        if self.parts is not None:self.parts.append(data)
        for s in self.stack:
            if s[3] is not None:s[4].append(data)

def bind(raw,headers,scope=None):
    NEED(not any(prep.DIRECTIVE.search(str(v)) for k,v in headers.items() if k.lower() in ("x-robots-tag","cache-control")),"Response directive")
    p=Narrative();p.feed(raw.decode("utf-8-sig"));p.close()
    NEED(not p.directive and p.canonical==[LINK] and TITLE in p.headings and "Jinwoo Cho" in p.authors,"Canonical/title/byline/directive gate")
    NEED(any(re.search(r"December\s+26,\s+2026",t,re.I) for t in p.times),"Visible publication date drift")
    NEED(p.roots==1 and p.root is None and p.parts is None and len(p.groups)==3 and p.groups[0]==[NOTE] and p.original_links==[ORIGINAL],"Body or lineage scope changed")
    NEED([len(g) for g in p.groups]==[1,7,12],"Scoped paragraph group drift")
    rows=p.groups[1]+p.groups[2]
    NEED(len(rows)==PARAGRAPHS and sum(map(len,rows))==CHARACTERS and SHA("\n".join(rows).encode())==BODY,"Frozen narrative changed")
    sid=EVENT+"-S1"
    view=fresh.make_view({"event":EVENT,"title":TITLE,"sources":[{"source_id":sid,"publisher":"VOA (Jinwoo Cho)","title":TITLE,"published_at":DATE,"url":LINK}],
        "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":v} for i,v in enumerate(rows,1)]})
    view["editorial_cautions"] += [LINEAGE,CAUTION]
    b=adapter.from_original("baseline",adapter.contract.build(EVENT,"D_star",view))
    NEED(len(b.payload)<=12000 and b==adapter.from_original(b.arm,b.original),"Bound baseline request")
    return b,{"original_body_units":PARAGRAPHS,"additional_independent_reporting_origins":0,"lineage":"explicit same-report translation","generic_editorial_caution_added":True}

def execute(get,request,save,budget,scope):
    NEED(type(budget) is int and RESERVE<=budget<=budget_model.FREE_DAILY,"Free planning allowance")
    state={"robots_requests":1,"source_requests":0,"model_attempts_reserved":0,"status":"source_reserved","binding":None,"identity":None,"row":None,"remaining_planning_estimate":budget}
    save(state)
    try:
        robots,_=get(ROBOTS)
        NEED(prep.robot_rules(robots,TARGET),"Robots denied")
        state["source_requests"]=1;save(state)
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
        "scope":"19 exact VOA narrative segments, source lineage context, revised general editorial caution; no freshness/rank claim",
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
        rows=["Synthetic report segment "+str(i)+"x"*140 for i in range(PARAGRAPHS)]
        rows[-1]+="y"*(CHARACTERS-sum(map(len,rows)))
        html=f'<link rel="canonical" href="{LINK}"><main><h1>{TITLE}</h1><a href="/author/jinwoo-cho/i_uto">Jinwoo Cho</a><time>December 26, 2026 1:15 PM</time><div class="content-floated-wrap fb-quotable"><div class="wsw"><p>Editor\'s note: this story was translated from <a href="{ORIGINAL}">the original VOA Korean article</a>.</p><p>'+"<br><br>".join(rows[:7])+"</p><p>"+"<br><br>".join(rows[7:])+"</p></div></div></main>"
        return rows,html.encode()
    def test_pins(self):pin_code(Path(__file__).resolve().parent)
    def test_binding(self):
        rows,raw=self.fixture()
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            b,r=bind(raw,{})
        self.assertEqual(r["original_body_units"],19); self.assertEqual(r["additional_independent_reporting_origins"],0)
        self.assertNotIn("anchors",b.payload.decode())
    def test_drift_no_call(self):
        _,raw=self.fixture();calls=[]
        state=execute(lambda u:(b"User-agent: *\nAllow: /" if u==ROBOTS else raw,{}),lambda b:calls.append(b),lambda s:None,5000,None)
        self.assertEqual((state["status"],calls),("held_source",[]))
    def test_robots_no_page(self):
        calls=[]
        state=execute(lambda u:(calls.append(u) or b"User-agent: *\nDisallow: /",{}),None,lambda s:None,5000,None)
        self.assertEqual((state["source_requests"],calls),(0,[ROBOTS]))
    def test_header_hold(self):
        rows,raw=self.fixture()
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            with self.assertRaises(ValueError):bind(raw,{"X-Robots-Tag":"noai"})
    def test_lineage_hold(self):
        rows,raw=self.fixture()
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            with self.assertRaises(ValueError):bind(raw.replace(ORIGINAL.encode(),b"https://example.invalid"),{})
    def test_one_native_held(self):
        rows,raw=self.fixture();calls=[];snapshots=[]
        draft={"title":"測試標題","summary":"測試摘要。","full_story":"測試內容。","importance":"","watch":[],"relevance_days":1}
        response={"model":adapter.MODEL,"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":json.dumps(draft)}}],"usage":{"prompt_tokens":1000,"completion_tokens":500,"neurons":700}}
        with patch(__name__+".BODY",SHA("\n".join(rows).encode())):
            state=execute(lambda u:(b"User-agent: *\nAllow: /" if u==ROBOTS else raw,{}),lambda b:(calls.append(b) or json.dumps(response).encode()),lambda s:snapshots.append(s["status"]),5000,None)
        self.assertEqual(state["status"],"held_for_semantic_review")
        self.assertEqual(len(calls),1);self.assertIn("attempt_reserved",snapshots)
        self.assertNotIn("draft",summary(state,"1","a"*40,5000)["row"])
    def test_reference_drift(self):
        with self.assertRaises(ValueError):reference(b"{}")
    def test_budget_hold(self):
        with self.assertRaises(ValueError):execute(None,None,None,4999,None)

if __name__=="__main__":main()
