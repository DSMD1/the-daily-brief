"""V58.10.2: one bounded source-only recovery of the fixed KU71 cases.
Tighten the routine coverage marker; isolate and retain each valid source/case.
No new URLs, source substitutions, model requests, retries or publication.
"""
import argparse
import copy
import json
import unittest
from pathlib import Path
from urllib.error import HTTPError

import test_writer_real_event_batch_preparation as old

VERSION = "58.10.2"
PREVIOUS_RUN = "51625634154"
CASES = copy.deepcopy(old.CASES)
# Desk-reviewed body prose includes "being made"; similar summary bullet does not.
# Actual API body not retained, so the precise previous failure mechanism is unproven.
s=CASES[0]["sources"][0]
s["markers"]=tuple((k,g+("being made",) if k=="coverage" else g) for k,g in s["markers"])

NEED,SHA,CANON=old.NEED,old.SHA,old.CANON
MAX_REQUESTS=old.MAX_REQUESTS

def plan_check():
    old.plan_check()
    expected=copy.deepcopy(CASES)
    expected[0]["sources"][0]["markers"]=old.CASES[0]["sources"][0]["markers"]
    NEED(expected==old.CASES,"Unexpected recovery plan drift")

def match_count(spec,doc,key):
    """Metadata only; distinguish no match from ambiguity, not a selection bypass."""
    markers=dict(spec["markers"])
    if key not in markers:return None
    try:
        html=doc.get("details",{}).get("body")
        parser=old.ParagraphInventory();parser.feed(html);parser.close()
        group=markers[key]
        return sum(not quoted and all(m.casefold() in t.casefold() for m in group)
                   for t,quoted in parser.rows)
    except (ValueError,TypeError,AttributeError):return None

def selected(case,spec,doc):
    units,index,audit=old.extract(case,spec,doc)
    return {"event":case["event"],"source_slot":spec["id"],"source":audit["source"],
            "units":units,"marker_units":index,"audit":audit}

def build_case(case,items):
    """Recreate identical D view and old Cloudflare adapter; references stay private."""
    NEED([x["source_slot"] for x in items]==[s["id"] for s in case["sources"]] and
         all(i["event"]==case["event"] for i in items),"Case source census")
    units=[];sources=[];idx={};audits=[]
    for spec,item in zip(case["sources"],items):
        sid=case["event"]+"-"+spec["id"]
        NEED(item["source"]["source_id"]==sid and item["source"]["url"]=="https://www.gov.uk"+spec["path"] and
             item["source"]["published_at"][:10]==spec["date"] and item["source"]["publisher"]==spec["publisher"] and
             item["audit"]["source"]==item["source"] and item["audit"]["role"]==spec["role"],"Selected scope drift")
        NEED(set(item["marker_units"])=={k for k,_ in spec["markers"]} and
             set(item["marker_units"].values())=={u["unit_id"] for u in item["units"]} and
             len(item["units"])==len(spec["markers"]),"Selected marker census")
        units.extend(item["units"]);sources.append(item["source"]);idx.update(item["marker_units"]);audits.append(item["audit"])
    size=sum(len(u["text"]) for u in units)
    NEED(size<=old.MAX_PACKET_CHARS,"Packet text bound")
    view=old.fresh.make_view({"event":case["event"],"title":case["title"],"sources":sources,"units":units})
    original=old.contract.build(case["event"],"D_star",view)
    binding=old.candidate.from_original(case["arm"],original)
    refs=[{"id":q[0],"priority":q[1],"question":q[2],"support_unit_ids":[idx[k] for k in q[3]],"assessment_hint":q[4]} for q in case["questions"]]
    row={**old.candidate.row_metadata(binding),"stratum":case["stratum"],"sources":len(sources),"units":len(units),
         "source_chars":size,"reference_items":len(refs),"context_source_count":len(sources)-1}
    return {"event":case["event"],"stratum":case["stratum"],"arm":case["arm"],"view":view,
            "sources_audit":audits,"reader_reference":refs,"binding":row}

