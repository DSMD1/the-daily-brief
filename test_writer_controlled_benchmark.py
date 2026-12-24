"""V58.7.1 offline preparation: original fictional news; never sends a request.
Reuse the exact historical D vs integrated D prompt and output contract.
Reference is analyst-only; no live source, publication, or model authority.
"""
import argparse
import copy
import json
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import test_writer_single_event_contract as contract
import test_writer_fresh_direct_writing as fresh
import test_writer_integrated_source_check as integrated

VERSION = "58.7.1"
ROOT = Path(__file__).resolve().parent / "fixtures" / "v58.7.1"
PINS = {
    "source-cases.json": "6813076e2bac9b06956b1cde2cbcb80482e544ba225da1591c10b2cb4caceb8e",
    "editorial-reference.json": "3f62fa68a749d2a29b4beb694e7fb9049c3e0c1c345782cc862366abda336b22",
}
EVENTS = ("F71-01", "F71-02")
BASE, NEW = integrated.BASELINE, integrated.INTEGRATED
ORDER = ((EVENTS[0], BASE), (EVENTS[0], NEW), (EVENTS[1], NEW), (EVENTS[1], BASE))
need, sha, canonical = contract.need, contract.sha, contract.canonical

def load(root=ROOT):
    data = []
    for name, digest in PINS.items():
        raw = (root / name).read_bytes()
        need(sha(raw) == digest, "Frozen fixture or reference changed")
        data.append(contract.strict_json(raw.decode("utf-8")))
    return data

def prepare(source, reference):
    need(source["version"] == reference["version"] == VERSION and
         source["scope"] == "original_fictional_research_only" and
         reference["scope"] == "analyst_only_nonexhaustive" and
         source["publication_authorized"] is reference["publication_authorized"] is False and
         source["model_requests_authorized"] is reference["assessment"]["model_requests_authorized"] is False,
         "Research scope/authority")
    need(tuple(c["event"] for c in source["cases"]) == tuple(c["event"] for c in reference["cases"]) == EVENTS,
         "Frozen case order")
    cases = {}
    for c, ref in zip(source["cases"], reference["cases"]):
        e = c["event"]
        need(set(c) == {"event", "title", "articles"} and c["title"].startswith("Fictional exercise: "),
             "Fictional event identity")
        need(len(c["articles"]) == 2, "Source count")
        task = {"event":e, "title":c["title"], "sources":[], "units":[]}
        hosts = set()
        for i, article in enumerate(c["articles"], 1):
            need(set(article) == {"publisher","title","published_at","url","paragraphs"}, "Source fields")
            host = urlsplit(article["url"]).hostname
            need(host and host.endswith(".invalid") and article["publisher"].startswith("Fictional "),
                 "Synthetic source only")
            need(host not in hosts, "Duplicate source identity")
            hosts.add(host)
            paras = article["paragraphs"]
            need(len(paras) == 7 and all(isinstance(p,str) and len(p.split()) >= 20 for p in paras),
                 "Frozen paragraph census")
            sid = f"{e}-S{i}"
            task["sources"].append({"source_id":sid, **{k:article[k] for k in ("publisher","title","published_at","url")}})
            task["units"].extend({"source_id":sid,"unit_id":f"{sid}-P{j}","text":p} for j,p in enumerate(paras,1))
        ids = {x["unit_id"] for x in task["units"]}
        need(len(ids)==14 and len(ref["reader_questions"])==3 and len(ref["reference"])==6, "Reference census")
        need(len({r["id"] for r in ref["reference"]})==6 and
             all(r["refs"] and set(r["refs"]) <= ids and r["type"] in {"material","positive_depth"}
                 and r["expectation"].strip() for r in ref["reference"]), "Reference scope")
        need(sum(r["type"]=="material" for r in ref["reference"])==4, "Material census")
        view = fresh.make_view(task)
        pair = integrated.build_pair(e,view)
        cases[e] = {"view":view,"pair":pair,"reference":ref}
    need(len({cases[e]["pair"][a].binding_id for e,a in ORDER})==4, "Unique bindings")
    return cases

def make_plan(cases):
    """A reproducible plan of hashes and counts, NOT execution authorization."""
    rows = []
    for event,arm in ORDER:
        b=cases[event]["pair"][arm]
        rows.append({"event":event,"arm":arm,"payload_sha256":b.payload_sha256,
                     "binding_id":b.binding_id,"payload_bytes":len(b.payload),
                     "input_units":len(cases[event]["view"]["evidence"])})
    return {"version":VERSION,"scope":"fictional_offline_preparation",
            "input_sha256":PINS,"model":contract.live.MODEL,
            "configuration":json.loads(cases[EVENTS[0]]["pair"][BASE].payload)["generationConfig"],
            "prompt_sha256":sha(contract.prompt().encode()),
            "integrated_delta_sha256":sha(integrated.SOURCE_CHECK.encode()),
            "views":[{"event":e,"view_sha256":sha(canonical(cases[e]["view"])),
                      "sources":len(cases[e]["view"]["sources"]),"units":len(cases[e]["view"]["evidence"]),
                      "words":sum(len(u["text"].split()) for u in cases[e]["view"]["evidence"]),
                      "reader_questions":len(cases[e]["reference"]["reader_questions"]),
                      "reference_items":len(cases[e]["reference"]["reference"])} for e in EVENTS],
            "planned_pairs":2,"planned_attempt_ceiling":4,"bindings":rows,
            "publisher_requests":0,"model_requests":0,"actual_drafts":0,
            "model_requests_authorized":False,"semantic_evaluation_complete":False,"publication_authorized":False}

