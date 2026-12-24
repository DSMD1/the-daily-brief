"""V58.9.1: fixed real event, matched original-source D Writer input pair.
Public official API GETs only; no model calls, no publication.
The two source documents are related, but are NOT independent reporting.
"""
import argparse
import copy
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, build_opener
from test_writer_controlled_benchmark_live import NoRedirect
import test_writer_single_event_contract as contract
import test_writer_fresh_direct_writing as fresh

VERSION = "58.9.1"
EVENT = "UK-HOUSING-20261217"
TITLE = "England council and affordable housing funding announcement, 17 December 2026"
API = "https://www.gov.uk/api/content"
OGL = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
ATTRIBUTION = "Contains public sector information licensed under the Open Government Licence v3.0."
NEED, SHA, CANON = contract.need, contract.sha, contract.canonical
# Select original factual paragraphs, not quotations or the entire document.
# Each expected marker group must resolve to exactly one paragraph, fail closed.
SOURCES = (
    {"id": "S1", "path": "/government/news/pm-announces-60bn-fund-for-biggest-council-house-building-revolution-in-40-years-17-december-2026",
     "date": "2026-12-17", "publisher": "UK Prime Minister's Office",
     "role": "announcement",
     "markers": (("£60 billion", "£40 billion", "50%"), ("dedicated resources", "temporary accommodation"),
                 ("trialled", "England"), ("Right to Build", "surplus public land"),
                 ("April 2028", "reprioritisation"), ("£20 billion commitment", "Carbon Capture"))},
    {"id": "S2", "path": "/government/statistics/statutory-homelessness-in-england-april-to-june-2026/statutory-homelessness-in-england-april-to-june-2026",
     "date": "2026-11-26", "publisher": "UK Ministry of Housing, Communities and Local Government",
     "role": "pre-announcement official statistical context",
     "markers": (("136,280", "86,840", "49,440"), ("1,750", "920", "6 weeks"))},
)
MAX_BYTES = 3_000_000
MAX_PARAGRAPH = 4500

