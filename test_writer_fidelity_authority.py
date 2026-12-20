"""V58.4.9 offline analyst-adjudicated repair authority. Not semantic automation."""
import argparse
import copy
import json
import unittest
from pathlib import Path
from collections import Counter

import test_writer_fidelity_live as live
import test_writer_fidelity_preparation as prep

VERSION = "58.4.9"
need, sha, digest = prep.need, prep.sha, prep.digest
LIVE_PIN = "864fc1a698c041de53e89c066aa28d05dea00d494f2704b4ca36b788b9c36abc"
REFERENCE_PIN = "16c9c93fd211d2bb76ab6a8da6f86b3b6aa0c5e71f920e01578ed0bc372c68f3"
ORIGIN = "retrospective_analyst_adjudication"
STATES = {"supported", "contradicted", "overstated", "insufficient", "ambiguous", "omitted", "conflicting"}

def packet(case, review):
    base = prep.apply(case, review, prep.binding(case))
    need(base["review_status"] in ("proposed_local_edits", "no_edits_proposed"), "Invalid structural review")
    evidence = copy.deepcopy(case["evidence"])
    units = {u["unit_id"]: u["text"] for u in evidence}
    proposals = []
    for edit in review["edits"]:
        contexts = []
        for ref in edit["references"]:
            text = units[ref["unit_id"]]
            contexts.append({"unit_id": ref["unit_id"], "quote": ref["quote"],
                             "paragraph": text, "quote_start": text.index(ref["quote"])})
        proposals.append({"id": digest(edit), "edit": copy.deepcopy(edit), "contexts": contexts})
    need(len({p["id"] for p in proposals}) == len(proposals), "Duplicate proposals")
    return {"version": VERSION, "binding": prep.binding(case), "event": case["event"],
            "original": copy.deepcopy(case["draft"]), "scope": evidence,
            "review": copy.deepcopy(review), "proposals": proposals}

def action(edit, d):
    # Labels are independently supplied by analyst, never inferred from quote match.
    if d["old"] == "supported" and (d["new"] != "supported" or not d["preserves_supported"]):
        return "reject"
    if d["new"] == "contradicted":
        return "reject"
    if not all((d["scope_reviewed"], d["rationale_supported"], d["material"],
                d["preserves_supported"], d["coherent"])) or d["new"] != "supported":
        return "hold"
    if edit["kind"] == "omission":
        return "permit_candidate" if d["old"] == "omitted" else "hold"
    return "permit_candidate" if d["old"] in ("contradicted", "overstated") else "hold"

def adjudicate(case, review, record):
    p = packet(case, review)
    original = copy.deepcopy(case["draft"])
    base = {"draft": original, "status": "held", "decisions": [], "applied": [],
            "semantic_evaluation_complete": False, "publication_authorized": False}
    try:
        need(set(record) == {"origin", "packet_sha256", "decisions"}, "Record schema")
        need(record["origin"] == ORIGIN and record["packet_sha256"] == digest(p), "Adjudication binding")
        decisions = record["decisions"]
        need(isinstance(decisions, list) and len(decisions) == len(p["proposals"]), "Incomplete adjudication")
        need([d["id"] for d in decisions] == [x["id"] for x in p["proposals"]], "Decision identity/order")
        ids = {u["unit_id"] for u in p["scope"]}
        selected = []
        outputs = []
        for proposal, d in zip(p["proposals"], decisions):
            need(set(d) == {"id", "old", "new", "scope_reviewed", "rationale_supported", "material",
                           "preserves_supported", "coherent", "evidence_ids", "explanation"}, "Decision fields")
            need(d["old"] in STATES and d["new"] in STATES, "Semantic label")
            need(all(type(d[k]) is bool for k in ("scope_reviewed","rationale_supported","material",
                                                   "preserves_supported","coherent")), "Decision flags")
            refs = d["evidence_ids"]
            need(isinstance(refs, list) and refs and len(set(refs)) == len(refs) and set(refs) <= ids,
                 "Decision evidence")
            need(isinstance(d["explanation"], str) and d["explanation"].strip(), "Reason missing")
            disposition = action(proposal["edit"], d)
            outputs.append({"id": proposal["id"], "disposition": disposition, "assessment": copy.deepcopy(d)})
            if disposition == "permit_candidate":
                selected.append(proposal["edit"])
        subset = {"event_identity": "aligned", "edits": selected, "notes": []}
        r = prep.apply(case, subset, prep.binding(case))
        need(r["review_status"] in ("proposed_local_edits", "no_edits_proposed"), "Subset structural guard")
        need(live.inspect_untouched(case, r), "Untouched spans")
        return {**base, "draft": r["draft"], "status": "candidate_only" if selected else "original_preserved",
                "decisions": outputs, "applied": r["applied"], "untouched_spans_verified": True}
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return {**base, "reason": "invalid_or_missing_adjudication"}

