"""V59.7.9g. Local single-runner synthetic checkpoint experiment, not live recovery.
No credentials, network, publication, or production state. No automatic retry.
"""
import argparse, copy, json, os, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
import test_autonomous_editorial_contract as writer

VERSION="59.7.9g"
need,sha,canonical=writer.need,writer.sha,writer.canonical
FLAGS=dict(synthetic=True,publication_authorized=False,rank_authorized=False,
           production_changed=False,source_requests=0,model_calls=0)
LIMIT,RESERVE=1000,350  # invented planning units for simulation, not real quota/cost
def digest(x):return sha(canonical(x))
def draft(i):
    # All content is fictional and never rendered as real news.
    return dict(title="Synthetic "+i,summary="Fictional fixture only.",full_story="",importance="",watch=[])
def fixture():
    tasks=[dict(id=i,payload=digest({"fictional_input":i,"edition":"SIM-2026-12-30"}),
                source="held" if i=="S4" else "ready") for i in ("S1","S2","S3","S4")]
    return dict(version=VERSION,edition="SIM-2026-12-30",writer_contract=writer.VERSION,
                tasks=tasks,planning_limit=LIMIT,planning_reserve=RESERVE,
                previous_edition=dict(edition="SIM-2026-12-29",complete=True,synthetic=True,items=["OLD1"]))
def attempt(i,phase,units=None):
    return dict(id=i,phase=phase,planning_debit=units)
def initial(f):
    return dict(version=VERSION,fixture_digest=digest(f),edition=f["edition"],
                previous_digest=digest(f["previous_edition"]),rows=[
                    dict(id="S1",state="reviewed",draft=draft("S1"),draft_digest=digest(draft("S1")),review="synthetic_approved"),
                    dict(id="S2",state="draft_pending_review",draft=draft("S2"),draft_digest=digest(draft("S2")),review=None),
                    dict(id="S3",state="pending"),dict(id="S4",state="source_held")],
                attempts=[attempt("S1","completed",120),attempt("S2","completed",180)],**FLAGS)
def verify(f,p):
    need(p["version"]==f["version"]==VERSION and p["fixture_digest"]==digest(f) and p["edition"]==f["edition"] and
         p["previous_digest"]==digest(f["previous_edition"]),"Incompatible checkpoint")
    need(all(p[k]==v for k,v in FLAGS.items()),"Scope")
    tasks=f["tasks"];rows=p["rows"];ids=[x["id"] for x in tasks]
    need(ids==[r["id"] for r in rows] and len(ids)==len(set(ids)),"Task census")
    attempts=p["attempts"]
    need(len({a["id"] for a in attempts})==len(attempts) and all(a["id"] in ids for a in attempts),"Duplicate/foreign reservation")
    by={a["id"]:a for a in attempts};states={"reviewed","draft_pending_review","pending","source_held","reserved","failed"}
    for t,r in zip(tasks,rows):
        s=r["state"];a=by.get(r["id"])
        need(s in states and (t["source"]=="held")== (s=="source_held"),"Source eligibility")
        if s in ("reviewed","draft_pending_review"):
            need(set(r)=={"id","state","draft","draft_digest","review"} and r["draft_digest"]==digest(r["draft"]),"Draft integrity")
            need(writer.validate(r["draft"],r["id"])["outcome"]=="structurally_accepted","Draft shape")
            need(r["review"]==("synthetic_approved" if s=="reviewed" else None) and a is not None and a["phase"]=="completed","Review/attempt drift")
        else:
            need(set(r)=={"id","state"},"Unexpected held/pending content")
            if s in ("pending","source_held"):need(a is None,"Unexpected attempt")
            else:need(a is not None and a["phase"]==s,"Reservation drift")
    for a in attempts:
        need(set(a)=={"id","phase","planning_debit"} and a["phase"] in ("completed","reserved","failed"),"Attempt schema")
        v=a["planning_debit"]
        need(v is None or type(v) is int and v>=0,"Invalid planning debit")
        if a["phase"]=="reserved":need(v is None,"Unresolved reservation")
    return p
def remaining(f,p):
    if any(a["planning_debit"] is None for a in p["attempts"]):return None
    return max(0,f["planning_limit"]-sum(a["planning_debit"] for a in p["attempts"]))
