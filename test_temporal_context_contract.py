"""V59.7.7c: isolated temporal-context contract candidate.
Uses existing original-reading source identity and explicitly declared spans.
No date discovery, semantic authority, request, Writer/production changes.
"""
import copy,re,unittest
from datetime import date,datetime
import test_writer_single_event_contract as existing

VERSION="59.7.7c"
ROLES={"reported_occurred","reported_ongoing","reported_cancelled","announced_plan","not_before","deadline","conditional","unknown"}
STATE_ROLES={"reported_occurred","reported_ongoing","reported_cancelled","announced_plan"}
MONTH_NAMES=("january","february","march","april","may","june","july","august","september","october","november","december")
MONTHS={name:i for i,name in enumerate(MONTH_NAMES,1)}
MONTHS.update({name[:3]:i for i,name in enumerate(MONTH_NAMES,1)})
MAX_OBSERVATIONS=32
need=existing.need
sha=existing.sha
canonical=existing.canonical
def day(value):
    need(isinstance(value,str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value),"Explicit calendar day required")
    return date.fromisoformat(value)
def literal_day(value):
    """Parse only an already-selected entire explicit date literal.
    No free prose scan, relative dates, year/month-only or ambiguous numerics."""
    if not isinstance(value,str):return None
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):return day(value).isoformat()
        m=re.fullmatch(r"([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日",value)
        if m:return date(*map(int,m.groups())).isoformat()
        m=re.fullmatch(r"([0-9]{1,2}) ([A-Za-z]+) ([0-9]{4})",value)
        if m and m[2].casefold() in MONTHS:return date(int(m[3]),MONTHS[m[2].casefold()],int(m[1])).isoformat()
        m=re.fullmatch(r"([A-Za-z]+) ([0-9]{1,2}), ([0-9]{4})",value)
        if m and m[1].casefold() in MONTHS:return date(int(m[3]),MONTHS[m[1].casefold()],int(m[2])).isoformat()
    except ValueError:return None
    return None
def source_time(value):
    """Source-declared date distinct from any reported event date.
    Preserve source-local date and original precision; never invent timezone."""
    if not isinstance(value,str):raise ValueError("Source date type")
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
            return {"raw":value,"precision":"calendar_day","source_local_day":day(value).isoformat(),"timezone_known":False}
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",value) and not value.endswith("-00:00"):
            x=datetime.fromisoformat(value.replace("Z","+00:00"))
            if x.utcoffset() is not None:
                return {"raw":value,"precision":"offset_timestamp","source_local_day":x.date().isoformat(),"timezone_known":True}
    except ValueError:pass
    return {"raw":value,"precision":"unknown","source_local_day":None,"timezone_known":False}
def relation(event_day,edition_day):
    if event_day is None:return "unknown"
    d,e=day(event_day),day(edition_day)
    return "before_edition_day" if d<e else "same_calendar_day" if d==e else "after_edition_day"
def status(role,rel):
    # These describe a declaration and calendar comparison only. Neither
    # past planned date nor deadline proves actual event state/eligibility.
    if role=="deadline":
        return {"before_edition_day":"historical_stated_deadline","same_calendar_day":"stated_deadline_same_day_time_unknown","after_edition_day":"stated_future_deadline_open_state_unknown","unknown":"deadline_date_unknown"}[rel]
    if role=="not_before":
        return {"before_edition_day":"past_stated_earliest_date_outcome_unknown","same_calendar_day":"earliest_date_reached_outcome_unknown","after_edition_day":"stated_earliest_date_future","unknown":"earliest_date_unknown"}[rel]
    if role=="announced_plan":
        return {"before_edition_day":"past_plan_date_outcome_unknown","same_calendar_day":"plan_date_same_day_outcome_unknown","after_edition_day":"source_declared_future_plan","unknown":"source_declared_undated_plan"}[rel]
    if role in ("reported_occurred","reported_cancelled","reported_ongoing") and rel=="after_edition_day":return "future_dated_reported_state_unresolved"
    if role=="conditional":return "source_declared_conditional_unconfirmed"
    return {"reported_occurred":"source_declared_occurred","reported_cancelled":"source_declared_cancelled","reported_ongoing":"source_declared_ongoing","unknown":"unknown"}[role]