def load_live(acquisition, plan, results, actual):
    raw = Path(actual).read_bytes()
    need(sha(raw) == LIVE_PIN, "Pinned live result")
    data = json.loads(raw)
    cases, bindings = live.prepare(acquisition, plan, results)
    need(data["version"] == "58.4.8" and data["stop"] == "complete" and
         sum(data["attempts"].values()) == 2 and len(data["rows"]) == 2, "Live run")
    rows = []
    for case, row in zip(cases, data["rows"]):
        b = bindings[case["arm"]]
        need(row["arm"] == case["arm"] and row["binding_id"] == b.binding_id and
             row["payload_sha256"] == b.payload_sha256 and row["request_attempts"] == 1, "Live binding")
        result = live.evaluate(case, b, row["response"], row["binding_id"])
        need(all(row[k] == v for k, v in result.items()) and result["outcome"] == "proposed_local_edits",
             "Exact response replay")
        rows.append((case, result["review"]))
    return rows

def replay(rows, reference):
    need(reference["version"] == VERSION and reference["source_run"] == "50659041829" and
         reference["publication_authorized"] is False and len(reference["cases"]) == len(rows), "Reference identity")
    output = []
    for (case, review), ref in zip(rows, reference["cases"]):
        need(ref["arm"] == case["arm"], "Arm binding")
        result = adjudicate(case, review, ref["record"])
        need(result["status"] != "held" and result["untouched_spans_verified"], "Invalid record")
        need([d["disposition"] for d in result["decisions"]] == ref["expected"] and
             digest(result["draft"]) == ref["expected_draft_sha256"], "Frozen expectation")
        output.append({"arm": case["arm"], "packet": packet(case, review), "result": result})
    return output

