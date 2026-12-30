"""V59.7.9h offline integration of checkpoint and reader-facing projection.
Actual blocked cohort and synthetic recovery fixtures never share content or authority.
"""
import argparse,copy,json,html,unittest
from pathlib import Path
from html.parser import HTMLParser
import test_recovery_continuity_shadow as recovery
import test_partial_edition_reader_shadow as partial

VERSION="59.7.9h"
need,sha,canonical=recovery.need,recovery.sha,recovery.canonical
blob=partial.BLOB
PINS={"recovery_code":"485734256707e9bd06cf1d9d98fb9d3ccd3ef78d",
      "partial_code":"51ed6ea9a54cc2776191bc2493256eca8aecbb0c",
      "checkpoint.json":"d26b51d8ac657b9dd24c87bb0b2a78114cf5cdcf",
      "interrupted-checkpoint.json":"22314a6c4a0fbfdfe9b3b1dca2298c332bfcf332",
      "summary.json":"239c14f46968686122e2a7e84f55f25bf4a2a5d9",
      "manifest.json":"cae8479c5c7e2f893d596c7803ca1a541dae94e7",
      "actual_partial_summary":"3f5c3764e3922b540f32f87685e13c989bab6aeb"}
FLAGS=dict(publication_authorized=False,rank_authorized=False,production_changed=False,
           source_requests=0,model_calls=0,actual_reader_eligible=0)
SCENARIOS=("actual_unavailable","synthetic_before","synthetic_resumed","synthetic_interrupted","synthetic_no_reviewed")
def inputs(root):
    code=Path(__file__).resolve().parent
    need(blob((code/"test_recovery_continuity_shadow.py").read_bytes())==PINS["recovery_code"] and blob((code/"test_partial_edition_reader_shadow.py").read_bytes())==PINS["partial_code"],"Code drift")
    folder=root/".v5979g-results-verified"
    for n in ("checkpoint.json","interrupted-checkpoint.json","summary.json","manifest.json"):
        need(blob((folder/n).read_bytes())==PINS[n],"Checkpoint evidence drift")
    m=json.loads((folder/"manifest.json").read_bytes())
    need(set(m["files"])=={"checkpoint.json","interrupted-checkpoint.json","summary.json"},"Manifest census")
    for n,v in m["files"].items():
        b=(folder/n).read_bytes();need(v==dict(bytes=len(b),sha256=sha(b)),"Manifest drift")
    f=recovery.fixture();before=recovery.initial(f);after=recovery.load(folder/"checkpoint.json",f);interrupted=recovery.load(folder/"interrupted-checkpoint.json",f)
    s=json.loads((folder/"summary.json").read_bytes())
    need(s["before"]==recovery.summary(f,before) and s["after"]==recovery.summary(f,after) and s["interrupted"]==recovery.summary(f,interrupted),"Summary replay")
    need(before["rows"][:2]==after["rows"][:2]==interrupted["rows"][:2],"Prior draft drift")
    # Explicit hypothetical no-reviewed scenario, not a changed actual checkpoint.
    zero=copy.deepcopy(before)
    zero["rows"][0].update(state="draft_pending_review",review=None)
    recovery.verify(f,zero)
    d=partial.load(root);p=partial.build(d,"actual_unavailable");a=partial.verify(p,partial.render(p,d),d)
    fs=(root/".v5979f-results"/"summary.json").read_bytes()
    need(blob(fs)==PINS["actual_partial_summary"] and json.loads(fs)["scenarios"][0]==a,"Actual shadow replay")
    return dict(actual=p,fixture=f,synthetic_before=before,synthetic_resumed=after,synthetic_interrupted=interrupted,synthetic_no_reviewed=zero)
def project(d,scenario):
    need(scenario in SCENARIOS,"Scenario")
    if scenario=="actual_unavailable":
        a=d["actual"]
        need(a["actual_observation"] is True and a["automatic_reader_eligible"]==a["model_drafts"]==0 and len(a["ledger"])==91 and not a["essential_ids"] and all(not x["reader_eligible"] for x in a["ledger"]),"Actual scope")
        return dict(version=VERSION,scenario=scenario,synthetic=False,current_edition=a["edition_day"],status="unavailable",
                    current_items=[],previous_edition=None,previous_verified=False,reader_view="unavailable_notice",previous_link_authorized=False,
                    awaiting_review_count=0,held_count=1,unreviewed_count=88,ledger_count=91,**FLAGS)
    f=d["fixture"];p=d[scenario];recovery.verify(f,p)
    s=recovery.summary(f,p);rows=p["rows"];reviewed=[x for x in rows if x["state"]=="reviewed"]
    need(s["reviewed"]==[x["id"] for x in reviewed] and all(x["review"]=="synthetic_approved" for x in reviewed),"Review gate")
    prev=copy.deepcopy(s["previous_edition"]);need(prev["synthetic"] and prev["complete"] and prev["edition"]!=p["edition"],"Previous fixture")
    return dict(version=VERSION,scenario=scenario,synthetic=True,current_edition=p["edition"],status="partial" if reviewed else "unavailable",
        current_items=[dict(id=x["id"],title=x["draft"]["title"],summary=x["draft"]["summary"],digest=x["draft_digest"]) for x in reviewed],
        previous_edition=prev,previous_verified=True,reader_view="current_partial" if reviewed else "previous_fixture_pointer",
        previous_link_authorized=False,awaiting_review_count=len(s["awaiting_review"]),held_count=len(s["held"]),
        pending_count=len(s["pending"]),ledger_count=len(rows),**FLAGS)