def snapshot(source_results,items,case_results,complete,finished):
    attempts=len(source_results);retrieved=sum(x["retrieved"] for x in source_results)
    sizes=[c["binding"]["source_chars"] for c in complete]
    order_ok=(len(sizes)==3 and sizes[0]<min(sizes[1:]))
    success=finished and len(complete)==len(CASES) and attempts==MAX_REQUESTS and order_ok
    summary={"version":VERSION,"previous_run":PREVIOUS_RUN,"scope":"same_fixed_cases_isolated_recovery",
             "provider":old.candidate.PROVIDER,"model":old.candidate.MODEL,
             "source_request_ceiling":MAX_REQUESTS,"source_requests_attempted":attempts,
             "documents_received":retrieved,"selected_sources":len(items),"complete_cases":len(complete),
             "source_acquisition_complete":success,"workload_order_valid":order_ok,
             "finished":finished,"model_requests":0,"model_requests_authorized":False,
             "semantic_evaluation_complete":False,"publication_authorized":False,
             "attribution":old.official.ATTRIBUTION,"license_url":old.official.OGL,
             "source_results":source_results,"case_results":case_results,
             "cases":[c["binding"] for c in complete]}
    return summary,{"summary":summary,"selected_sources":items,"cases":complete}

def execute(fetch,save):
    plan_check();results=[];items=[];case_results=[];complete=[]
    def checkpoint(finished=False):
        s,p=snapshot(results,items,case_results,complete,finished)
        save(s,p)
        return s,p
    checkpoint()
    for case in CASES:
        local=[]
        # Preserve all independent source selections even if another source fails.
        for spec in case["sources"]:
            NEED(len(results)<MAX_REQUESTS,"Source ceiling")
            row={"event":case["event"],"source_slot":spec["id"],"retrieved":False,"outcome":"attempt_reserved"}
            results.append(row);checkpoint()
            try:
                doc=fetch(spec);row["retrieved"]=True
            except Exception as err:
                row.update(outcome="retrieval_held",error_type=type(err).__name__)
                if isinstance(err,HTTPError):row["http_status"]=err.code
                checkpoint();continue
            try:
                item=selected(case,spec,doc)
                items.append(item);local.append(item)
                row.update(outcome="selected",units=len(item["units"]))
            except Exception as err:
                row.update(outcome="selection_held",error_type=type(err).__name__)
                if isinstance(err,old.MarkerError):
                    row.update(failed_marker=err.key,matching_paragraphs=match_count(spec,doc,err.key))
            checkpoint()
        cr={"event":case["event"],"stratum":case["stratum"],"selected_sources":len(local)}
        if len(local)!=len(case["sources"]):
            cr["outcome"]="held_missing_source"
        else:
            try:
                packet=build_case(case,local);complete.append(packet)
                cr["outcome"]="prepared"
            except Exception as err:
                cr.update(outcome="held_packet_build",error_type=type(err).__name__)
        case_results.append(cr);checkpoint()
    # Config parity including exact old provider and model settings.
    configs=[]
    for c in complete:
        b=old.candidate.from_original(c["arm"],old.contract.build(c["event"],"D_star",c["view"]))
        configs.append({k:v for k,v in old.contract.strict_json(b.payload.decode()).items() if k!="messages"})
    NEED(all(c==configs[0] for c in configs),"Provider configuration drift")
    return checkpoint(True)

def fixture_docs():
    docs=old.fixtures()
    path=CASES[0]["sources"][0]["path"]
    # Synthetic two matching broad phrases, only one contains the narrower prose marker.
    docs[path]["details"]["body"]=docs[path]["details"]["body"].replace("almost all | motorways | major A roads",
               "almost all | motorways | major A roads | being made")
    return docs

