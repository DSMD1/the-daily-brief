"""V59.7.3c private manually authored reader shadow. No provider or source call."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import unittest
from html.parser import HTMLParser
import test_source_editorial_writer as writer
import test_editorial_depth_shadow as shadow

VERSION="59.7.3c"
PINS={"writer/writer-summary.json":"41157f0a3c07e9ff635dcce6a24a4f0b819e3814",
      "writer/writer-private.json":"17948e9ddb0ac2214d54782bfff7b11cea5b253a",
      "writer/manifest.json":"1de1f240e20fc1006470b85d965dd2b05f7c4317",
      "editorial-assessment.json":"46850a8370cc79965afad9f0de083d0e97fa484d",
      "editorial-handoff.json":"9939f8be91e37352e363a84ec3fa4bae5e6f8cbb",
      "curated-preview.json":"53040666c6b60225c45538e8a2d58a52d2a426bc"}
RUN="52486507173"
need=writer.need
sha=writer.sha
blob=writer.bridge.base.blob
IDS=("E1","E2")
ROLES=("context_brief","limited_local_brief")

def load(folder):
    root=Path(__file__).resolve().parent
    writer.pin_code(root)
    for n,h in {"test_source_editorial_writer.py":"b4d06d4468221a5ebaae1a13c5f59432e3a63bf0",
                "test_editorial_depth_shadow.py":"2027d719d6bfbb8d8df68a58c122d38b1d37d75e"}.items():
        need(blob((root/n).read_bytes())==h,"Dependency drift")
    for n,h in PINS.items():
        need(blob((folder/n).read_bytes())==h,"Frozen input drift: "+n)
    cases,ref,prior=writer.freeze(folder)
    s,p=writer.verify_outputs(folder/"writer")
    return dict(cases=cases,ref=ref,prior=prior,summary=s,private=p,
                assessment=json.loads((folder/"editorial-assessment.json").read_bytes()),
                handoff=json.loads((folder/"editorial-handoff.json").read_bytes()),
                curated=json.loads((folder/"curated-preview.json").read_bytes()))

def surface(c):
    allowed={"case","candidate_id","lane","genre","presentation_role","date","source_url","source_scope","label","anchors","title","summary","support","optional_why_status"}
    need(set(c)==allowed|({"importance"} if "importance" in c else set()),"Unexpected manual field")
    need(c["case"] in IDS and c["presentation_role"]==ROLES[IDS.index(c["case"])],"Case/genre drift")
    anchors=c["anchors"];by={a["id"]:a for a in anchors}
    need(len(by)==len(anchors) and all(set(a)=={"id","type","locator","finding"} and a["type"] in ("publisher_claim","review_constraint","unknown_from_input") and a["id"].startswith(c["case"]+"-") and bool(a["locator"]) and bool(a["finding"]) for a in anchors),"Anchor schema")
    need(set(a["type"] for a in anchors)=={"publisher_claim","review_constraint","unknown_from_input"},"Provenance missing")
    fields={"title","summary"}|({"importance"} if "importance" in c else set())
    need(set(c["support"])==fields and all(isinstance(c[k],str) and c[k].strip() for k in fields),"Visible field contract")
    for ids in c["support"].values():
        need(isinstance(ids,list) and ids and len(ids)==len(set(ids)) and all(k in by and by[k]["type"]=="publisher_claim" for k in ids),"Visible text must cite source fact, not review constraint or unknown")
    need((c["optional_why_status"]=="grounded_service_access")==("importance" in c),"Optional Why status")
    kw={k:c[k] for k in fields|{"label","source_url","support"}}
    return shadow.row(c["case"],"held_original","brief_candidate",**kw)

def bind(d):
    s,p,a,h,m=(d[k] for k in ("summary","private","assessment","handoff","curated"))
    need(s["run_id"]==a["run_id"]==m["writer_run"]==RUN and s["head_sha"]==a["head_sha"]=="fa821a6c3e10e6027a53b59e12f7d3621d5b4677","Run identity")
    need(s["status"]=="both_held_for_semantic_review" and s["model_attempts_reserved"]==2 and s["semantic_evaluation_complete"] is False
         and a["semantic_review_complete"] and a["evidence"]["exact_replay"] and p["summary"]==s,"Review lineage")
    need(m["version"]==VERSION and m["assessment_blob"]==PINS["editorial-assessment.json"] and m["origin"]=="development_partner_independently_authored_manual_reference"
         and m["original_drafts_disposition"]=="held_original" and not any(x["publication_authorized"] or x["rank_authorized"] for x in (s,a,h,m)),"Authority drift")
    need(tuple(x["case"] for x in m["items"])==tuple(x["case"] for x in a["cases"])==tuple(x["case"] for x in p["rows"])==IDS,"Case census")
    rows=[];decisions=[];selected={}
    for c,rev,r,sel,prior in zip(m["items"],a["cases"],p["rows"],d["cases"],d["prior"]):
        need(rev["disposition"]=="held_original" and r["status"]=="held_for_semantic_review" and r["outcome"]=="structurally_accepted" and not r["publication_authorized"],"Original hold drift")
        need(rev["raw_response_sha256"]==r["raw_response_sha256"] and r["candidate_binding_id"]==prior["binding_id"] and r["candidate_payload_sha256"]==prior["payload_sha256"],"Evidence binding drift")
        need(c["case"]==sel["case"] and c["candidate_id"]==sel["candidate_id"] and c["lane"]==rev["lane"]==r["lane"]==sel["lane"] and c["source_url"]==sel["link"]==prior["target"] and c["date"]==d["ref"][c["case"]]["date"],"Source binding drift")
        need((c["source_scope"],c["genre"])==(("exact_reviewed_narrative","official_annual_retrospective") if c["case"]=="E1" else ("frozen_independently_authored_factual_notes","official_announcement")),"Scope/genre drift")
        if c["case"]=="E2":
            note_ids={x["id"] for x in d["ref"]["E2"]["notes"]}
            need(all(x["locator"].split()[0] in note_ids for x in c["anchors"] if x["type"]=="publisher_claim"),"Factual-note locator drift")
        row=surface(c)
        rows.append(row);selected[c["candidate_id"]]=c["case"]
        decisions.append(dict(case=c["case"],candidate_id=c["candidate_id"],presentation_role=c["presentation_role"],source_scope=c["source_scope"],
             original_disposition="held_original",original_draft_sha256=sha(writer.adapter.contract.canonical(r["draft"])),
             manual_brief_sha256=sha(writer.adapter.contract.canonical(row)),manual_origin=m["origin"],anchors=c["anchors"],
             optional_why_status=c["optional_why_status"],full_story_available=False,watch_available=False,writer_authorized=False,publication_authorized=False))
    ledger=[];seen=set()
    need(h["source_cohort_run"]=="52476573127" and h["retained"]==91 and h["reviewed_sources"]==6 and h["unreviewed"]==85,"Prior census")
    for old in h["ledger"]:
        k=old["candidate_id"];need(k not in seen,"Duplicate candidate");seen.add(k)
        if k in selected:
            need(old["disposition"]=="not_selected_not_reviewed","Prior candidate reuse")
            ledger.append(dict(candidate_id=k,case=selected[k],disposition="manual_private_preview_only"))
        else:
            ledger.append(dict(candidate_id=k,case=None,disposition="previously_reviewed_not_in_preview" if old["disposition"]=="manual_reference_reviewed" else "not_selected_not_reviewed"))
    need(set(selected)<=seen and len(ledger)==91 and sum(x["disposition"]=="previously_reviewed_not_in_preview" for x in ledger)==6 and sum(x["disposition"]=="not_selected_not_reviewed" for x in ledger)==83,"Updated census")
    return dict(version=VERSION,mode="private_manual_reader_shadow_only",writer_run=RUN,input_pins=PINS,
                cases=rows,decisions=decisions,ledger=ledger,original_drafts_unchanged=True,publication_authorized=False,
                rank_authorized=False,writer_authorized=False,essential_ids=[],model_calls=0,source_requests=0)

STYLE='<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><style>*{box-sizing:border-box}body{margin:0;background:#f4f1eb;color:#202423;font:16px/1.7 system-ui,sans-serif}main{max-width:760px;margin:auto;padding:36px 22px}h1{font:700 clamp(30px,6vw,46px)/1.2 Georgia,serif;border-bottom:2px solid #242c2b;padding-bottom:18px}article{background:#fffdf9;border-top:3px solid #315b55;padding:24px;margin-top:22px}article>p:first-child{font-size:13px;color:#56635f}h2{font-size:24px;line-height:1.4}h3{font-size:16px}a{color:#18574e;text-underline-offset:3px}@media(max-width:640px){main{padding:24px 16px}article{padding:18px}h2{font-size:21px}}</style>'
def render(p):
    need(p["version"]==VERSION and p["mode"]=="private_manual_reader_shadow_only" and not any(p[k] for k in ("publication_authorized","rank_authorized","writer_authorized")) and p["model_calls"]==p["source_requests"]==0,"Render authority drift")
    need(tuple(c["id"] for c in p["cases"])==IDS and all(c["original_disposition"]=="held_original" for c in p["cases"]),"Reader census")
    page=shadow.render(p)
    # Existing shadow's exact allowlist, omission and escaping; only private visual wrapper.
    page=page.replace("<title>Editorial depth shadow</title>","<title>The Daily Brief | 私人閱讀預覽</title>"+STYLE,1).replace("<h1>編輯深度測試｜非正式版次</h1><p>私人研究預覽，未授權刊登。</p>","<h1>The Daily Brief</h1><p>私人研究預覽 · 兩則人工整理樣本，非自動 Writer 產出、非正式版次；未經獨立多來源核實。</p>",1)
    return page+"\n"

class Surface(HTMLParser):
    def __init__(self):super().__init__();self.cases=[];self.links=[];self.why=0;self.scripts=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="article":self.cases.append(a.get("data-case"))
        if tag=="a":self.links.append(a.get("href"))
        if tag=="h3":self.why+=1
        if tag=="script":self.scripts+=1

def verify(p,page):
    q=Surface();q.feed(page);q.close()
    need(page==render(p) and q.cases==list(IDS) and q.links==[c["source_url"] for c in p["cases"]] and q.why==1 and q.scripts==0,"Rendered surface mismatch")
    need(all(x not in page for x in ("runner_digest","raw_response_base64","candidate_binding_id","unknown_from_input","review_constraint","original_draft_sha256","research/v59.","<script","暫無資料")),"Private or placeholder field leaked")
    need(not p["essential_ids"] and len(p["ledger"])==91 and all(x["original_disposition"]=="held_original" and not x["full_story_available"] and not x["watch_available"] for x in p["decisions"]),"Disposition drift")
    return dict(version=VERSION,writer_run=RUN,cohort=91,reviewed=8,unreviewed=83,previously_reviewed_not_in_preview=6,
        reader_items=2,context_briefs=1,limited_local_briefs=1,original_drafts_held=2,manual_only=True,automatic_writer_approved=0,
        why_rendered=1,why_omitted=1,full_stories=0,watch_items=0,source_families=2,newsroom_sources=0,model_calls=0,source_requests=0,
        publication_authorized=False,rank_authorized=False,preview_sha256=sha(page.encode()))

class Tests(unittest.TestCase):
    folder=None
    def fresh(self):return load(self.folder)
    def test_actual(self):
        p=bind(self.fresh());self.assertEqual(verify(p,render(p))["reader_items"],2)
        self.assertEqual(len(p["ledger"]),91)
    def test_unknown_cannot_support_field(self):
        d=self.fresh();d["curated"]["items"][1]["support"]["importance"]=["E2-U1"]
        with self.assertRaises(ValueError):bind(d)
    def test_qualification_cannot_support_field(self):
        d=self.fresh();d["curated"]["items"][1]["support"]["summary"]=["E2-Q1"]
        with self.assertRaises(ValueError):bind(d)
    def test_cross_case_support(self):
        d=self.fresh();d["curated"]["items"][1]["support"]["title"]=["E1-A1"]
        with self.assertRaises(ValueError):bind(d)
    def test_missing_why_no_placeholder(self):
        p=bind(self.fresh());page=render(p)
        self.assertNotIn("Why it matters",page.split('data-case="E2"')[0]);self.assertEqual(page.count("Why it matters"),1)
    def test_no_held_draft_promote(self):
        d=self.fresh();d["assessment"]["cases"][0]["disposition"]="approved"
        with self.assertRaises(ValueError):bind(d)
    def test_unapproved_full_story(self):
        d=self.fresh();d["curated"]["items"][0]["full_story"]="held text"
        with self.assertRaises(ValueError):bind(d)
    def test_source_drift(self):
        d=self.fresh();d["curated"]["items"][0]["source_url"]="https://example.org/news"
        with self.assertRaises(ValueError):bind(d)
    def test_note_locator(self):
        d=self.fresh();d["curated"]["items"][1]["anchors"][0]["locator"]="bogus"
        with self.assertRaises(ValueError):bind(d)
    def test_rank_blocked(self):
        p=bind(self.fresh());p["essential_ids"]=["E1"]
        with self.assertRaises(ValueError):render(p)
    def test_no_original_text(self):
        d=self.fresh();p=bind(d);page=render(p)
        for r in d["private"]["rows"]:
            self.assertNotIn(r["draft"]["full_story"],page)
            self.assertNotIn(r["draft"]["importance"],page)
    def test_escape(self):
        p=bind(self.fresh());p["cases"][1]["title"]="<script>bad</script>"
        self.assertIn("&lt;script&gt;",render(p))

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--input",required=True,type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--self-test",action="store_true");x=ap.parse_args()
    if x.self_test:Tests.folder=x.input;unittest.main(argv=[__file__]);return
    p=bind(load(x.input));page=render(p);s=verify(p,page)
    x.output.mkdir(mode=0o700,exist_ok=False)
    for name,obj in (("preview-private.json",p),("preview-summary.json",s)):
        (x.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
    (x.output/"reader-preview.html").write_text(page)
    files={n:dict(bytes=(x.output/n).stat().st_size,sha256=sha((x.output/n).read_bytes())) for n in ("preview-private.json","preview-summary.json","reader-preview.html")}
    (x.output/"manifest.json").write_text(json.dumps(dict(version=VERSION,writer_run=RUN,files=files,publication_authorized=False),indent=2)+"\n")
    print(json.dumps(s,ensure_ascii=False))
if __name__=="__main__":main()
