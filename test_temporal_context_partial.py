"""V59.7.7g: read-only per-declaration diagnostics for held Writer output.
Keeps original all-or-nothing verdict; does not repair quotes, change drafts,
authorize a reader surface, fetch sources, call models or alter production.
"""
import copy
import unittest
import test_temporal_context_writer as tw

VERSION="59.7.7g"
need,sha,canonical=tw.need,tw.sha,tw.canonical
FLAGS={"semantic_evaluation_complete":False,"publication_authorized":False,"rank_authorized":False,"reader_authorized":False}

def diagnose(view,items,draft,edition_day,view_pin):
    # Maintain envelope constraints; not a replacement response validator.
    need(sha(canonical(view))==view_pin,"Frozen view drift")
    tw.temporal.day(edition_day)
    need(isinstance(items,list) and len(items)<=5,"Declaration count")
    need(draft is not None or not items,"Declaration without core")
    rows=[];valid=[];indices=[];counts={};invalid_subjects=set()
    options={"core":2,**{"watch:"+str(i):1 for i in range(len(draft["watch"]) if draft is not None else 0)}}
    for i,item in enumerate(items):
        target=item.get("target") if isinstance(item,dict) else None
        if isinstance(target,str) and target in options:
            counts[target]=counts.get(target,0)+1
        row={"declaration_index":i,"target":target if isinstance(target,str) and target in options else None,
             "status":"held_invalid",**FLAGS}
        try:
            need(isinstance(item,dict) and set(item)==tw.OBS_FIELDS|{"target"},"Declaration schema")
            need(row["target"] is not None,"Declaration target")
            need(counts[target]<=options[target],"Target count")
            need(item not in valid,"Duplicate target declaration")
            tw.sidecar(view,[item],draft,edition_day,view_pin)
            valid.append(item);indices.append(i);row["status"]="anchor_bound_unreviewed"
        except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:
            row["error_type"]=type(e).__name__
            # Never use a failed declaration to infer event meaning; mark its
            # subject incomplete if it can be safely identified.
            subject=item.get("subject_id") if isinstance(item,dict) else None
            if isinstance(subject,str) and subject:invalid_subjects.add(subject)
        rows.append(row)
    # Re-run the existing group conflict logic over the valid subset.
    # Full original verdict remains independently preserved by the caller.
    group=tw.sidecar(view,valid,draft,edition_day,view_pin)
    links=group["target_links"];observations=group["projection"]["observations"]
    for i,link in zip(indices,links):
        obs=observations[link["observation_index"]]
        rows[i].update(candidate_status=obs["candidate_status"],date_resolution=obs["date_resolution"],
                       normalized_calendar_day=obs["normalized_calendar_day"],
                       subject_has_held_declaration=obs["subject_id"] in invalid_subjects)
    return {"version":VERSION,"event":view["id"],"view_sha256":view_pin,
            "edition_calendar_day":edition_day,"rows":rows,
            "all_declarations_bound":len(valid)==len(items),"bound_count":len(valid),
            "held_count":len(items)-len(valid),"diagnostic_only":True,
            "model_calls":0,"source_requests":0,**FLAGS}

class Tests(unittest.TestCase):
    def setUp(self):
        self.v=tw.temporal.fixture("The workshop is planned for 14 January 2027. Applications close on 15 January 2027.")
        self.pin=sha(canonical(self.v));self.d=tw.current.Tests().draft(watch=["Watch"])
        self.core={"target":"core",**tw.temporal.obs("The workshop is planned for 14 January 2027.","announced_plan","14 January 2027")}
        self.watch={"target":"watch:0",**tw.temporal.obs("Applications close on 15 January 2027.","deadline","15 January 2027",subject="application")}
    def run_diag(self,items):
        return diagnose(self.v,items,self.d,"2027-01-16",self.pin)
    def test_valid_survives_invalid(self):
        data=[{**self.core,"span":"fake"},self.watch]
        before=copy.deepcopy((data,self.v,self.d))
        x=self.run_diag(data)
        self.assertEqual(x["bound_count"],1);self.assertEqual(x["held_count"],1)
        self.assertEqual(x["rows"][1]["candidate_status"],"historical_stated_deadline")
        self.assertFalse(x["reader_authorized"]);self.assertEqual((data,self.v,self.d),before)
        with self.assertRaises(ValueError):tw.sidecar(self.v,data,self.d,"2027-01-16",self.pin)
    def test_exact_no_normalization(self):
        v=tw.temporal.fixture("The King’s workshop is planned for 14 January 2027.")
        item={**self.core,"span":"The King's workshop is planned for 14 January 2027."}
        r=diagnose(v,[item],self.d,"2027-01-16",sha(canonical(v)))
        self.assertEqual(r["bound_count"],0)
    def test_conflict_preserved(self):
        r=self.run_diag([self.core,{**self.core,"role":"reported_occurred"}])
        self.assertTrue(all(x["candidate_status"]=="conflicting_declarations_unresolved" for x in r["rows"]))
    def test_subject_incomplete(self):
        r=self.run_diag([self.core,{**self.core,"span":"fake"}])
        self.assertTrue(r["rows"][0]["subject_has_held_declaration"])
    def test_invalid_target_and_duplicate(self):
        r=self.run_diag([{**self.core,"target":"watch:9"},self.core,self.core])
        self.assertEqual(r["bound_count"],1);self.assertEqual(r["held_count"],2)
    def test_count_limit(self):
        with self.assertRaises(ValueError):self.run_diag([self.core]*6)
    def test_view_pin(self):
        with self.assertRaises(ValueError):diagnose(self.v,[self.core],self.d,"2027-01-16","bad")
    def test_no_draft(self):
        with self.assertRaises(ValueError):diagnose(self.v,[self.core],None,"2027-01-16",self.pin)
        self.assertEqual(diagnose(self.v,[],None,"2027-01-16",self.pin)["bound_count"],0)

if __name__=="__main__":unittest.main()
