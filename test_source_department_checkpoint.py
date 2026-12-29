"""V59.7.2e offline Source -> Editorial checkpoint projection, not Writer input."""
import argparse,copy,json,unittest
from pathlib import Path
import test_source_department_cohort as cohort
import test_source_department_handoff as handoff
import test_source_scope_binding as binding
import test_source_scope_holdout as holdout

VERSION="59.7.2e"
PINS={"cohort":"02998180d947f266157522a2dddb16be97c59864",
      "handoff":"0ca40098707b74c1efdb6ca8ac500363e8dc4f76",
      "binding":"fe14947a9aab9a0e4621901c4555e578d3acdd85",
      "holdout":"0d62a1d31a240a753abbccc220ffb8cfcff7fc02"}
FILES={"selection-b.json":"019de5a32c84cdc8b1297b569e16ab1a56fe1795",
       "selection-d.json":"c631edff5618638a3e85f179921d940b49690862",
       "desk-review.json":"cbac7bac8ce9f428f895d1aae6a5a6ac8e6671cf"}
RUNS=("52476573127","52477922679","52480695374","52481713921")
require=handoff.require
# Human-reviewed groups based on KU159 and KU161, not automated event clustering.
GROUPS=(
 ("E1",("C1a","C1b"),"reported_meeting","limited_attributed_news",
  "Fico opposed EU Russian-energy restrictions at the Moscow meeting; report the stated position, not closed-door outcome or exact unresolved timetable.",
  "Overlapping AP/CREA attribution; independent corroboration not established."),
 ("E2",("C2",),"official_consultation","limited_attributed_news",
  "HK government announced a patent-agent regulatory consultation; describe proposed topics and consultation period as proposals, not enacted law.",
  "Official issuer statement only; market effects not independently evidenced."),
 ("E3",("C3",),"reported_trend","context_or_reported_feature_candidate",
  "Rest of World reports non-tech firms investing in AI data centres and related cancellations and debt concerns; distinguish examples and attributed interpretation from industry-wide outcomes.",
  "Linked disclosures not read; no single breaking event; exact scope not bound."),
 ("E4",("D1",),"reported_court_decision","limited_attributed_news",
  "Kyiv Independent reports a court sentence in a bribery case, denial and intended appeal; keep other allegations separate.",
  "Underlying judgment not independently inspected; no inference about unrelated cases or final appeal result."),
 ("E5",("D2",),"official_announcement","limited_attributed_news",
  "HK government announced a university-city development committee and expert group; distinguish governance arrangement and planned work from completed development.",
  "Official announcement; attachment not read; no claims about achieved impacts."),
)

def read_exact(p,pin):
    raw=p.read_bytes();require(handoff.blob(raw)==pin,"input blob drift "+p.name);return json.loads(raw)

def load(root):
    versions=("a","b","c","d")
    verifiers=(cohort.verify_outputs,handoff.verify_outputs,binding.verify_outputs,holdout.verify_outputs)
    data={}
    for (key,pin),v,verify in zip(PINS.items(),versions,verifiers):
        folder=root/f".v5972{v}-verified"
        data[key]=read_exact(folder/"discovery-private.json",pin)
        require(verify(folder)[0]==data[key],"manifest replay mismatch")
    for n,pin in FILES.items():data[n]=read_exact(root/".v5972e-input"/n,pin)
    return data