class Tests(unittest.TestCase):
    def setup_case(self, edit=None, case=None):
        t = prep.Tests()
        c = case or t.fixture()
        e = edit or t.edit()
        r = {"event_identity": "aligned", "edits": [e], "notes": []}
        p = packet(c, r)
        d = {"id": p["proposals"][0]["id"], "old": "contradicted", "new": "supported",
             "scope_reviewed": True, "rationale_supported": True, "material": True,
             "preserves_supported": True, "coherent": True,
             "evidence_ids": ["X-S1-P1", "X-S2-P1"], "explanation": "Synthetic analyst assessment"}
        ref = {"origin": ORIGIN, "packet_sha256": digest(p), "decisions": [d]}
        return c, r, ref
    def check(self, expected, **changes):
        c,r,a = self.setup_case()
        a["decisions"][0].update(changes)
        x = adjudicate(c,r,a)
        self.assertEqual(x["decisions"][0]["disposition"], expected)
        self.assertFalse(x["publication_authorized"])
        if expected != "permit_candidate": self.assertEqual(x["draft"], c["draft"])
        return x
    def test_explicit_contradiction(self): self.check("permit_candidate")
    def test_overstated_stage(self): self.check("permit_candidate",old="overstated")
    def test_absence_not_contradiction(self): self.check("hold",old="insufficient")
    def test_ambiguous_role(self): self.check("hold",old="ambiguous")
    def test_conflicting_sources(self): self.check("hold",old="conflicting")
    def test_harmful_deletion(self): self.check("reject",old="supported",preserves_supported=False)
    def test_new_claim_contradicted(self): self.check("reject",new="contradicted")
    def test_new_claim_unknown(self): self.check("hold",new="insufficient")
    def test_wrong_reason(self): self.check("hold",rationale_supported=False)
    def test_context_review_incomplete(self): self.check("hold",scope_reviewed=False)
    def test_cosmetic(self): self.check("hold",material=False)
    def test_cross_field_conflict(self): self.check("hold",coherent=False)
    def test_no_self_authorization(self):
        c,r,a=self.setup_case();a["origin"]="model";self.assertEqual(adjudicate(c,r,a)["status"],"held")
    def test_missing_decision(self):
        c,r,a=self.setup_case();a["decisions"]=[];self.assertEqual(adjudicate(c,r,a)["status"],"held")
    def test_stale_packet(self):
        c,r,a=self.setup_case();c["draft"]["title"]="Different title";self.assertEqual(adjudicate(c,r,a)["status"],"held")
    def test_foreign_evidence(self):
        c,r,a=self.setup_case();a["decisions"][0]["evidence_ids"]=["foreign"];self.assertEqual(adjudicate(c,r,a)["status"],"held")
    def test_full_context(self):
        c,r,a=self.setup_case();p=packet(c,r);self.assertEqual(p["proposals"][0]["contexts"][0]["paragraph"],c["evidence"][0]["text"]);self.assertEqual(p["scope"],c["evidence"])
    def test_omission(self):
        e=prep.Tests().edit(kind="omission",field="full_story",old="The city expects more visitors.",new="The city expects more visitors. The city has not approved the harbor.",references=[{"unit_id":"X-S2-P1","quote":"The city has not approved the harbor."}])
        c=prep.Tests().fixture();c["draft"]["summary"]="The harbor proposal is under review."
        c["draft"]["full_story"]=c["draft"]["full_story"].replace("The harbor opens in June.","The harbor proposal is under review.")
        c,r,a=self.setup_case(e,c);a["decisions"][0]["old"]="omitted"
        self.assertEqual(adjudicate(c,r,a)["status"],"candidate_only")
    def test_omission_coherence(self):
        e=prep.Tests().edit(kind="omission",field="full_story",old="The harbor opens in June.",new="The harbor opens in June. The city has not approved the harbor.",references=[{"unit_id":"X-S2-P1","quote":"The city has not approved the harbor."}])
        c,r,a=self.setup_case(e);a["decisions"][0].update(old="omitted",coherent=False)
        self.assertEqual(adjudicate(c,r,a)["status"],"original_preserved")
    def test_no_edits_no_release(self):
        c,r,a=self.setup_case();r["edits"]=[];a["packet_sha256"]=digest(packet(c,r));a["decisions"]=[]
        x=adjudicate(c,r,a);self.assertEqual(x["status"],"original_preserved");self.assertFalse(x["publication_authorized"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    for k in ("acquisition","plan","results","actual","reference","output"):p.add_argument("--"+k)
    a=p.parse_args()
    if a.self_test: unittest.main(argv=[__file__]);return
    raw=Path(a.reference).read_bytes();need(sha(raw)==REFERENCE_PIN,"Reference pin")
    rows=replay(load_live(a.acquisition,a.plan,a.results,a.actual),json.loads(raw))
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    summary={"version":VERSION,"source_run":"50659041829","cases":len(rows),
             "decisions":dict(Counter(d["disposition"] for r in rows for d in r["result"]["decisions"])),
             "candidate_edits":{r["arm"]:len(r["result"]["applied"]) for r in rows},
             "untouched_spans_verified":True,"gemini_api_requests":0,"semantic_evaluation_complete":False,
             "publication_authorized":False,"adjudication_origin":ORIGIN}
    live.engine.atomic_json(out/"authority-review.json",{"version":VERSION,"rows":rows,"publication_authorized":False})
    live.engine.atomic_json(out/"authority-summary.json",summary)
    print(json.dumps(summary))

if __name__=="__main__":main()
