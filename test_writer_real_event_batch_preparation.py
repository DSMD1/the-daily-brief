"""V58.10.1: bounded source-only preparation for three real-event Writer cases.
Four exact GOV.UK Content API GETs at most. No model request or publication.
The prospective Cloudflare payloads reuse the existing D and KU69 adapter.
"""
import argparse
import json
import re
import unittest
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, build_opener
from unittest.mock import patch

import test_writer_official_context_pair as official
import test_writer_cloudflare_context_pair as candidate
import test_writer_single_event_contract as contract
import test_writer_fresh_direct_writing as fresh

VERSION = "58.10.1"
NEED, SHA, CANON = contract.need, contract.sha, contract.canonical
MAX_REQUESTS = 4
MAX_PACKET_CHARS = 9000
# Manually selected, fixed before acquisition; not discovery coverage or representative
# random sampling. Short unique marker fragments, not substitute source text.
CASES = (
    {
        "event":"UK-FESTIVE-ROADS-20261218", "stratum":"routine",
        "title":"England strategic road network festive roadworks arrangements, 18 December 2026",
        "arm":"baseline",
        "sources":(
            {"id":"S1","role":"announcement","date":"2026-12-18",
             "publisher":"UK Department for Transport / National Highways",
             "path":"/government/news/thousands-of-miles-of-roadworks-lifted-for-smoother-festive-getaways",
             "title_markers":("roadworks","festive"),
             "markers":(("works",("National Highways","lifting or completing","miles")),
                        ("coverage",("almost all","motorways","major A roads")),
                        ("traffic",("3.53 billion","vehicle miles","3 January 2027")))},
        ),
        "questions":(
            ("R1","core","What changed for festive travel?",("works","coverage"),
             "Roadworks are lifted or finished on many strategic routes; do not imply every road or zero remaining work."),
            ("R2","core","What period and travel measure are reported?",("traffic",),
             "18 Dec 2026–3 Jan 2027; projected 3.53 billion vehicle-miles, not an actual count of motorists or journeys."),
            ("R3","depth","Does the announcement establish the traffic outcome?",("coverage","traffic"),
             "Attribute the expected reduction in disruption; distinguish prediction from observed results."),
        ),
    },
    {
        "event":"UK-DIGIT-20261221","stratum":"complex",
        "title":"UK Treasury updates Digital Gilt Instrument pilot market arrangements, 21 December 2026",
        "arm":"baseline",
        "sources":(
            {"id":"S1","role":"announcement","date":"2026-12-21",
             "publisher":"HM Treasury",
             "path":"/government/news/bloomberg-lseg-and-tradeweb-to-support-trading-in-uk-digital-instrument",
             "title_markers":("digital instrument","tradeweb"),
             "markers":(("trading",("Bloomberg","Tradeweb","settling","HSBC Orion","LSEG DSD")),
                        ("pricing",("pricing visible","reference prices")),
                        ("listing",("July 2026","London Stock Exchange","main market")),
                        ("purpose",("pilot","practical evidence","after issuance")),
                        ("event",("investor event","early next year")),
                        ("issuance",("Q1 2027",)),
                        ("design",("short-dated","on-chain settlement","main debt management programme")))},
        ),
        "questions":(
            ("D1","core","Which organisations support trading and how will settlement work?",("trading",),
             "Distinguish Bloomberg/Tradeweb trading platforms from HSBC Orion/LSEG DSD settlement and their link."),
            ("D2","core","What is intended for pricing and listing?",("pricing","listing"),
             "Planned visible pricing/reference prices and previously announced main-market listing; no implication that the bond is trading already."),
            ("D3","core","What is the issuance status and investor-event timeline?",("issuance","event"),
             "Pilot issuance planned by Q1 2027; investor event planned early the next year, exact date not supplied here."),
            ("D4","depth","What is being tested and how does it differ from ordinary debt issuance?",("purpose","design"),
             "Digital, short-dated, on-chain settlement in the regulatory sandbox, separate from the core debt programme; no claim of already-proven benefits."),
        ),
    },
    {
        "event":"UK-FOSSE-GREEN-20261222","stratum":"context",
        "title":"Fosse Green Energy project consent and wider energy approval context, 22 December 2026",
        "arm":"context",
        "sources":(
            {"id":"S1","role":"announcement","date":"2026-12-22",
             "publisher":"UK Department for Energy Security and Net Zero",
             "path":"/government/news/energy-leads-governments-drive-to-reindustrialise-britain",
             "title_markers":("energy","reindustrialise"),
             "markers":(("approval",("Fosse Green Energy","Lincolnshire","37 since July 2024")),
                        ("potential",("£90 million","potential community benefits","lifetime")),
                        ("bill",("Energy Independence Bill","mandatory","eligible new solar")),
                        ("caveat",("£90 million","rather than guaranteed payments")))},
            {"id":"S2","role":"related official technical and procedural context","date":"2026-12-22",
             "publisher":"UK Planning Inspectorate",
             "path":"/government/news/fosse-green-energy-development-consent-decision-announced",
             "title_markers":("Fosse Green Energy","development consent"),
             "markers":(("capacity",("in excess of 50MW","energy storage","grid connection")),
                        ("application",("18 July 2025","15 August 2025")),
                        ("recommendation",("06 October 2026","recommendations")))},
        ),
        "questions":(
            ("F1","core","What decision was made and what wider approval counts does government report?",("approval",),
             "Fosse Green solar project approved in Lincolnshire, 15 major energy projects this year and 37 since July 2024; counts are approvals, not operating facilities."),
            ("F2","depth","What does the additional planning source establish about the project?",("capacity","application","recommendation"),
             "Anticipated capacity above 50 MW, solar/storage/grid features, submission, examination acceptance and recommendation dates; not proof of construction, commissioning or actual generation."),
            ("F3","core","What does the approximate community-benefits figure mean?",("potential","caveat"),
             "About £90m over project lifetimes across relevant developers' published commitments/proposals, not guaranteed payments or Fosse Green's own award."),
            ("F4","depth","What is the status of the community-benefits requirement?",("bill",),
             "A government legislative proposal for eligible projects; do not present the bill as proof a new rule is already in effect."),
            ("F5","depth","Is the planning source independent corroboration?",("approval","capacity","application"),
             "Related official agency source adds technical and procedural depth; both official, not independent reporting."),
        ),
    },
)

