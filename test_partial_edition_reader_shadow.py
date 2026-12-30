"""V59.7.9f: offline partial-edition reader shadow; never a production renderer.
The actual cohort has zero eligible Writer output. Two counterfactual reference
views exercise presentation only. Prior-edition retention is a design fixture.
"""
import argparse,copy,html,json,tempfile,unittest
from pathlib import Path
from html.parser import HTMLParser
import test_integrated_fidelity_writer as writer
import test_integrated_fidelity_recovery as recovery
import test_provider_availability as availability
import test_editorial_depth_shadow as shadow

VERSION="59.7.9f"
BLOB=writer.cohort.base.blob
SHA=writer.sha
need=writer.need
PINS={
 "audit":"2a8792939d33eb74fabda1a0dc4043a58567ac37",
 "reference":"5bb499df645d932394f57b3bdd4dbb3a36083be4",
 "probe":"a34c930f32ce60835abba219290f1236e192d2a3",
 "recovery":"c40b72a206c39cedec11531564b5c76d32e769cd",
 "shadow":"2027d719d6bfbb8d8df68a58c122d38b1d37d75e",
}
SCENARIOS={"actual_unavailable":(), "counterfactual_one_reference":("M1",),
           "counterfactual_two_references":("M1","M2")}
IDS=("M1","M2","M3")
DISPOSITIONS=("provider_http429_twice","not_attempted_after_prior_error","source_held")
FLAGS=dict(publication_authorized=False,rank_authorized=False,writer_authorized=False,
           semantic_evaluation_complete=False,production_changed=False,
           source_requests=0,model_calls=0)
def read_pin(path,pin):
    raw=path.read_bytes();need(BLOB(raw)==pin,"Frozen input mismatch")
    return json.loads(raw)
def load(root):
    writer.verify_code(Path(__file__).resolve().parent)
    here=Path(__file__).resolve().parent
    need(BLOB((here/"test_editorial_depth_shadow.py").read_bytes())==PINS["shadow"],"Shadow drift")
    origin=root/".v5979a-results"; prior=root/".v5979b-results"; recover=root/".v5979c-results"; probe=root/".v5979d-results"
    notes=writer.read_notes(origin)
    bindings=recovery.preflight(origin,prior)
    _,actual=recovery.verify_outputs(recover)
    p=availability.verify(probe)
    need(BLOB((recover/"writer-private.json").read_bytes())==PINS["recovery"] and BLOB((probe/"probe-summary.json").read_bytes())==PINS["probe"],"Actual evidence drift")
    need(actual["run_id"]=="52669587284" and actual["attempts_reserved"]==1 and actual["rows"][0]["binding_id"]==bindings[0].binding_id and actual["rows"][0]["http_status"]==429 and p["run_id"]=="52670764645" and p["http_status"]==429,"Blocked run drift")
    a=read_pin(recover/"offline-disposition-audit.json",PINS["audit"])
    r=read_pin(probe/"offline-editorial-reference.json",PINS["reference"])
    selected=writer.cohort.freeze(root/".v5979a-input")
    need(a["recovery_blob"]==PINS["recovery"] and r["audit_blob"]==PINS["audit"] and r["availability_blob"]==PINS["probe"] and r["notes_blob"]==writer.NOTES_SHA,"Reference lineage drift")
    need(tuple(x["id"] for x in selected)==IDS,"Selection drift")
    need([x["candidate_id"] for x in a["ledger"][:3]]==[x["candidate_id"] for x in selected],"Candidate lineage drift")
    need([x["candidate_id"] for x in a["ledger"][3:]]==json.loads((root/".v5979a-input"/"prospective-selection.json").read_bytes())["other_candidate_ids"],"Unreviewed census drift")
    return dict(audit=a,reference=r,notes=notes)
def validate_inputs(d):
    a,r,n=d["audit"],d["reference"],d["notes"]
    need(a["reader_eligible"]==a["successful_drafts"]==r["autonomous_writer_drafts"]==0,"Automatic eligibility drift")
    need(all(not x[k] for x in (a,r) for k in ("publication_authorized","rank_authorized","semantic_evaluation_complete")) and not r["reader_eligible"],"Authority drift")
    need(r["mode"]=="development_partner_authored_reference_not_worker_output" and r["held"]==[{"event":"M3","reason":"headline_unconfirmed","draft":None}],"Reference role drift")
    ledger=a["ledger"]
    need(len(ledger)==len({x["candidate_id"] for x in ledger})==91 and all(x["reader_eligible"] is False for x in ledger),"Ledger identity/authority")
    need(tuple(x["case"] for x in ledger[:3])==IDS and tuple(x["disposition"] for x in ledger[:3])==DISPOSITIONS and all(x["disposition"]=="not_selected_not_reviewed" and "case" not in x for x in ledger[3:]),"Disposition drift")
    need(tuple(x["event"] for x in r["cases"])==tuple(x["event"] for x in n)==IDS[:2],"Reference case drift")
    for c,q,l in zip(r["cases"],n,ledger):
        need(c["original_disposition"]==l["disposition"] and q["lane"]=="factual_reference","Reference scope drift")
        draft,s=c["draft"],c["support"]
        need(writer.current.validate(draft,c["event"])["outcome"]=="structurally_accepted" and set(s)==set(draft),"Draft shape")
        valid=lambda v:isinstance(v,list) and bool(v) and len(v)==len(set(v)) and all(type(i) is int and 1<=i<=len(q["notes"]) for i in v)
        for k in ("title","summary","full_story","importance"):
            need(valid(s[k]) if draft[k] else s[k]==[],"Support index drift")
        need(len(s["watch"])==len(draft["watch"]) and all(valid(ids) for ids in s["watch"]),"Watch support drift")
    return ledger