class Tests(unittest.TestCase):
    def setUp(self):
        self.docs=fixture_docs();self.calls=[];self.saves=[]
        self.path=CASES[0]["sources"][0]["path"]
    def run_fixture(self):
        def fetch(spec):
            path=spec["path"];self.calls.append(path)
            v=self.docs[path]
            if isinstance(v,Exception):raise v
            return v
        return execute(fetch,lambda s,p:self.saves.append(copy.deepcopy(s)))
    def test_plan_only_marker(self):
        plan_check();self.assertEqual(len(CASES),3)
    def test_all_complete(self):
        s,p=self.run_fixture()
        self.assertTrue(s["source_acquisition_complete"]);self.assertEqual(s["complete_cases"],3)
        self.assertEqual(s["source_requests_attempted"],4);self.assertEqual(len(self.calls),4)
        self.assertFalse(s["model_requests_authorized"]);self.assertEqual(s["model_requests"],0)
        self.assertEqual(set(x["event"] for x in p["cases"]),{c["event"] for c in CASES})
        self.assertEqual(s["case_results"][0]["outcome"],"prepared")
    def test_disambiguate_bullet(self):
        self.docs[self.path]["details"]["body"]+="<p>almost all motorways and major A roads in a synthetic bullet</p>"
        with self.assertRaises(old.MarkerError):old.extract(old.CASES[0],old.CASES[0]["sources"][0],self.docs[self.path])
        s,p=self.run_fixture()
        self.assertTrue(s["source_acquisition_complete"]);self.assertEqual(s["complete_cases"],3)
        self.assertNotIn("synthetic bullet",json.dumps(p))
    def test_missing_source_does_not_discard_others(self):
        self.docs[self.path]["details"]["body"]=self.docs[self.path]["details"]["body"].replace("being made","absent")
        s,p=self.run_fixture()
        self.assertFalse(s["source_acquisition_complete"]);self.assertEqual(s["complete_cases"],2)
        self.assertEqual(s["selected_sources"],3)
        self.assertEqual(s["source_results"][0]["matching_paragraphs"],0)
        self.assertEqual(s["source_results"][0]["failed_marker"],"coverage")
        self.assertEqual(len(self.calls),4)
    def test_ambiguity_stays_held(self):
        self.docs[self.path]["details"]["body"]+="<p>almost all motorways major A roads being made synthetic duplicate</p>"
        s,p=self.run_fixture()
        self.assertEqual(s["complete_cases"],2);self.assertEqual(s["source_results"][0]["matching_paragraphs"],2)
        self.assertFalse(s["source_acquisition_complete"])
    def test_partial_context_retains_valid_source(self):
        spec=CASES[2]["sources"][1]
        self.docs[spec["path"]]=HTTPError("https://example.invalid",503,"",{},None)
        s,p=self.run_fixture()
        self.assertEqual(s["complete_cases"],2);self.assertEqual(s["selected_sources"],3)
        self.assertEqual(s["source_results"][-1]["http_status"],503)
        self.assertEqual(self.calls.count(spec["path"]),1)
        self.assertTrue(any(x["event"]==CASES[2]["event"] and x["source_slot"]=="S1" for x in p["selected_sources"]))
        self.assertNotIn(CASES[2]["event"],[c["event"] for c in p["cases"]])
    def test_original_unaffected_two_cases(self):
        baseline,_=old.prepare(old.fixtures())
        s,p=self.run_fixture()
        self.assertEqual(s["cases"][1:],baseline["cases"][1:])
    def test_no_public_content_or_reference(self):
        s,p=self.run_fixture()
        t=json.dumps(s);self.assertNotIn("synthetic fixture",t);self.assertNotIn("assessment_hint",t)
        self.assertIn("synthetic fixture",json.dumps(p))
        for c in p["cases"]:
            b=old.candidate.from_original(c["arm"],old.contract.build(c["event"],"D_star",c["view"]))
            self.assertEqual(b.binding_id,c["binding"]["candidate_binding_id"])
            self.assertNotIn("assessment_hint",b.payload.decode())
    def test_checkpoints(self):
        s,p=self.run_fixture()
        reserved=[x for x in self.saves if x["source_results"] and x["source_results"][-1]["outcome"]=="attempt_reserved"]
        self.assertEqual(len(reserved),4)
        self.assertTrue(self.saves[-1]["finished"])
    def test_other_boundary_unchanged(self):
        self.docs[self.path]["details"]["body"]+="<p>All rights reserved</p>"
        s,p=self.run_fixture()
        self.assertEqual(s["complete_cases"],2);self.assertEqual(s["source_results"][0]["outcome"],"selection_held")
        self.assertEqual(s["source_results"][0]["error_type"],"ValueError")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    NEED(a.output is not None,"Output required")
    a.output.mkdir(parents=True,exist_ok=False)
    def save(summary,private):
        old.candidate.atomic(a.output/"source-batch-private.json",private)
        old.candidate.atomic(a.output/"summary.json",summary)
    summary,_=execute(old.retrieve,save)
    print(json.dumps(summary),flush=True)
    if not summary["source_acquisition_complete"]:raise SystemExit(1)
if __name__=="__main__":main()