class Paragraphs(HTMLParser):
    """Collect prose p blocks; skip markup, links' targets and embedded media."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current = None
        self.rows = []
        self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag in {"script","style"}:
            self.hidden += 1
        if tag == "p" and not self.hidden:
            NEED(self.current is None, "Nested paragraph")
            self.current = []
    def handle_endtag(self, tag):
        if tag in {"script","style"}:
            self.hidden = max(0,self.hidden-1)
        if tag == "p" and self.current is not None:
            p = " ".join("".join(self.current).split())
            if p: self.rows.append(p)
            self.current = None
    def handle_data(self, data):
        if self.current is not None and not self.hidden:
            self.current.append(data)

def retrieve(spec):
    req = Request(API + spec["path"], headers={"Accept":"application/json","User-Agent":"TheDailyBriefResearch/58.9.1"})
    with build_opener(NoRedirect()).open(req,timeout=25) as response:
        NEED(response.geturl() == req.full_url, "Redirect declined")
        raw = response.read(MAX_BYTES+1)
    NEED(len(raw) <= MAX_BYTES, "API response bound")
    return contract.strict_json(raw.decode("utf-8"))

def extract(spec, doc):
    NEED(doc.get("base_path") == spec["path"],"Document identity mismatch")
    published = doc.get("first_published_at","")
    NEED(isinstance(published,str) and published[:10] == spec["date"], "Publication date mismatch")
    NEED(isinstance(doc.get("title"),str) and bool(doc["title"].strip()),"Missing title")
    html = doc.get("details",{}).get("body")
    NEED(isinstance(html,str) and bool(html.strip()),"Missing supported body")
    # Hold if an explicit content-reuse exception appears in the returned prose.
    p = Paragraphs();p.feed(html);p.close()
    NEED(not any(re.search(r"third.party copyright|not covered by the open government licen[cs]e|all rights reserved",x,re.I) for x in p.rows),"Explicit reuse exception")
    selected = []
    for group in spec["markers"]:
        found = [(i,x) for i,x in enumerate(p.rows,1) if all(m.casefold() in x.casefold() for m in group)]
        NEED(len(found)==1, "Missing or ambiguous selected paragraph")
        i, para = found[0]
        NEED(len(para)<=MAX_PARAGRAPH and not re.search(r"@[\w.-]+\.[a-z]{2,}|\b(?:Mr|Mrs|Ms|Dr)\s+[A-Z][a-z]+",para,re.I),"Unexpected personal/contact marker or size")
        selected.append((i,para))
    NEED(len({i for i,_ in selected}) == len(selected),"Overlapping selections")
    sid=EVENT+"-"+spec["id"]
    source={"source_id":sid,"publisher":spec["publisher"],"title":doc["title"],
            "published_at":published,"url":"https://www.gov.uk"+spec["path"]}
    units=[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":p} for i,p in sorted(selected)]
    return {"source":source,"units":units,"role":spec["role"],"body_sha256":SHA(html.encode()),
            "paragraph_count":len(p.rows),"selected_paragraphs":[i for i,_ in sorted(selected)]}

def prepare(docs):
    NEED(len(docs)==len(SOURCES),"Document count")
    items=[extract(spec,d) for spec,d in zip(SOURCES,docs)]
    def build(rows):
        task={"event":EVENT,"title":TITLE,"sources":[i["source"] for i in rows],
              "units":[u for i in rows for u in i["units"]]}
        v=fresh.make_view(task)
        return v,contract.build(EVENT,"D_star",v)
    a,ba=build(items[:1]);b,bb=build(items)
    NEED(b["sources"][:1]==a["sources"] and b["evidence"][:len(a["evidence"])]==a["evidence"],"Baseline not preserved")
    NEED(all(b[k]==a[k] for k in ("id","original_event","editorial_cautions")),"Non-source change")
    pa,pb=(json.loads(x.payload) for x in (ba,bb))
    NEED(pa["generationConfig"]==pb["generationConfig"] and
         pa["contents"][0]["parts"][0]["text"].split("\n資料：\n")[0]==pb["contents"][0]["parts"][0]["text"].split("\n資料：\n")[0],
         "Writer drift")
    summary={"version":VERSION,"event":EVENT,"model":contract.live.MODEL,
             "scope":"official_selected_prose_context_pair","source_requests":len(docs),"model_requests":0,
             "source_acquisition_complete":True,"publication_authorized":False,"model_requests_authorized":False,
             "semantic_evaluation_complete":False,
             "attribution":ATTRIBUTION,"license_url":OGL,
             "sources":[{k:v for k,v in i.items() if k!="units"} for i in items],
             "arms":[{"arm":label,"sources":len(v["sources"]),"units":len(v["evidence"]),
                      "payload_sha256":binding.payload_sha256,"binding_id":binding.binding_id,
                      "payload_bytes":len(binding.payload)} for label,v,binding in (("baseline",a,ba),("context",b,bb))]}
    private={"summary":summary,"views":{"baseline":a,"context":b}}
    return summary,private

def fixtures():
    return [{"base_path":s["path"],"first_published_at":s["date"]+"T12:00:00Z","title":"Fixture "+s["id"],
             "details":{"body":"".join("<p>"+ " | ".join(g)+"</p>" for g in s["markers"])}} for s in SOURCES]

class Tests(unittest.TestCase):
    def test_exact_pair(self):
        s,p=prepare(fixtures())
        self.assertEqual([r["units"] for r in s["arms"]],[6,8])
        self.assertEqual([r["sources"] for r in s["arms"]],[1,2])
        self.assertNotEqual(s["arms"][0]["binding_id"],s["arms"][1]["binding_id"])
        for arm,row in zip(("baseline","context"),s["arms"]):
            self.assertEqual(contract.build(EVENT,"D_star",p["views"][arm]).payload_sha256,row["payload_sha256"])
    def test_only_context_diff(self):
        _,p=prepare(fixtures())
        a,b=p["views"].values()
        self.assertEqual(a["evidence"],b["evidence"][:-2])
        self.assertEqual(a["sources"],b["sources"][:1])
        self.assertEqual(a["editorial_cautions"],b["editorial_cautions"])
    def test_identity(self):
        for key,value in (("base_path","/wrong"),("first_published_at","2026-12-18")):
            d=fixtures();d[0][key]=value
            with self.assertRaises(ValueError):prepare(d)
    def test_no_body(self):
        d=fixtures();d[0]["details"]={}
        with self.assertRaises(ValueError):prepare(d)
    def test_ambiguous(self):
        d=fixtures();d[1]["details"]["body"]*=2
        with self.assertRaises(ValueError):prepare(d)
    def test_missing(self):
        d=fixtures();d[0]["details"]["body"]=d[0]["details"]["body"].replace("50%","unknown")
        with self.assertRaises(ValueError):prepare(d)
    def test_explicit_exception(self):
        d=fixtures();d[0]["details"]["body"]+="<p>All rights reserved</p>"
        with self.assertRaises(ValueError):prepare(d)
    def test_exclude_unselected(self):
        d=fixtures();d[0]["details"]["body"]+="<p>UNSELECTED MARKER</p>"
        s,p=prepare(d)
        self.assertNotIn("UNSELECTED MARKER",json.dumps(p))
        self.assertNotIn("dedicated resources",json.dumps(s))
        self.assertFalse(s["model_requests_authorized"])
    def test_personal_marker(self):
        d=fixtures();d[0]["details"]["body"]=d[0]["details"]["body"].replace("50%","50% someone@example.invalid")
        with self.assertRaises(ValueError):prepare(d)
    def test_parser(self):
        p=Paragraphs();p.feed("<p>One <b>two</b> &amp; three.</p><script>bad</script><p>Four</p>")
        self.assertEqual(p.rows,["One two & three.","Four"])

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--self-test",action="store_true")
    a.add_argument("--output",type=Path)
    args=a.parse_args()
    if args.self_test:
        unittest.main(argv=[__file__])
        return
    NEED(args.output is not None,"Output required")
    args.output.mkdir(parents=True,exist_ok=False)
    docs=[]
    try:
        for spec in SOURCES:docs.append(retrieve(spec))
        summary,private=prepare(docs)
        (args.output/"source-pair-private.json").write_text(json.dumps(private,ensure_ascii=False,indent=2)+"\n")
    except Exception as e:
        # No returned content or error message exposing source/payload is logged.
        summary={"version":VERSION,"event":EVENT,"source_acquisition_complete":False,
                 "documents_received":len(docs),"error_type":type(e).__name__,
                 "model_requests":0,"model_requests_authorized":False,"publication_authorized":False}
        (args.output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(json.dumps(summary),flush=True)
        raise SystemExit(1)
    (args.output/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=="__main__":main()