class Tests(unittest.TestCase):
    def setUp(self):
        self.source,self.ref=load()
        self.cases=prepare(self.source,self.ref)
    def test_deterministic(self):
        self.assertEqual(make_plan(self.cases),make_plan(prepare(*load())))
    def test_frozen_plan_exact(self):
        self.assertEqual(make_plan(self.cases),contract.strict_json((ROOT/"frozen-plan.json").read_text(encoding="utf-8")))
    def test_census(self):
        for e in EVENTS:
            v=self.cases[e]["view"]
            self.assertEqual(len(v["sources"]),2)
            self.assertEqual(len(v["evidence"]),14)
            self.assertEqual({u["source_id"] for u in v["evidence"]},{s["source_id"] for s in v["sources"]})
    def test_complete_original_text(self):
        for c in self.source["cases"]:
            expected=[p for a in c["articles"] for p in a["paragraphs"]]
            self.assertEqual(expected,[u["text"] for u in self.cases[c["event"]]["view"]["evidence"]])
    def test_existing_baseline(self):
        for e in EVENTS:
            c=self.cases[e]
            self.assertEqual(c["pair"][BASE],contract.build(e,BASE,c["view"]))
    def test_only_prompt_delta(self):
        for e in EVENTS:
            a,b=(json.loads(self.cases[e]["pair"][k].payload) for k in (BASE,NEW))
            original=a["contents"][0]["parts"][0]["text"]
            before,sep,after=original.partition(integrated.SEPARATOR)
            self.assertEqual(before,contract.prompt())
            self.assertEqual(b["contents"][0]["parts"][0]["text"],before+"\n"+integrated.SOURCE_CHECK+sep+after)
            b["contents"][0]["parts"][0]["text"]=original
            self.assertEqual(a,b)
    def test_reference_is_not_payload(self):
        for e in EVENTS:
            c=self.cases[e]
            for b in c["pair"].values():
                text=b.payload.decode()
                for word in ("reader_questions","positive_depth","reference_items","stratum",BASE,NEW):
                    self.assertNotIn(word,text)
                for q in c["reference"]["reader_questions"]:
                    self.assertNotIn(q,text)
                for r in c["reference"]["reference"]:
                    self.assertNotIn(r["expectation"],text)
    def test_reference_changed_does_not_change_payload(self):
        changed=copy.deepcopy(self.ref)
        changed["cases"][0]["reference"][0]["expectation"]="ANALYST ONLY MARKER"
        after=prepare(self.source,changed)
        self.assertEqual(after[EVENTS[0]]["pair"],self.cases[EVENTS[0]]["pair"])
    def test_no_cross_event(self):
        for e, other in (EVENTS,EVENTS[::-1]):
            for b in self.cases[e]["pair"].values():
                self.assertNotIn(other,b.payload.decode())
    def test_reference_outside_source_rejected(self):
        self.ref["cases"][0]["reference"][0]["refs"]=["F71-02-S1-P1"]
        with self.assertRaises(ValueError):prepare(self.source,self.ref)
    def test_real_url_rejected(self):
        self.source["cases"][0]["articles"][0]["url"]="https://example.com/news"
        with self.assertRaises(ValueError):prepare(self.source,self.ref)
    def test_changed_scope_rejected(self):
        self.source["model_requests_authorized"]=True
        with self.assertRaises(ValueError):prepare(self.source,self.ref)
    def test_truncation_rejected(self):
        self.source["cases"][0]["articles"][0]["paragraphs"].pop()
        with self.assertRaises(ValueError):prepare(self.source,self.ref)
    def test_balanced_order(self):
        self.assertEqual([a for _,a in ORDER],[BASE,NEW,NEW,BASE])
        self.assertEqual(len(set(ORDER)),4)
    def test_response_shape_not_semantics(self):
        for e,arm in ORDER:
            b=self.cases[e]["pair"][arm]
            r=contract.evaluate(b,contract.Tests().response(),b.binding_id)
            self.assertEqual(r["outcome"],"structurally_accepted")
            self.assertEqual(r["draft"]["id"],e)
            self.assertFalse(r["semantic_evaluation_complete"])
            self.assertFalse(r["publication_authorized"])
    def test_wrong_arm_rejected(self):
        for e in EVENTS:
            a,b=self.cases[e]["pair"].values()
            self.assertEqual(contract.evaluate(a,contract.Tests().response(),b.binding_id)["outcome"],"invalid_response")
    def test_no_live_authority(self):
        p=make_plan(self.cases)
        self.assertEqual(p["model_requests"],0); self.assertEqual(p["actual_drafts"],0)
        self.assertFalse(p["model_requests_authorized"]); self.assertFalse(p["semantic_evaluation_complete"])
    def test_pin_mutation_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in PINS:
                (root/name).write_bytes((ROOT/name).read_bytes())
            for name in PINS:
                orig=(root/name).read_bytes()
                (root/name).write_bytes(orig+b" ")
                with self.assertRaises(ValueError):load(root)
                (root/name).write_bytes(orig)
    def test_shared_configuration(self):
        p=make_plan(self.cases)
        for e,arm in ORDER:
            self.assertEqual(json.loads(self.cases[e]["pair"][arm].payload)["generationConfig"],p["configuration"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path);args=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful():raise SystemExit(1)
    plan=make_plan(prepare(*load()))
    plan["tests"]=result.testsRun
    if args.output:
        with args.output.open("x",encoding="utf-8") as f:json.dump(plan,f,ensure_ascii=False,indent=2);f.write("\n")

if __name__=="__main__":main()