def project(d):
    a,b,c,h=[d[k] for k in PINS]
    require(tuple(x["run_id"] for x in (a,b,c,h))==RUNS,"run binding")
    require(b["parent_run"]==RUNS[0] and c["parent_run"]==RUNS[1] and h["parent_run"]==RUNS[2],"parent chain")
    require(all(x["model_calls"]==x["source_ready_packets"]==0 and not x["publication_authorized"] for x in (a,b,c,h)),"authority drift")
    sb,sd,review=[d[n] for n in FILES]
    require(sb["parent_run"]==RUNS[0] and sd["parent_cohort_run"]==RUNS[0] and sd["parent_scope_run"]==RUNS[2] and review["selection_blob"]==FILES["selection-b.json"],"selection binding")
    require(not sb["article_body_reviewed"] and not sd["article_body_reviewed"] and not review["writer_authorized"],"review scope")
    leads={r["candidate_id"]:r for r in a["leads"]}
    require(len(leads)==len(a["leads"])==91,"cohort census")
    selected={r["case"]:r for r in sb["selection"]+sd["selection"]}
    require(tuple(selected)==("C1a","C1b","C2","C3","D1","D2"),"sample drift")
    require(len({r["candidate_id"] for r in selected.values()})==6,"candidate duplicates")
    first={r["id"]:r for r in b["cases"]};exact={r["id"]:r for r in c["cases"]+h["cases"]}
    require(set(first)==set(("C1a","C1b","C2","C3")) and set(exact)==set(("C1b","C2","D1","D2")),"outcome drift")
    require(tuple((i["event"],tuple(i["links"])) for i in review["cases"])==tuple((f"C{j}",g[1]) for j,g in enumerate(GROUPS[:3],1)),"editorial grouping drift")
    source_rows=[]
    for key,s in selected.items():
        lead=leads[s["candidate_id"]];require(all(s[k]==lead[k] for k in ("link","channel","declared_date_utc")),"lead drift")
        row=exact[key] if key in exact else first[key]
        target=s["link"].split("?")[0] if s["channel"]=="row_latest" else s["link"]
        require(row["target"]==target and not row["writer_authorized"] and not row["original_source_ready"],"source scope")
        bound=key in exact and row["status"]=="exact_desk_scope_observed" and row["exact_match_count"]==1
        require(bound or (key in ("C1a","C3") and row["status"] in ("technical_candidate_pending_editorial_review","readable_identity_date_matched")),"scope status drift")
        if bound:
            q=row.get("selected_zone") or row.get("narrowed") or next(z for z in row["candidate_zones"] if z["exact_desk_match"])
            sha=q["sha256"]
        else:sha=row.get("body_sha256")
        source_rows.append(dict(case=key,candidate_id=s["candidate_id"],channel=s["channel"],source_url=target,
            scope_state="exact_desk_bound" if bound else "technical_only",body_digest=sha,source_evidence_reference_only=True,
            model_transfer_authorized=False,writer_authorized=False))
    by={r["case"]:r for r in source_rows}
    units=[]
    for id,caseids,kind,disposition,anchor,limitation in GROUPS:
        refs=[by[k] for k in caseids]
        units.append(dict(id=id,source_cases=list(caseids),kind=kind,desk_disposition=disposition,
            scoped_evidence_available=any(r["scope_state"]=="exact_desk_bound" for r in refs),
            manual_editorial_reference=anchor,limitation=limitation,independent_corroboration_verified=False,
            writer_authorized=False,publication_authorized=False))
    require(sorted(x for u in units for x in u["source_cases"])==sorted(selected),"unit census")
    mapped={r["candidate_id"]:r["case"] for r in source_rows}
    ledger=[dict(candidate_id=k,case=mapped.get(k),disposition="manual_reference_reviewed" if k in mapped else "not_selected_not_reviewed") for k in leads]
    return dict(version=VERSION,source_cohort_run=RUNS[0],evidence_runs=list(RUNS[1:]),retained=91,reviewed_sources=6,unreviewed=85,
        reviewed_editorial_units=5,exact_bound_sources=sum(r["scope_state"]=="exact_desk_bound" for r in source_rows),
        exact_bound_units=sum(u["scoped_evidence_available"] for u in units),source_ready_packets=0,model_calls=0,source_requests=0,
        writer_authorized=False,rank_authorized=False,publication_authorized=False,source_rows=source_rows,editorial_units=units,ledger=ledger)

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.d=load(Path("."))
    def test_actual_frozen_projection(self):
        p=project(self.d)
        self.assertEqual((p["reviewed_sources"],p["reviewed_editorial_units"],p["unreviewed"],p["exact_bound_sources"],p["exact_bound_units"]),(6,5,85,4,4))
        self.assertEqual(len(p["ledger"]),91)
        self.assertEqual(p["source_ready_packets"],0)
    def test_wrong_event_group_rejected(self):
        d=copy.deepcopy(self.d);d["desk-review.json"]["cases"][0]["links"]=["C1a","C2"]
        with self.assertRaises(ValueError):project(d)
    def test_writer_authority_not_inferred(self):
        d=copy.deepcopy(self.d);d["holdout"]["cases"][0]["writer_authorized"]=True
        with self.assertRaises(ValueError):project(d)
    def test_holdout_target_drift(self):
        d=copy.deepcopy(self.d);d["holdout"]["cases"][0]["target"]="https://example.test/other"
        with self.assertRaises(ValueError):project(d)
    def test_context_not_event(self):
        p=project(self.d)
        self.assertEqual(p["editorial_units"][2]["kind"],"reported_trend")
        self.assertFalse(p["editorial_units"][2]["scoped_evidence_available"])
    def test_missing_candidate(self):
        d=copy.deepcopy(self.d);d["cohort"]["leads"].pop()
        with self.assertRaises(ValueError):project(d)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--root",type=Path,default=Path("."));ap.add_argument("--output",type=Path);ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    p=project(load(a.root))
    if a.output:a.output.write_text(json.dumps(p,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in p.items() if k not in ("ledger","editorial_units","source_rows")},ensure_ascii=False))
if __name__=="__main__":main()