class ParagraphInventory(HTMLParser):
    """Keep original p-block indices, flag quotation blocks, no media/link targets."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]; self.current=None; self.quote=0; self.hidden=0; self.quoted=False
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style"}: self.hidden+=1
        if tag=="blockquote" and not self.hidden: self.quote+=1
        if tag=="p" and not self.hidden:
            NEED(self.current is None,"Nested p")
            self.current=[];self.quoted=bool(self.quote)
    def handle_endtag(self,tag):
        if tag in {"script","style"}:self.hidden=max(0,self.hidden-1)
        if tag=="p" and self.current is not None:
            s=" ".join("".join(self.current).split())
            if s:self.rows.append((s,self.quoted))
            self.current=None
        if tag=="blockquote" and not self.hidden:self.quote=max(0,self.quote-1)
    def handle_data(self,data):
        if self.current is not None and not self.hidden:self.current.append(data)

def plan_check():
    NEED(tuple(c["stratum"] for c in CASES)==("routine","complex","context"),"Case order")
    NEED(len({c["event"] for c in CASES})==3 and len({s["path"] for c in CASES for s in c["sources"]})==MAX_REQUESTS,"Case/source census")
    for c in CASES:
        NEED(len(c["sources"])==(2 if c["stratum"]=="context" else 1),"Scope")
        NEED(c["arm"]==("context" if c["stratum"]=="context" else "baseline"),"Adapter choice")
        keys=[k for s in c["sources"] for k,_ in s["markers"]]
        NEED(len(keys)==len(set(keys)) and len({q[0] for q in c["questions"]})==len(c["questions"]),"Reference identity")
        NEED(all(set(q[3])<=set(keys) and q[1] in {"core","depth"} for q in c["questions"]),"Reference linkage")

def retrieve(spec):
    NEED(re.fullmatch(r"/government/news/[a-z0-9-]+",spec["path"]) is not None,"Unapproved path")
    req=Request(official.API+spec["path"],headers={"Accept":"application/json","User-Agent":"TheDailyBriefResearch/58.10.1"})
    with build_opener(official.NoRedirect()).open(req,timeout=25) as response:
        NEED(response.geturl()==req.full_url,"Redirect declined")
        raw=response.read(official.MAX_BYTES+1)
    NEED(len(raw)<=official.MAX_BYTES,"Response bound")
    return contract.strict_json(raw.decode("utf-8"))

def extract(case,spec,doc):
    NEED(doc.get("base_path")==spec["path"],"Returned path mismatch")
    published=doc.get("first_published_at","")
    NEED(isinstance(published,str) and published[:10]==spec["date"],"Publication date mismatch")
    dt=datetime.fromisoformat(published.replace("Z","+00:00"))
    NEED(dt.tzinfo is not None,"Unzoned publication date")
    title=doc.get("title")
    NEED(isinstance(title,str) and all(x.casefold() in title.casefold() for x in spec["title_markers"]),"Unexpected title")
    html=doc.get("details",{}).get("body")
    NEED(isinstance(html,str) and bool(html.strip()),"Missing body")
    parser=ParagraphInventory();parser.feed(html);parser.close()
    NEED(parser.current is None,"Unclosed paragraph")
    NEED(not any(re.search(r"third.party copyright|not covered by the open government licen[cs]e|all rights reserved",x,re.I) for x,_ in parser.rows),"Explicit reuse exception")
    selected=[]
    for key,group in spec["markers"]:
        found=[(i,text) for i,(text,quoted) in enumerate(parser.rows,1) if not quoted and all(x.casefold() in text.casefold() for x in group)]
        if len(found)!=1:raise MarkerError(key)
        i,text=found[0]
        NEED(len(text)<=official.MAX_PARAGRAPH and not re.search(r"@[\w.-]+\.[a-z]{2,}|\b(?:Mr|Mrs|Ms|Dr)\s+[A-Z][a-z]+",text,re.I),"Unexpected personal/contact marker or size")
        selected.append((i,key,text))
    NEED(len({i for i,_,_ in selected})==len(selected),"Overlapping paragraph selection")
    sid=case["event"]+"-"+spec["id"]
    source={"source_id":sid,"publisher":spec["publisher"],"title":title,"published_at":published,"url":"https://www.gov.uk"+spec["path"]}
    units=[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":text} for i,_,text in sorted(selected)]
    index={key:f"{sid}-P{i}" for i,key,_ in selected}
    audit={"source":source,"role":spec["role"],"body_sha256":SHA(html.encode()),"paragraph_count":len(parser.rows),
           "selected_paragraphs":[i for i,_,_ in sorted(selected)]}
    return units,index,audit

class SourcePacketError(ValueError):
    def __init__(self,event,source_id,cause,marker=None):
        super().__init__("Source packet selection failed")
        self.event=event;self.source_id=source_id;self.cause=cause;self.marker=marker

class MarkerError(ValueError):
    def __init__(self,key):
        super().__init__("Missing or ambiguous selected paragraph")
        self.key=key

def prepare(docs):
    plan_check()
    NEED(set(docs)=={s["path"] for c in CASES for s in c["sources"]},"Exact document census")
    private_cases=[];rows=[];configs=[]
    for case in CASES:
        all_units=[];sources=[];idx={};audits=[]
        for spec in case["sources"]:
            try:
                units,index,audit=extract(case,spec,docs[spec["path"]])
            except Exception as err:
                raise SourcePacketError(case["event"],spec["id"],type(err).__name__,
                                        err.key if isinstance(err,MarkerError) else None) from None
            all_units.extend(units);idx.update(index);sources.append(audit["source"]);audits.append(audit)
        size=sum(len(u["text"]) for u in all_units)
        NEED(size<=MAX_PACKET_CHARS,"Packet text bound")
        task={"event":case["event"],"title":case["title"],"sources":sources,"units":all_units}
        view=fresh.make_view(task)
        original=contract.build(case["event"],"D_star",view)
        bound=candidate.from_original(case["arm"],original)
        req=contract.strict_json(bound.payload.decode())
        configs.append({k:v for k,v in req.items() if k!="messages"})
        # Rubric is separately stored; never include expected facts/questions in Writer view.
        reference=[{"id":q[0],"priority":q[1],"question":q[2],"support_unit_ids":[idx[k] for k in q[3]],"assessment_hint":q[4]} for q in case["questions"]]
        row={**candidate.row_metadata(bound),"stratum":case["stratum"],"sources":len(sources),"units":len(all_units),
             "source_chars":size,"reference_items":len(reference),"context_source_count":len(sources)-1}
        rows.append(row)
        private_cases.append({"event":case["event"],"stratum":case["stratum"],"arm":case["arm"],"view":view,
                              "sources_audit":audits,"reader_reference":reference,"binding":row})
    NEED(all(c==configs[0] for c in configs),"Model settings changed")
    NEED(rows[0]["source_chars"]<rows[1]["source_chars"] and rows[0]["source_chars"]<rows[2]["source_chars"],
         "Routine packet not smaller than both others")
    summary={"version":VERSION,"scope":"three_selected_official_real_events","provider":candidate.PROVIDER,"model":candidate.MODEL,
             "source_request_ceiling":MAX_REQUESTS,"source_requests":len(docs),"source_acquisition_complete":True,
             "model_requests":0,"model_requests_authorized":False,"semantic_evaluation_complete":False,"publication_authorized":False,
             "attribution":official.ATTRIBUTION,"license_url":official.OGL,"cases":rows}
    return summary,{"summary":summary,"cases":private_cases}

def fixtures():
    docs={}
    for c in CASES:
        for s in c["sources"]:
            # Synthetic marker-only body (not actual retrieved prose); vary length by group count.
            title="Fake fixture: "+" ".join(s["title_markers"])
            html="".join("<p>"+ " | ".join(g)+" "+("synthetic fixture "*8)+"</p>" for _,g in s["markers"])
            docs[s["path"]]={"base_path":s["path"],"first_published_at":s["date"]+"T12:00:00Z",
                              "title":title,"details":{"body":html}}
    return docs

class Tests(unittest.TestCase):
    def path(self):return CASES[0]["sources"][0]["path"]
    def test_three_cases(self):
        s,p=prepare(fixtures())
        self.assertEqual(s["source_requests"],4)
        self.assertEqual([r["units"] for r in s["cases"]],[3,7,7])
        self.assertEqual([r["sources"] for r in s["cases"]],[1,1,2])
        self.assertFalse(s["model_requests_authorized"])
        self.assertEqual(len({r["candidate_binding_id"] for r in s["cases"]}),3)
    def test_exact_binding_replay(self):
        s,p=prepare(fixtures())
        for c,r in zip(p["cases"],s["cases"]):
            b=candidate.from_original(c["arm"],contract.build(c["event"],"D_star",c["view"]))
            self.assertEqual(b.payload_sha256,r["candidate_payload_sha256"])
            self.assertEqual(b.binding_id,r["candidate_binding_id"])
            self.assertNotIn("assessment_hint",b.payload.decode())
            for q in c["reader_reference"]:
                self.assertTrue(set(q["support_unit_ids"])<={u["unit_id"] for u in c["view"]["evidence"]})
    def test_distinct_events(self):
        _,p=prepare(fixtures());cs=p["cases"]
        for i,c in enumerate(cs):
            self.assertTrue(all(x["source_id"].startswith(c["event"]+"-") for x in c["view"]["evidence"]))
            for j,d in enumerate(cs):
                if i!=j:self.assertFalse({u["unit_id"] for u in c["view"]["evidence"]}&{u["unit_id"] for u in d["view"]["evidence"]})
    def test_missing_document(self):
        d=fixtures();del d[self.path()]
        with self.assertRaises(ValueError):prepare(d)
    def test_identity(self):
        for k,v in (("base_path","/wrong"),("first_published_at","2026-12-19T12:00:00Z"),("title","wrong")):
            d=fixtures();d[self.path()][k]=v
            with self.assertRaises(ValueError):prepare(d)
    def test_unzoned(self):
        d=fixtures();d[self.path()]["first_published_at"]="2026-12-18T12:00:00"
        with self.assertRaises(ValueError):prepare(d)
    def test_missing_marker(self):
        d=fixtures();d[self.path()]["details"]["body"]=d[self.path()]["details"]["body"].replace("vehicle miles","absent")
        with self.assertRaises(ValueError):prepare(d)
    def test_failure_identity(self):
        d=fixtures();d[self.path()]["details"]["body"]=d[self.path()]["details"]["body"].replace("vehicle miles","absent")
        with self.assertRaises(SourcePacketError) as ctx:prepare(d)
        self.assertEqual((ctx.exception.event,ctx.exception.source_id,ctx.exception.marker),
                         (CASES[0]["event"],"S1","traffic"))
    def test_ambiguous_marker(self):
        d=fixtures();d[self.path()]["details"]["body"]*=2
        with self.assertRaises(ValueError):prepare(d)
    def test_quote_not_evidence(self):
        d=fixtures();d[self.path()]["details"]["body"]+="<blockquote><p>National Highways lifting or completing miles quoted text</p></blockquote>"
        s,p=prepare(d)
        self.assertEqual(s["cases"][0]["units"],3)
        self.assertNotIn("quoted text",json.dumps(p))
    def test_quote_only_rejected(self):
        d=fixtures();d[self.path()]["details"]["body"]="<blockquote>"+d[self.path()]["details"]["body"]+"</blockquote>"
        with self.assertRaises(ValueError):prepare(d)
    def test_reuse_exception(self):
        d=fixtures();d[self.path()]["details"]["body"]+="<p>All rights reserved</p>"
        with self.assertRaises(ValueError):prepare(d)
    def test_contact_marker(self):
        d=fixtures();d[self.path()]["details"]["body"]=d[self.path()]["details"]["body"].replace("vehicle miles","vehicle miles someone@example.invalid")
        with self.assertRaises(ValueError):prepare(d)
    def test_public_summary_has_no_source_text(self):
        s,p=prepare(fixtures())
        self.assertNotIn("synthetic fixture",json.dumps(s));self.assertNotIn("reader_reference",json.dumps(s))
        self.assertIn("synthetic fixture",json.dumps(p))
    def test_bound(self):
        d=fixtures();d[self.path()]["details"]["body"]=d[self.path()]["details"]["body"].replace("vehicle miles","vehicle miles"+" x"*5000)
        with self.assertRaises(ValueError):prepare(d)
    def test_exact_transport(self):
        spec=CASES[0]["sources"][0]
        with patch(__name__+".build_opener") as mock:
            resp=mock.return_value.open.return_value.__enter__.return_value
            resp.geturl.return_value=official.API+spec["path"]
            resp.read.return_value=b"{}"
            self.assertEqual(retrieve(spec),{})
            req=mock.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,official.API+spec["path"]);self.assertEqual(req.get_method(),"GET")
            self.assertEqual(mock.return_value.open.call_count,1)

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.output is not None,"Output required")
    a.output.mkdir(parents=True,exist_ok=False)
    docs={};attempts=0;stage="plan";last_event=None;last_source=None
    try:
        plan_check()
        for case in CASES:
            for spec in case["sources"]:
                NEED(attempts<MAX_REQUESTS,"Source attempt ceiling")
                stage="retrieval";last_event=case["event"];last_source=spec["id"]
                attempts+=1
                docs[spec["path"]]=retrieve(spec)
        stage="selection";last_event=None;last_source=None
        summary,private=prepare(docs)
        stage="archive_preparation"
        candidate.atomic(a.output/"source-batch-private.json",private)
    except Exception as e:
        summary={"version":VERSION,"source_request_ceiling":MAX_REQUESTS,"source_requests_attempted":attempts,
                 "documents_received":len(docs),"source_acquisition_complete":False,"error_type":type(e).__name__,
                 "failure_stage":stage,"failed_event":last_event,"failed_source":last_source,
                 "model_requests":0,"model_requests_authorized":False,"publication_authorized":False}
        if isinstance(e,SourcePacketError):
            summary.update(failed_event=e.event,failed_source=e.source_id,selection_error_type=e.cause,failed_marker=e.marker)
        # Error text may contain private source fragments; publish only class and fixed plan IDs.
        candidate.atomic(a.output/"summary.json",summary);print(json.dumps(summary),flush=True);raise SystemExit(1)
    candidate.atomic(a.output/"summary.json",summary)
    print(json.dumps(summary),flush=True)

if __name__=="__main__":main()