def save(path,f,p):
    verify(f,p)
    envelope=dict(checkpoint=p,checksum=digest(p))
    fd,tmp=tempfile.mkstemp(prefix=".checkpoint-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as h:
            h.write(canonical(envelope));h.flush();os.fsync(h.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def load(path,f):
    obj=json.loads(path.read_bytes())
    need(set(obj)=={"checkpoint","checksum"} and obj["checksum"]==digest(obj["checkpoint"]),"Checkpoint checksum")
    return verify(f,obj["checkpoint"])
def plan(f,p,available):
    verify(f,p)
    left=remaining(f,p)
    if not available:return "provider_not_confirmed",[]
    if left is None:return "unresolved_attempt_or_usage",[]
    if any(a["planning_debit"]>f["planning_reserve"] for a in p["attempts"]):return "usage_above_reserve",[]
    if left<f["planning_reserve"]:return "insufficient_budget",[]
    return "ready",[r["id"] for r in p["rows"] if r["state"]=="pending"]
def resume_one(path,f,available,request):
    p=load(path,f);reason,ids=plan(f,p,available)
    if not ids:return reason if reason!="ready" else "no_pending_writer"
    i=ids[0];r=next(r for r in p["rows"] if r["id"]==i)
    r["state"]="reserved";p["attempts"].append(attempt(i,"reserved"))
    save(path,f,p)  # Reserve durably before the simulated invocation.
    try:
        out,usage=request(i)
    except Exception:
        # Result/billing unknown: leave durable reservation. Never auto-replay it.
        return "unresolved_attempt_or_usage"
    a=p["attempts"][-1]
    if type(usage) is not int or usage<0:usage=None
    try:
        need(writer.validate(out,i)["outcome"]=="structurally_accepted","No usable draft")
    except (ValueError,TypeError,KeyError):
        r["state"]="failed";a.update(phase="failed",planning_debit=usage)
        save(path,f,p);return "invalid_response_held"
    r.update(state="draft_pending_review",draft=out,draft_digest=digest(out),review=None)
    a.update(phase="completed",planning_debit=usage)
    save(path,f,p)
    return "draft_saved_usage_unknown" if usage is None else "usage_above_reserve" if usage>f["planning_reserve"] else "draft_saved_pending_review"
def summary(f,p):
    verify(f,p)
    done=[r["id"] for r in p["rows"] if r["state"]=="reviewed"]
    review=[r["id"] for r in p["rows"] if r["state"]=="draft_pending_review"]
    # Never return complete just because every remaining item is blocked.
    return dict(edition=p["edition"],synthetic_status="partial" if done else "unavailable",
                reviewed=done,awaiting_review=review,pending=[r["id"] for r in p["rows"] if r["state"]=="pending"],
                held=[r["id"] for r in p["rows"] if r["state"] in ("source_held","reserved","failed")],
                attempts=len(p["attempts"]),remaining_planning_units=remaining(f,p),
                previous_edition=copy.deepcopy(f["previous_edition"]),**FLAGS)

def experiment(folder):
    folder.mkdir(mode=0o700,exist_ok=False);f=fixture();path=folder/"checkpoint.json";p=initial(f);save(path,f,p)
    before=summary(f,p);saved=[copy.deepcopy(x) for x in p["rows"][:2]]
    calls=[]
    def mock(i):
        calls.append(i);return draft(i),220
    p0=path.read_bytes()
    need(resume_one(path,f,False,mock)=="provider_not_confirmed" and path.read_bytes()==p0,"Blocked attempt drift")
    result=resume_one(path,f,True,mock);after_p=load(path,f)
    need(result=="draft_saved_pending_review" and calls==["S3"] and saved==after_p["rows"][:2],"Resume drift")
    after=summary(f,after_p);need(resume_one(path,f,True,mock)=="no_pending_writer" and calls==["S3"],"Duplicate request")
    crash=folder/"interrupted-checkpoint.json";save(crash,f,initial(f));crash_calls=[]
    def interruption(i):
        crash_calls.append(i);raise RuntimeError("synthetic interruption")
    need(resume_one(crash,f,True,interruption)=="unresolved_attempt_or_usage","Interrupted outcome")
    q=load(crash,f);need(resume_one(crash,f,True,mock)=="unresolved_attempt_or_usage" and calls==["S3"],"Interrupted duplicate")
    return dict(version=VERSION,mode="offline_synthetic_single_runner",before=before,after=after,
                normal_simulated_requests=calls,interrupted_simulated_requests=crash_calls,
                interrupted=summary(f,q),provider_blocked_attempts=0,repeat_resume_attempts=0,
                preserved_completed_draft_digests=[r["draft_digest"] for r in saved],**FLAGS)
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"checkpoint.json";self.f=fixture();self.p=initial(self.f);save(self.path,self.f,self.p);self.calls=[]
    def req(self,i):self.calls.append(i);return draft(i),220
    def test_resume_only_pending(self):
        self.assertEqual(resume_one(self.path,self.f,True,self.req),"draft_saved_pending_review")
        p=load(self.path,self.f);self.assertEqual(self.calls,["S3"]);self.assertEqual(p["rows"][:2],self.p["rows"][:2]);self.assertEqual(p["rows"][2]["state"],"draft_pending_review")
        self.assertEqual(p["rows"][3],self.p["rows"][3]);self.assertEqual(remaining(self.f,p),480)
    def test_no_provider(self):
        self.assertEqual(resume_one(self.path,self.f,False,self.req),"provider_not_confirmed");self.assertEqual(self.calls,[])
    def test_repeat_no_duplicate(self):
        resume_one(self.path,self.f,True,self.req);self.assertEqual(resume_one(self.path,self.f,True,self.req),"no_pending_writer");self.assertEqual(self.calls,["S3"])
    def test_interruption(self):
        def stop(i):self.calls.append(i);raise RuntimeError()
        self.assertEqual(resume_one(self.path,self.f,True,stop),"unresolved_attempt_or_usage")
        self.assertEqual(load(self.path,self.f)["rows"][2]["state"],"reserved")
        self.assertEqual(resume_one(self.path,self.f,True,self.req),"unresolved_attempt_or_usage");self.assertEqual(self.calls,["S3"])
    def test_unknown_usage_saves_draft(self):
        self.assertEqual(resume_one(self.path,self.f,True,lambda i:(draft(i),None)),"draft_saved_usage_unknown")
        self.assertIsNone(remaining(self.f,load(self.path,self.f)));self.assertEqual(resume_one(self.path,self.f,True,self.req),"unresolved_attempt_or_usage")
    def test_above_reserve(self):
        self.assertEqual(resume_one(self.path,self.f,True,lambda i:(draft(i),400)),"usage_above_reserve")
        self.assertEqual(resume_one(self.path,self.f,True,self.req),"usage_above_reserve")
    def test_invalid_response(self):
        self.assertEqual(resume_one(self.path,self.f,True,lambda i:({"title":"invalid"},220)),"invalid_response_held")
        self.assertEqual(resume_one(self.path,self.f,True,self.req),"no_pending_writer")
    def test_version_or_edition_drift(self):
        for k in ("version","edition","writer_contract"):
            f=copy.deepcopy(self.f);f[k]="changed"
            with self.assertRaises(ValueError):load(self.path,f)
    def test_source_payload_drift(self):
        f=copy.deepcopy(self.f);f["tasks"][0]["payload"]="changed"
        with self.assertRaises(ValueError):load(self.path,f)
    def test_checksum(self):
        p=json.loads(self.path.read_bytes());p["checkpoint"]["rows"][0]["draft"]["title"]="changed";self.path.write_bytes(canonical(p))
        with self.assertRaises(ValueError):load(self.path,self.f)
    def test_rehashed_draft_corruption(self):
        self.p["rows"][0]["draft"]["title"]="changed"
        with self.assertRaises(ValueError):save(self.path,self.f,self.p)
    def test_duplicate_attempt(self):
        self.p["attempts"].append(copy.deepcopy(self.p["attempts"][0]))
        with self.assertRaises(ValueError):save(self.path,self.f,self.p)
    def test_held_not_promoted(self):
        self.p["rows"][3]["state"]="pending"
        with self.assertRaises(ValueError):save(self.path,self.f,self.p)
    def test_prior_edition_drift(self):
        f=copy.deepcopy(self.f);f["previous_edition"]["edition"]="changed"
        with self.assertRaises(ValueError):load(self.path,f)
    def test_partial_remains_partial(self):
        resume_one(self.path,self.f,True,self.req);s=summary(self.f,load(self.path,self.f));self.assertEqual(s["synthetic_status"],"partial");self.assertEqual(s["reviewed"],["S1"]);self.assertEqual(s["awaiting_review"],["S2","S3"])
    def test_budget_not_reset(self):
        self.p["attempts"][0]["planning_debit"]=500;self.p["attempts"][1]["planning_debit"]=200
        save(self.path,self.f,self.p);self.assertEqual(resume_one(self.path,self.f,True,self.req),"usage_above_reserve");self.assertEqual(self.calls,[])
    def test_low_budget(self):
        for a in self.p["attempts"]:a["planning_debit"]=350
        save(self.path,self.f,self.p);self.assertEqual(resume_one(self.path,self.f,True,self.req),"insufficient_budget")
    def test_reservation_save_failure_no_request(self):
        with patch(__name__+".save",side_effect=OSError("fixture disk failure")):
            with self.assertRaises(OSError):resume_one(self.path,self.f,True,self.req)
        self.assertEqual(self.calls,[]);self.assertEqual(load(self.path,self.f),self.p)
    def test_result_save_failure_preserves_reservation(self):
        persist=save;count=[0]
        def fail_second(*args):
            count[0]+=1
            if count[0]==2:raise OSError("fixture disk failure")
            return persist(*args)
        with patch(__name__+".save",side_effect=fail_second):
            with self.assertRaises(OSError):resume_one(self.path,self.f,True,self.req)
        self.assertEqual(load(self.path,self.f)["rows"][2]["state"],"reserved")
        self.assertEqual(resume_one(self.path,self.f,True,self.req),"unresolved_attempt_or_usage")
        self.assertEqual(self.calls,["S3"])
    def test_reservation_before_call(self):
        def observe(i):
            self.assertEqual(load(self.path,self.f)["rows"][2]["state"],"reserved");return draft(i),220
        self.assertEqual(resume_one(self.path,self.f,True,observe),"draft_saved_pending_review")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--output",type=Path,required=True);x=a.parse_args()
    r=experiment(x.output);(x.output/"summary.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
    files={p.name:dict(bytes=p.stat().st_size,sha256=sha(p.read_bytes())) for p in sorted(x.output.iterdir())}
    (x.output/"manifest.json").write_text(json.dumps(dict(version=VERSION,files=files,**FLAGS),indent=2)+"\n")
    print(json.dumps(r,ensure_ascii=False))