def build(d,scenario):
    need(scenario in SCENARIOS,"Unknown scenario")
    ledger=validate_inputs(d); visible=SCENARIOS[scenario]
    refs={x["event"]:x for x in d["reference"]["cases"]}; notes={x["event"]:x for x in d["notes"]}
    rows=[]
    for item in ledger[:3]:
        i=item["case"]
        if i not in visible:
            rows.append(shadow.row(i,item["disposition"]));continue
        c=refs[i];n=notes[i];draft=c["draft"];keys={"title","summary"}|({"importance"} if draft["importance"] else set())
        rows.append(shadow.row(i,item["disposition"],"brief_candidate",label="開發夥伴整理・研究短訊（非 Writer 產出）",
            source_url=shadow.safe_link(n["url"]),support={k:c["support"][k] for k in sorted(keys)},**{k:draft[k] for k in sorted(keys)}))
    # Actual operational status does not change when a hypothetical reference is displayed.
    return dict(version=VERSION,scenario=scenario,actual_observation=scenario=="actual_unavailable",
        edition_day="2026-12-30",automatic_edition_status="unavailable_in_this_research_cohort",
        research_presentation_status="reference_preview_partial" if visible else "no_eligible_items",
        preceding_complete_edition_policy="retain_if_verified_available",prior_edition_verified=False,
        essential_ids=[],automatic_reader_eligible=0,model_drafts=0,reference_visible_count=len(visible),
        selected_count=3,unreviewed_count=88,source_held_count=1,
        rows=rows,ledger=copy.deepcopy(ledger),**FLAGS)
def render(p,d):
    # Compare full packet against canonical construction: no caller-injected text/status/ranking.
    need(p==build(d,p["scenario"]),"Shadow packet drift")
    e=lambda x:html.escape(str(x),quote=True)
    actual=p["actual_observation"]
    title="本次研究版未能完成" if actual else "研究短訊預覽"
    lead=("本輪自動寫作未完成，暫無可呈現的已驗收新聞。這不表示沒有新聞。"
          if actual else "以下為開發夥伴整理的假設性閱讀示例，不是自動 Writer 產出，也不是正式版次。自動版次仍未完成。")
    out=['<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>The Daily Brief | 研究預覽</title>',
         '<style>*{box-sizing:border-box}body{background:#f4f1eb;color:#202423;font:16px/1.65 system-ui,sans-serif;margin:0}main{max-width:760px;margin:auto;padding:32px 20px}header{border-bottom:2px solid #242c2b;padding-bottom:16px}h1{font:700 clamp(32px,6vw,46px)/1.15 Georgia,serif;margin:0}h2{font-size:22px;line-height:1.4}article{background:#fffdf9;border-top:3px solid #315b55;margin-top:20px;padding:20px}a{color:#18574e;overflow-wrap:anywhere}small,footer{color:#56635f}footer{margin-top:24px;border-top:1px solid #bbb7ae;padding-top:14px}</style></head><body><main>',
         '<header><h1>The Daily Brief</h1><p>2026-12-30 · 私人研究樣本</p></header>',
         '<section aria-label="版次狀態"><h2>'+e(title)+'</h2><p>'+e(lead)+'</p><p>如有已確認的上一個完整正式版次，應保留其原有日期與內容；本測試未驗證上一版，故不提供舊版連結。</p></section>']
    for c in p["rows"]:
        if c["presentation"]=="held":continue
        out+=['<article data-case="'+e(c["id"])+'"><small>'+e(c["label"])+'</small><h2>'+e(c["title"])+'</h2><p>'+e(c["summary"])+'</p>']
        if c.get("importance"):out+=['<h3>Why it matters</h3><p>'+e(c["importance"])+'</p>']
        out+=['<a href="'+e(c["source_url"])+'" rel="noreferrer">閱讀原文</a></article>']
    out+=['<footer>本研究抽取3個候選，其餘88個未在本輪審查。自動驗收完成：0。沒有正式排名或刊登。</footer></main></body></html>']
    return "\n".join(out)+"\n"