def render(p,d):
    need(p==project(d,p["scenario"]),"Projection drift")
    e=lambda s:html.escape(str(s),quote=True)
    out=['<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>Edition integration shadow</title><main><h1>The Daily Brief · 私人研究</h1>']
    if p["synthetic"]:out+=['<p>純虛構測試，不是真實新聞或正式版次。</p>']
    out+=['<p>本次研究版次：'+e(p["current_edition"])+'</p>']
    if p["status"]=="partial":out+=['<h2>部分完成｜僅呈現已驗收模擬項目</h2>']
    else:out+=['<h2>本次未能完成</h2><p>這不表示沒有新聞。</p>']
    for x in p["current_items"]:
        out+=['<article data-item="'+e(x["id"])+'"><h3>'+e(x["title"])+'</h3><p>'+e(x["summary"])+'</p></article>']
    if p["previous_verified"]:
        out+=['<aside><h2>上一個完整模擬版次</h2><p>'+e(p["previous_edition"]["edition"])+'（原始日期；測試指標，無正式連結或真實內容）</p></aside>']
    else:out+=['<p>如有已確認的上一個完整正式版次，應保留；本次未驗證。</p>']
    return "\n".join(out+['</main></html>',''])
class Surface(HTMLParser):
    def __init__(self):super().__init__();self.items=[];self.links=0
    def handle_starttag(self,t,attrs):
        if t=="article":self.items.append(dict(attrs)["data-item"])
        if t=="a":self.links+=1
def verify(p,page,d):
    need(page==render(p,d),"HTML drift")
    q=Surface();q.feed(page);q.close()
    need(q.items==[x["id"] for x in p["current_items"]] and q.links==0,"Surface drift")
    need(not p["previous_link_authorized"] and p["actual_reader_eligible"]==0 and p["status"]!="complete","Authority drift")
    if p["synthetic"]:need("純虛構" in page and p["previous_edition"]["edition"] in page,"Prior original date/label")
    else:need("SIM-" not in page and not q.items,"Actual/synthetic leak")
    return dict(scenario=p["scenario"],synthetic=p["synthetic"],status=p["status"],current_edition=p["current_edition"],
        visible_items=q.items,previous_edition=p["previous_edition"],reader_view=p["reader_view"],
        awaiting_review_count=p["awaiting_review_count"],held_count=p["held_count"],ledger_count=p["ledger_count"],
        html_sha256=sha(page.encode()),**FLAGS)
class Tests(unittest.TestCase):
    def fresh(self):return inputs(Path(__file__).resolve().parent)
    def test_all_scenarios(self):
        d=self.fresh()
        for k in SCENARIOS:
            p=project(d,k);verify(p,render(p,d),d)
    def test_reviewed_preserved(self):
        d=self.fresh();a=project(d,"synthetic_before")
        for k in ("synthetic_resumed","synthetic_interrupted"):
            p=project(d,k);self.assertEqual(a["current_items"],p["current_items"])
    def test_new_draft_not_promoted(self):
        d=self.fresh();p=project(d,"synthetic_resumed")
        self.assertEqual(p["awaiting_review_count"],2);self.assertEqual([x["id"] for x in p["current_items"]],["S1"])
    def test_zero_uses_prior_pointer(self):
        d=self.fresh();p=project(d,"synthetic_no_reviewed")
        self.assertEqual((p["status"],p["current_items"],p["reader_view"]),("unavailable",[],"previous_fixture_pointer"))
        self.assertEqual(p["previous_edition"]["edition"],"SIM-2026-12-29")
    def test_actual_no_prior_invention(self):
        d=self.fresh();p=project(d,"actual_unavailable")
        self.assertIsNone(p["previous_edition"]);self.assertNotIn("SIM-",render(p,d));self.assertEqual(p["ledger_count"],91)
    def test_no_prior_relabel(self):
        d=self.fresh();p=project(d,"synthetic_resumed");p["previous_edition"]["edition"]=p["current_edition"]
        with self.assertRaises(ValueError):render(p,d)
    def test_no_fake_link(self):
        d=self.fresh();p=project(d,"synthetic_no_reviewed");p["previous_link_authorized"]=True
        with self.assertRaises(ValueError):render(p,d)
    def test_no_false_completion(self):
        d=self.fresh();p=project(d,"synthetic_resumed");p["status"]="complete"
        with self.assertRaises(ValueError):render(p,d)
    def test_hold_no_content(self):
        d=self.fresh();p=project(d,"synthetic_interrupted");p["current_items"].append({"id":"S4","title":"held"})
        with self.assertRaises(ValueError):render(p,d)
    def test_no_actual_promotion(self):
        d=self.fresh();p=project(d,"actual_unavailable");p["current_items"]=project(d,"synthetic_resumed")["current_items"]
        with self.assertRaises(ValueError):render(p,d)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--output",type=Path,required=True);x=a.parse_args();d=inputs(Path(__file__).resolve().parent)
    x.output.mkdir(mode=0o700,exist_ok=False);summ=[]
    for k in SCENARIOS:
        p=project(d,k);page=render(p,d);summ.append(verify(p,page,d));(x.output/(k+".html")).write_text(page,encoding="utf-8")
    (x.output/"summary.json").write_text(json.dumps(dict(version=VERSION,pins=PINS,scenarios=summ,**FLAGS),ensure_ascii=False,indent=2)+"\n")
    files={p.name:dict(bytes=p.stat().st_size,sha256=sha(p.read_bytes())) for p in sorted(x.output.iterdir())}
    (x.output/"manifest.json").write_text(json.dumps(dict(version=VERSION,files=files,**FLAGS),indent=2)+"\n")
