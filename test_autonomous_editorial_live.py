"""V59.7.4c: pinned historical official original source; one matched pair, no retry."""
import argparse
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from urllib.request import Request, build_opener
from urllib.error import URLError

import test_autonomous_editorial_pair as pair
import test_editorial_intelligence_u2 as prior

VERSION="59.7.4c"
EVENT="H1"
URL="https://www.gov.uk/government/news/energy-reforms-to-restore-public-control-to-bring-down-bills"
TARGET=URL.replace("www.gov.uk/","www.gov.uk/api/content/")
TITLE="Energy reforms to restore public control to bring down bills"
DATE="2026-12-18"
ISSUER="Department for Energy Security and Net Zero"
PERSON="The Rt Hon Miatta Fahnbulleh MP"
CONTENT_ID="6e819741-b3e9-4035-9be5-2844afbedb3c"
ALL_SHA="a4fd6c7f3a08ef6317ec66f35d27a57e0b271c43ae930a96fc99222c08f1d158"
SELECTED_SHA="34eea6457f156ff57d9a1e5f180ecb7858d86eef364f4c0fe06fe8eea6ebe24e"
INDICES=(5,6,8,9,11,12,14,15,16,20,21,22,26,27)
ATTRIBUTION="Contains public sector information from GOV.UK, 18 December 2026, licensed under the Open Government Licence v3.0 where applicable."
need,sha,canonical=pair.need,pair.sha,pair.canonical
adapter=pair.adapter

# Exact scope only: standalone paragraph and list items; no quotes, title blocks,
# external linked documents, images or unrelated material. Hash seals reviewed order.
def rows(body):
    noquotes=re.sub(r"<blockquote\b[^>]*>.*?</blockquote>","",body,flags=re.I|re.S)
    values=[]
    for m in re.finditer(r"<(p|li)\b[^>]*>(.*?)</\1>",noquotes,re.I|re.S):
        value=re.sub(r"<br\s*/?\s*>"," ",m[2],flags=re.I)
        value=" ".join(html.unescape(re.sub(r"<[^>]*>","",value)).split())
        if value:values.append(value)
    return values

def make_view(selected):
    need(len(selected)==len(INDICES) and sum(map(len,selected))==3531 and sha("\n".join(selected).encode())==SELECTED_SHA,"Reviewed selection drift")
    sid=EVENT+"-S1"
    v=prior.fresh.make_view({"event":EVENT,"title":TITLE,
        "sources":[{"source_id":sid,"publisher":"GOV.UK","title":TITLE,"published_at":DATE,"url":URL}],
        "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":s} for i,s in enumerate(selected,1)]})
    v["editorial_cautions"]+=["這是歷史官方公告樣本，時間以公告當日為準；內容是政府說法，非獨立查證；不得當成今天的新聞。"]
    scope={"source_id":sid,"page_url":URL,"published_at":DATE,"channel":"uk_press","observations":[
        {"kind":"issuer_statement","locator":"same_page_issuer_description","text":ISSUER+" and "+PERSON},
        {"kind":"visible_genre","locator":"same_page_visible_genre","text":"Press release"}]}
    v,report=prior.identity.prepare(v,[scope])
    need(report["original_body_units"]==len(INDICES) and report["identity_units"]==2,"Identity scope drift")
    return v,[u["unit_id"] for u in report["identity_unit_links"]]

def bind(raw,headers):
    prior.source.assess({"channel":"uk_press","title":TITLE,"date":DATE,"link":URL},raw,headers)
    d=adapter.contract.strict_json(raw.decode("utf-8-sig"))
    need(d["content_id"]==CONTENT_ID and d["document_type"]=="press_release","Content identity drift")
    need([x["title"] for x in d["links"]["primary_publishing_organisation"]]==[ISSUER] and
         [x["title"] for x in d["links"]["people"]]==[PERSON],"Issuer identity drift")
    all_rows=rows(d["details"]["body"])
    need(len(all_rows)==27 and sha("\n".join(all_rows).encode())==ALL_SHA,"Reviewed full source drift")
    return make_view([all_rows[i-1] for i in INDICES])