class Surface(HTMLParser):
    def __init__(self):super().__init__();self.cases=[];self.links=[];self.why=0;self.scripts=0
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=="article":self.cases.append(a.get("data-case"))
        if t=="a":self.links.append(a.get("href"))
        if t=="h3":self.why+=1
        if t=="script":self.scripts+=1
def verify(p,page,d):
    need(page==render(p,d),"HTML mismatch")
    q=Surface();q.feed(page);q.close()
    visible=SCENARIOS[p["scenario"]]
    need(tuple(q.cases)==visible and q.scripts==0 and q.links==[x["source_url"] for x in p["rows"] if x["presentation"]!="held"],"Projection drift")
    need(q.why==sum(bool(x.get("importance")) for x in p["rows"]) and p["automatic_reader_eligible"]==0 and not p["essential_ids"],"Eligibility drift")
    for c in d["reference"]["cases"]:
        need(c["draft"]["full_story"] not in page and all(x not in page for x in c["draft"]["watch"]),"Unapproved full-story/Watch leaked")
    need(all(x not in page for x in ("provider_http429_twice","raw_response_base64","candidate_id","data-case=\"M3\"")),"Internal ledger leaked")
    return dict(scenario=p["scenario"],actual_observation=p["actual_observation"],automatic_status=p["automatic_edition_status"],
                visible_reference_briefs=len(visible),why_rendered=q.why,full_stories=0,watch_items=0,
                automatic_reader_eligible=0,source_held=1,unreviewed=88,ledger_count=91,
                preceding_complete_edition_policy=p["preceding_complete_edition_policy"],
                prior_edition_verified=False,html_sha256=SHA(page.encode()),**FLAGS)

class Tests(unittest.TestCase):
    root=Path(__file__).resolve().parent
    def fresh(self):return load(self.root)
    def test_three_views(self):
        d=self.fresh()
        for scenario,ids in SCENARIOS.items():
            p=build(d,scenario);self.assertEqual(verify(p,render(p,d),d)["visible_reference_briefs"],len(ids))
    def test_actual_zero_not_no_news(self):
        d=self.fresh();p=build(d,"actual_unavailable");page=render(p,d)
        self.assertIn("這不表示沒有新聞",page);self.assertNotIn("<article",page)
    def test_reference_does_not_promote(self):
        d=self.fresh();p=build(d,"counterfactual_two_references")
        self.assertTrue(all(not x["reader_eligible"] for x in p["ledger"]));self.assertEqual(p["automatic_reader_eligible"],0)
    def test_one_why_only(self):
        d=self.fresh();p=build(d,"counterfactual_two_references")
        self.assertEqual(render(p,d).count("Why it matters"),1)
    def test_rank_drift(self):
        d=self.fresh();p=build(d,"actual_unavailable");p["essential_ids"]=["M1"]
        with self.assertRaises(ValueError):render(p,d)
    def test_no_false_complete(self):
        d=self.fresh();p=build(d,"counterfactual_two_references");p["automatic_edition_status"]="complete"
        with self.assertRaises(ValueError):render(p,d)
    def test_no_old_edition_invention(self):
        d=self.fresh();p=build(d,"actual_unavailable");p["prior_edition_verified"]=True
        with self.assertRaises(ValueError):render(p,d)
    def test_no_promote_held_case(self):
        d=self.fresh();p=build(d,"counterfactual_one_reference");p["rows"][2]["presentation"]="brief_candidate"
        with self.assertRaises(ValueError):render(p,d)
    def test_bad_support(self):
        d=self.fresh();d["reference"]["cases"][0]["support"]["title"]=[9]
        with self.assertRaises(ValueError):build(d,"actual_unavailable")
    def test_no_delete_unreviewed(self):
        d=self.fresh();d["audit"]["ledger"].pop()
        with self.assertRaises(ValueError):build(d,"actual_unavailable")
    def test_no_auto_eligible(self):
        d=self.fresh();d["audit"]["ledger"][0]["reader_eligible"]=True
        with self.assertRaises(ValueError):build(d,"actual_unavailable")
    def test_no_text_injection(self):
        d=self.fresh();p=build(d,"counterfactual_one_reference");p["rows"][0]["summary"]="<script>test</script>"
        with self.assertRaises(ValueError):render(p,d)

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--root",type=Path,default=Path(__file__).resolve().parent);ap.add_argument("--output",required=True,type=Path);x=ap.parse_args()
    d=load(x.root);x.output.mkdir(mode=0o700,exist_ok=False);summaries=[]
    for scenario in SCENARIOS:
        p=build(d,scenario);page=render(p,d);summaries.append(verify(p,page,d))
        (x.output/(scenario+".html")).write_text(page,encoding="utf-8")
    result=dict(version=VERSION,input_pins=PINS,scenarios=summaries,**FLAGS)
    (x.output/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    files={f.name:dict(bytes=f.stat().st_size,sha256=SHA(f.read_bytes())) for f in sorted(x.output.iterdir())}
    (x.output/"manifest.json").write_text(json.dumps(dict(version=VERSION,files=files,publication_authorized=False),indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":main()