def project(view,observations,edition_day,expected_view_sha):
    """Read-only sidecar; anchor integrity is not proof of declared meaning.
    All observations are unreviewed candidates, no automatic reader approval."""
    day(edition_day)
    need(sha(canonical(view))==expected_view_sha,"Frozen view drift")
    existing.build(view["id"],"D_star",view) # existing schema, offline only
    need(isinstance(observations,list) and len(observations)<=MAX_OBSERVATIONS,"Observation census")
    source_rows=[{"source_id":s["source_id"],**source_time(s["published_at"])} for s in view["sources"]]
    for s in source_rows:s["relative_to_edition_day"]=relation(s["source_local_day"],edition_day)
    sources={s["source_id"]:s for s in source_rows}
    units={u["unit_id"]:u for u in view["evidence"]}
    records=[];seen=set()
    for o in observations:
        need(isinstance(o,dict) and set(o)=={"subject_id","role","source_id","unit_id","span","date_literal"},"Observation schema")
        need(isinstance(o["subject_id"],str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",o["subject_id"]),"Subject identity")
        need(isinstance(o["role"],str) and o["role"] in ROLES,"Unrecognized role")
        need(isinstance(o["source_id"],str) and isinstance(o["unit_id"],str) and o["source_id"] in sources and o["unit_id"] in units,"Missing source/unit")
        unit=units[o["unit_id"]]
        need(unit["source_id"]==o["source_id"] and "source_candidate" in unit["candidate_roles"],"Not exact original source material")
        span=o["span"];need(isinstance(span,str) and 0<len(span)<=600 and bool(span.strip()) and unit["text"].count(span)==1,"Missing/ambiguous evidence span")
        lit=o["date_literal"]
        need(lit is None or (isinstance(lit,str) and 0<len(lit)<=80 and lit in span),"Date literal outside evidence")
        k=(o["subject_id"],o["source_id"],o["unit_id"],span,o["role"],lit);need(k not in seen,"Duplicate observation");seen.add(k)
        normalized=literal_day(lit);rel=relation(normalized,edition_day)
        key=status(o["role"],rel)
        if sources[o["source_id"]]["relative_to_edition_day"]=="after_edition_day":key="source_dated_after_edition_unresolved"
        records.append({**copy.deepcopy(o),"span_sha256":sha(span.encode()),"unit_sha256":sha(unit["text"].encode()),"normalized_calendar_day":normalized,
          "date_resolution":"explicit_literal" if normalized else "unresolved" if lit is not None else "not_supplied","calendar_relation":rel,"candidate_status":key,
          "evidence_bound":True,"semantic_verified":False,"current_state_verified":False,"outcome_inferred":False,"reader_authorized":False})
    # Do not silently prefer latest publication, majority or one source.
    conflicts=[]
    for subject in sorted({x["subject_id"] for x in records}):
        rows=[x for x in records if x["subject_id"]==subject]
        state_roles={x["role"] for x in rows if x["role"] in STATE_ROLES}
        conflict=len(state_roles)>1 or any(len({x["normalized_calendar_day"] for x in rows if x["role"]==role and x["normalized_calendar_day"] is not None})>1 for role in ROLES-{"unknown"})
        if conflict:
            conflicts.append(subject)
            for x in rows:x["candidate_status"]="conflicting_declarations_unresolved"
    return {"version":VERSION,"event":view["id"],"view_sha256":expected_view_sha,"edition_calendar_day":edition_day,
      "source_dates":source_rows,"observations":records,"conflicting_subjects":conflicts,"source_status_verified":False,
      "semantic_evaluation_complete":False,"writer_authorized":False,"publication_authorized":False,"rank_authorized":False,"model_calls":0,"source_requests":0}
# Artificial samples unrelated to prior H1/H2/H4/H9 events. Their declared
# observations are test inputs, not claims of automated identification.
def fixture(text="The community workshop is planned for 14 January 2027.",published="2026-12-29"):
    v={"id":"T01","original_event":"Fictional workshop update","sources":[{"source_id":"T01-S1","publisher":"Synthetic","title":"Fictional workshop","published_at":published,"url":"https://example.invalid/temporal"}],
       "evidence":[{"unit_id":"T01-S1-P1","source_id":"T01-S1","text":text,"candidate_roles":["source_candidate"],"qualifications":[]}],"editorial_cautions":[]}
    return v
def obs(span,role,literal=None,subject="workshop",sid="T01-S1",uid="T01-S1-P1"):
    return {"subject_id":subject,"role":role,"source_id":sid,"unit_id":uid,"span":span,"date_literal":literal}
def run(v,o,asof="2026-12-29"):
    return project(v,o,asof,sha(canonical(v)))
class Tests(unittest.TestCase):
    def test_source_metadata_only(self):
        p=run(fixture(),[]);self.assertEqual(p["source_dates"][0]["source_local_day"],"2026-12-29");self.assertEqual(p["observations"],[])
        self.assertFalse(p["publication_authorized"])
    def test_source_precision(self):
        for raw,precision,local in (("2026-12-28T23:30:00-05:00","offset_timestamp","2026-12-28"),("2026-12-29","calendar_day","2026-12-29"),("unknown","unknown",None),("2026-12-29T10:00:00","unknown",None),("2026-12-29T10:00:00-00:00","unknown",None),("2026-12-29T10:00:00+01:99","unknown",None),("2026-02-30","unknown",None)):
            p=run(fixture(published=raw),[]);s=p["source_dates"][0];self.assertEqual((s["precision"],s["source_local_day"]),(precision,local))
    def test_plan_not_completed_after_day(self):
        v=fixture();o=obs(v["evidence"][0]["text"],"announced_plan","14 January 2027")
        for d,expected in (("2026-12-29","source_declared_future_plan"),("2027-01-14","plan_date_same_day_outcome_unknown"),("2027-01-15","past_plan_date_outcome_unknown")):
            x=run(v,[o],d)["observations"][0];self.assertEqual(x["candidate_status"],expected);self.assertFalse(x["outcome_inferred"])
    def test_expired_deadline_not_closed(self):
        span="Applications close on 12 February 2027.";v=fixture(span);o=obs(span,"deadline","12 February 2027")
        for d,k in (("2027-02-11","stated_future_deadline_open_state_unknown"),("2027-02-12","stated_deadline_same_day_time_unknown"),("2027-02-13","historical_stated_deadline")):
            x=run(v,[o],d)["observations"][0];self.assertEqual(x["candidate_status"],k);self.assertFalse(x["current_state_verified"])
    def test_earliest_date(self):
        span="Repairs may start no earlier than 2027年1月5日.";v=fixture(span);o=obs(span,"not_before","2027年1月5日")
        self.assertEqual(run(v,[o],"2027-01-05")["observations"][0]["candidate_status"],"earliest_date_reached_outcome_unknown")
    def test_named_occurrence_is_not_verification(self):
        span="The hall reopened on December 27, 2026.";v=fixture(span);o=obs(span,"reported_occurred","December 27, 2026")
        x=run(v,[o])["observations"][0];self.assertEqual(x["candidate_status"],"source_declared_occurred");self.assertFalse(x["semantic_verified"]);self.assertFalse(x["reader_authorized"])
    def test_unknown_relative_and_incomplete_date(self):
        for literal in ("tomorrow","January 2027","01/02/27","31 February 2027"):
            span="The meeting is planned for "+literal+".";x=run(fixture(span),[obs(span,"announced_plan",literal)])["observations"][0]
            self.assertIsNone(x["normalized_calendar_day"]);self.assertEqual(x["date_resolution"],"unresolved")
    def test_undated_conditional(self):
        span="The extension requires approval.";p=run(fixture(span),[obs(span,"conditional")])
        self.assertEqual(p["observations"][0]["candidate_status"],"source_declared_conditional_unconfirmed")
    def test_forged_span_and_date(self):
        v=fixture();span=v["evidence"][0]["text"]
        for o in (obs("invented statement","reported_occurred"),obs(span,"deadline","15 January 2027"),obs(span,"deadline",sid="T01-S2")):
            with self.assertRaises(ValueError):run(v,[o])
    def test_non_original_evidence(self):
        v=fixture();v["evidence"][0]["candidate_roles"]=["context_candidate"]
        with self.assertRaises(ValueError):run(v,[obs(v["evidence"][0]["text"],"deadline","14 January 2027")])
    def test_conflicting_states_no_latest_wins(self):
        v=fixture("The workshop was scheduled. The workshop was cancelled.")
        p=run(v,[obs("The workshop was scheduled.","announced_plan"),obs("The workshop was cancelled.","reported_cancelled")])
        self.assertEqual(p["conflicting_subjects"],["workshop"]);self.assertTrue(all(x["candidate_status"]=="conflicting_declarations_unresolved" for x in p["observations"]))
    def test_conflicting_dates_same_role(self):
        v=fixture("The deadline is 10 January 2027. The deadline is 12 January 2027.")
        p=run(v,[obs("The deadline is 10 January 2027.","deadline","10 January 2027"),obs("The deadline is 12 January 2027.","deadline","12 January 2027")])
        self.assertEqual(p["conflicting_subjects"],["workshop"])
    def test_distinct_subjects_not_conflated(self):
        v=fixture("The old hall closed. The new hall reopened.")
        p=run(v,[obs("The old hall closed.","reported_cancelled",subject="old"),obs("The new hall reopened.","reported_occurred",subject="new")])
        self.assertEqual(p["conflicting_subjects"],[])
    def test_source_future_hold(self):
        v=fixture(published="2027-01-01");o=obs(v["evidence"][0]["text"],"announced_plan","14 January 2027")
        self.assertEqual(run(v,[o])["observations"][0]["candidate_status"],"source_dated_after_edition_unresolved")
    def test_reported_future_inconsistent(self):
        v=fixture("The workshop occurred on 14 January 2027.");o=obs(v["evidence"][0]["text"],"reported_occurred","14 January 2027")
        self.assertEqual(run(v,[o])["observations"][0]["candidate_status"],"future_dated_reported_state_unresolved")
    def test_originals_unchanged_and_bound(self):
        v=fixture();o=[obs(v["evidence"][0]["text"],"announced_plan","14 January 2027")];before=copy.deepcopy((v,o));p=run(v,o)
        self.assertEqual((v,o),before);self.assertEqual(p["view_sha256"],sha(canonical(v)))
        with self.assertRaises(ValueError):project(v,o,"2026-12-29","0"*64)
    def test_duplicate_and_ambiguous(self):
        v=fixture();o=obs(v["evidence"][0]["text"],"announced_plan")
        with self.assertRaises(ValueError):run(v,[o,o])
        v=fixture("Open. Open.")
        with self.assertRaises(ValueError):run(v,[obs("Open.","reported_occurred")])
    def test_unknown_role_and_invalid_edition(self):
        v=fixture()
        with self.assertRaises(ValueError):run(v,[obs(v["evidence"][0]["text"],"published")])
        with self.assertRaises(ValueError):run(v,[],"2026-12")
    def test_multisource_conflict_and_cross_source(self):
        v=fixture("The event was planned.")
        v["sources"].append({"source_id":"T01-S2","publisher":"Synthetic second","title":"Other update","published_at":"2026-12-29","url":"https://example.invalid/second"})
        v["evidence"].append({"unit_id":"T01-S2-P1","source_id":"T01-S2","text":"The event was cancelled.","candidate_roles":["source_candidate"],"qualifications":[]})
        a=obs("The event was planned.","announced_plan")
        z=obs("The event was cancelled.","reported_cancelled",sid="T01-S2",uid="T01-S2-P1")
        p=run(v,[a,z]);self.assertEqual(p["conflicting_subjects"],["workshop"])
        with self.assertRaises(ValueError):run(v,[{**z,"source_id":"T01-S1"}])
    def test_publication_date_not_event_date(self):
        v=fixture("The opening is planned.","2026-12-01")
        p=run(v,[obs("The opening is planned.","announced_plan")])
        self.assertEqual(p["source_dates"][0]["source_local_day"],"2026-12-01")
        self.assertIsNone(p["observations"][0]["normalized_calendar_day"])
    def test_only_declared_date_literal_not_any_date_in_text(self):
        span="The inspection was 2026-11-10. Applications close later."
        v=fixture(span)
        p=run(v,[obs(span,"deadline")])
        self.assertIsNone(p["observations"][0]["normalized_calendar_day"])
        self.assertEqual(p["observations"][0]["candidate_status"],"deadline_date_unknown")
    def test_binding_not_semantic(self):
        # Deliberately mislabeled declaration with valid span. Can't conclude
        # correctness purely from an exact substring; no authorization.
        v=fixture("The event is proposed.");x=run(v,[obs("The event is proposed.","reported_occurred")])["observations"][0]
        self.assertTrue(x["evidence_bound"]);self.assertFalse(x["semantic_verified"]);self.assertFalse(x["reader_authorized"])
if __name__=="__main__":unittest.main()