def native_request(b,account,token):
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") and bool(token),"Missing Workers AI credentials")
    need(sha(b.payload)==b.payload_sha256,"Payload integrity")
    if isinstance(b,adapter.Candidate):
        need(adapter.from_original(b.arm,b.original)==b,"Baseline binding drift")
    else:
        need(isinstance(b,pair.candidate.Binding) and pair.candidate.identity(b.event,b.lane,b.payload_sha256)==b.binding_id,"Candidate binding drift")
    # Identical native endpoint, headers, timeout, request size and no redirects/retries.
    url=f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
    req=Request(url,data=b.payload,headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
    with build_opener(adapter.NoRedirect()).open(req,timeout=150) as response:
        return response.read(adapter.MAX_RESPONSE+1)

def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()

# Generated from the exact prospectively reviewed selected narrative, not model output.
VIEW_PIN="6d0a124243d2f48b9bd474467cf3417ccf7015ba39653f7005d387aeabb732c7"
PAYLOAD_PINS=("742a5000610b10555d8b31df7af4eb3a3d12cb555de88c4c0fda94bb0cec95a9","c084322706f48a48edd985e37ce5bb6cb9db12b279d4f14219106502c935c3cc")
CODE_PINS={"test_autonomous_editorial_pair.py":"37f4bf8171511e25aa49c5fa473c73998c1677e8",
           "test_autonomous_editorial_contract.py":"104a8cf25a678617871d049e9c4ae6bfb2f8e81d"}
def pin_code(root):
    prior.pin_code(root)
    for p,h in CODE_PINS.items():need(blob((root/p).read_bytes())==h,"Reviewed code drift: "+p)

def verify_outputs(folder):
    names=("writer-summary.json","writer-private.json")
    raw={n:(folder/n).read_bytes() for n in names}
    s,p=(json.loads(raw[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"files":{n:{"bytes":len(b),"sha256":sha(b)} for n,b in raw.items()},"publication_authorized":False},"Manifest mismatch")
    need(s==pair.public_summary(p) and s["version"]==VERSION and s["event"]==EVENT,"Projection mismatch")
    need(s["source_requests"]<=1 and s["attempts_reserved"]==len(s["rows"])<=2 and tuple(r["arm"] for r in s["rows"])==pair.ORDER[:len(s["rows"])],"Request census")
    need(not any(s[k] for k in ("semantic_evaluation_complete","publication_authorized","rank_authorized","billing_verified","production_changed")),"Authority drift")
    for i,r in enumerate(p["rows"]):
        need(r["payload_sha256"]==PAYLOAD_PINS[i],"Payload pin")
        if "raw_response_base64" in r:
            b=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(b)<=adapter.MAX_RESPONSE and sha(b)==r["raw_response_sha256"],"Response digest")
    return s,p

def main():
    a=argparse.ArgumentParser();a.add_argument("--self-test",action="store_true");a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);a.add_argument("--verify",type=Path);x=a.parse_args()
    if x.self_test:unittest.main(argv=[__file__]);return
    if x.verify:verify_outputs(x.verify);return
    need(x.confirmed,"Free plan confirmation required")
    budget=pair.validate_budget(x.available_neurons)
    pin_code(Path(__file__).resolve().parent)
    rid,head=prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    def save(state):
        p={**state,"version":VERSION,"run_id":rid,"head_sha":head,"source_requests":1,"source_url":URL,
           "source_body_sha256":ALL_SHA,"selected_sha256":SELECTED_SHA,"source_attribution":ATTRIBUTION,
           "historical_control":True,"raw_source_archived":False,"raw_payload_archived":False}
        s=pair.public_summary(p)
        files={"writer-summary.json":s,"writer-private.json":p}
        for n,v in files.items():adapter.atomic(x.output/n,v)
        adapter.atomic(x.output/"manifest.json",{"version":VERSION,"run_id":rid,"head_sha":head,"publication_authorized":False,
            "files":{n:{"bytes":(x.output/n).stat().st_size,"sha256":sha((x.output/n).read_bytes())} for n in files}})
    held={"event":EVENT,"status":"source_reserved","attempts_reserved":0,"rows":[],"semantic_evaluation_complete":False,
          "publication_authorized":False,"rank_authorized":False,"billing_verified":False,"production_changed":False}
    save(held)
    try:
        raw,headers=prior.source.fetch(TARGET);v,ids=bind(raw,headers)
        bound=pair.prepare(v,ids,VIEW_PIN)
        need(tuple(b.payload_sha256 for b in bound)==PAYLOAD_PINS,"Frozen payload pair drift")
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,prior.source.FeedError):
        held["status"]="held_source";save(held);verify_outputs(x.output);raise SystemExit(1)
    end=pair.execute(v,ids,VIEW_PIN,PAYLOAD_PINS,True,budget,lambda b:native_request(b,account,token),save)
    verify_outputs(x.output)
    print("Matched attempts reserved:",end["attempts_reserved"],"status:",end["status"])
    if end["status"]!="pair_held_for_semantic_review":raise SystemExit(1)

class Tests(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(rows("<p>one <br> two</p><blockquote><p>excluded</p></blockquote><ul><li><strong>three</strong> &amp; four</li></ul>"),["one two","three & four"])
    def test_scope_drift(self):
        with self.assertRaises(ValueError):make_view(["fake"]*len(INDICES))
    def test_wrong_source(self):
        with self.assertRaises(prior.source.FeedError):bind(b'{}',{})
    def test_candidate_transport(self):
        v=pair.candidate.Tests().fixture()
        a,b=pair.candidate.build(v,"original_narrative",["SYN-S1-P2"])
        with patch(__name__+".build_opener") as op:
            op.return_value.open.return_value.__enter__.return_value.read.return_value=b"{}"
            for x in (a,b):
                self.assertEqual(native_request(x,"a"*32,"synthetic"),b"{}")
            reqs=[c.args[0] for c in op.return_value.open.call_args_list]
            self.assertEqual(reqs[0].full_url,reqs[1].full_url)
            self.assertEqual(reqs[0].headers,reqs[1].headers)
            self.assertEqual([r.data for r in reqs],[a.payload,b.payload])
if __name__=="__main__":main()
