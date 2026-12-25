"""V58.13.5: explicit single-case limited reader preview from actual Writer output.
Separate from production schema / ranks / catch-up and original immutable draft.
"""
import argparse
import base64
import copy
import html
import json
import os
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from html.parser import HTMLParser

import test_integrated_preview_live_writer as live
import test_writer_edition_catchup as legacy

VERSION="58.13.5"
RUN="51747396132"
HEAD="83f3775bf7570d64930722e180ea739ed105ee41"
DATE="2026-12-25"  # historical experimental edition date, not source/event date
DRAFT_SHA="6e52f25d6f1d69d5c500bb9acd59f61d6bf883dffa7de2562198145268dcf629"
RAW_SHA="183006f64c8c9858517b26dc4f57ef48af6c732c167984e5b50857ec4107c3ce"
FILES={"reader-drafts.json":("90d40291441488302f20a8721cdcea8d99690f775b6bea6fa56a6a29d55ed9a9",4457),
       "writer-review-private.json":("e0abd5f350b304eec342d7da9a2dfe002f81874ba9f61a1da3e69e99956ded66",38687),
       "writer-summary.json":("53fccb9c4087e484c35a8ed561260dd6b7d5ce92dc16e228f9c018467f0b0efc",4364)}
PINS={**live.CODE_PINS,"test_integrated_preview_live_writer.py":"ce04dec0aea2ded382e9320420a1533a1ee7d069",
      "test_writer_edition_catchup.py":"7ed301bb49aaa7b47b163b5eda0589c13a2073e3",
      "test_writer_editorial_boundary.py":"af7f0b73337f42cbc7d1ca9d0be12e5e724549cd",
      "index.html":"13b6fb4b426b1ba392e382f50ba33495668912cf"}
NEED,SHA,CANON,strict_json=live.NEED,live.SHA,live.CANON,live.strict_json
# Owner accepted KU91 experimental direction. Human review scoped only to this
# exact title/summary/source, not final publication, rank or catch-up authority.
REVIEW_ORIGIN="KU91_development_partner_manual_review_owner_approved_shadow_experiment"

def load_actual(folder):
    NEED((folder/"run-id.txt").read_text()==RUN+"\n","Writer reservation")
    m=strict_json((folder/"manifest.json").read_text())
    NEED(m.get("version")=="58.13.4" and m.get("run_id")==RUN and m.get("head_sha")==HEAD and m.get("source_run")==live.anchors.RUN and
         m.get("preparation_run")==live.PREP_RUN and m.get("publication_authorized") is False,"Writer manifest")
    NEED(m.get("files")=={k:{"sha256":v[0],"bytes":v[1]} for k,v in FILES.items()},"Manifest census")
    docs={}
    for f,(digest,size) in FILES.items():
        raw=(folder/f).read_bytes();NEED(len(raw)==size and SHA(raw)==digest,"Frozen Writer evidence mismatch")
        docs[f]=strict_json(raw.decode("utf-8"))
    return docs["writer-summary.json"],docs["writer-review-private.json"],docs["reader-drafts.json"]

def replay(root,source,prepared,actual):
    NEED(all(live.anchors.capture.discovery.git_blob(root/p)==v for p,v in PINS.items()),"Reviewed code or frontend drift")
    b,held=live.preflight(root,source,prepared);s,p,d=load_actual(actual)
    NEED(s["run_id"]==RUN and s["head_sha"]==HEAD and s["attempts_reserved"]==s["structurally_accepted"]==1 and s["stop"]=="complete" and
         s["publication_authorized"] is False and s["semantic_evaluation_complete"] is False and len(p["rows"])==1,"Writer outcome")
    row=p["rows"][0];raw=base64.b64decode(row["raw_response_base64"],validate=True)
    NEED(SHA(raw)==row["raw_response_sha256"]==RAW_SHA,"Raw response identity")
    response=strict_json(raw.decode("utf-8"))
    NEED(live.compat.response_usage(response)==row["usage"] and live.budget_model.debit_for(row["usage"])==row["planning_debit"],"Usage replay")
    result=live.compat.assess(b,response,b.binding_id)
    NEED(all(row[k]==v for k,v in result.items()),"Native/compat response replay")
    s2,p2,d2=live.assemble(b,held,RUN,HEAD,s["initial_confirmed_planning_budget"],p["rows"],s["remaining_planning_estimate"],s["stop"])
    NEED((s,p,d)==(s2,p2,d2),"Evidence reconstruction mismatch")
    draft=d["drafts"][0]["draft"]
    NEED(SHA(CANON(draft))==d["drafts"][0]["draft_sha256"]==DRAFT_SHA,"Original draft changed")
    _,writer,reference=live.load_prepared(prepared)
    return draft,writer,reference,held

def brief_content(draft,writer):
    NEED(SHA(CANON(draft))==DRAFT_SHA and SHA(CANON(writer))==live.PACKET_SHA and draft["id"]==live.anchors.EVENT,"Reviewed draft/source scope")
    source=writer["view"]["sources"][0]
    NEED(len(writer["view"]["sources"])==1 and source["source_id"]==live.anchors.SID,"One official source")
    return {"event":draft["id"],"title":draft["title"],"summary":draft["summary"],
            "source":{"name":source["publisher"],"url":source["url"],"first_published_at":source["published_at"]},
            "coverage":"single_official_source_summary_only","content_type":"limited_brief","full_story_available":False}

def decision(content,draft,writer,reference):
    NEED(SHA(CANON(reference))==live.REFERENCE_SHA,"Reference mismatch")
    NEED(content==brief_content(draft,writer),"Exact title/summary/source review")
    return {"origin":REVIEW_ORIGIN,"edition_date":DATE,"scope":"private_shadow_reader_preview_only",
            "draft_sha256":DRAFT_SHA,"writer_packet_sha256":live.PACKET_SHA,"reference_sha256":live.REFERENCE_SHA,
            "brief_sha256":SHA(CANON(content)),"approved_fields":["title","summary","source"],
            "support_unit_ids":[live.anchors.SID+"-P"+str(i) for i in (1,2,33,34)],
            "review_note":"Core parties, year, bound and estimated value supported; first publication is source metadata. No independent corroboration.",
            "withheld_fields":["full_story","importance","watch"],"withheld_reasons":["specialised_translation_review","unsupported_interpretation_review","reader_scanability_review"],
            "edition_placement_authorized":False,"catchup_authorized":False,"publication_authorized":False}

def assemble(draft,writer,reference,held,approval):
    content=brief_content(draft,writer)
    NEED(approval==decision(content,draft,writer,reference),"Exact explicit scoped shadow decision required")
    NEED(held=={"candidate_id":live.anchors.capture.PLAN[1]["candidate_id"],"registry_id":47,"status":"held_source_unavailable_or_invalid",
                "exact_cause_known":False,"writer_authorized":False,"draft_created":False,"publication_authorized":False},"Source hold changed")
    article={"event":draft["id"],"edition_date":DATE,"content_sha256":DRAFT_SHA,"content_status":"held_invalid_content",
             "original_outcome":"structurally_accepted","writer_relevance_present":True,"writer_relevance_raw":draft["relevance_days"],"metadata_origin":"writer"}
    old=legacy.shadow(article)
    NEED(old["edition_status"]=="held_content" and old["effective_relevance_days"] is None and old["placement"] is None,"Legacy authority not held")
    old_edition=legacy.shadow_edition([old]);NEED(old_edition["dated_edition_ids"]==old_edition["essential_ids"]==[],"Legacy promotion")
    preview={"schema":"v58.13.5_limited_shadow_not_production_v2","edition_date":DATE,"edition_date_basis":"historical_experiment_not_news_event_date",
             "shadow_only":True,"publication_authorized":False,"briefs":[{**content,"brief_sha256":approval["brief_sha256"],"status":"reviewed_limited_shadow_only"}],
             "essential_ids":[],"ranked_edition_ids":[],"catchup_candidate_ids":[]}
    disposition={"version":VERSION,"writer_run":RUN,"original_draft":copy.deepcopy(draft),"original_draft_sha256":DRAFT_SHA,
                 "manual_decision":approval,"full_draft_status":"held_editorial_review","legacy_full_draft_shadow":old,"legacy_edition":old_edition,
                 "source_hold":held,"other_candidates_unselected":45,"placement":None,"editorial_rank":None,
                 "writer_relevance_raw":draft["relevance_days"],"effective_relevance_days":None,"catchup_status":"held_metadata_authority",
                 "publication_authorized":False}
    return preview,disposition

def render(preview):
    NEED(preview["schema"]=="v58.13.5_limited_shadow_not_production_v2" and preview["publication_authorized"] is False and
         preview["essential_ids"]==preview["ranked_edition_ids"]==preview["catchup_candidate_ids"]==[] and len(preview["briefs"])==1,"Shadow-only reader contract")
    b=preview["briefs"][0]
    NEED(set(b)=={"event","title","summary","source","coverage","content_type","full_story_available","brief_sha256","status"} and
         b["content_type"]=="limited_brief" and b["full_story_available"] is False and b["status"]=="reviewed_limited_shadow_only","Brief shape")
    src=b["source"];NEED(src["url"]=="https://www.gov.uk"+live.anchors.capture.PLAN[0]["path"],"Exact source link")
    esc=html.escape
    return ('<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>The Daily Brief — 私人研究預覽</title><style>body{margin:0;background:#f7f6f2;color:#18231f;font:17px/1.75 system-ui,sans-serif}'
            'main{max-width:760px;margin:auto;padding:32px 22px}header{border-bottom:1px solid #d8dcd5;padding-bottom:16px}'
            'h1{font:clamp(34px,7vw,56px)/1.1 Georgia,serif;margin:8px 0}article{background:white;border:1px solid #d8dcd5;'
            'border-radius:8px;padding:24px;margin-top:24px}h2{font-size:26px;line-height:1.45;margin:10px 0}'
            'small,.muted{color:#59665e}a{color:#285b49}footer{border-top:1px solid #d8dcd5;margin-top:24px;padding-top:12px}'
            '</style></head><body><main><header><small>私人研究預覽 · 非正式刊登</small><h1>The Daily Brief.</h1>'
            '<p class="muted">實驗版日期：'+esc(preview["edition_date"])+' · 未設定重要性排名</p></header>'
            '<article><small>新聞簡報 · 單一官方來源</small><h2>'+esc(b["title"])+'</h2><p>'+esc(b["summary"])+'</p>'
            '<p class="muted">完整文章及分析仍待審查。</p><p><a href="'+esc(src["url"],quote=True)+'" rel="noopener noreferrer">'
            '閱讀原始來源</a> · '+esc(src["name"])+'<br>首次發布：'+esc(src["first_published_at"][:10])+'</p>'
            '</article><footer><small>此預覽僅呈現已審查的摘要，非正式 Edition。</small></footer></main></body></html>')

NODE_PROBE=r"""
const fs=require('fs'),vm=require('vm');
const doc=fs.readFileSync(process.argv[1],'utf8');
const script=doc.match(/<script>([\s\S]*?)<\/script>/)[1];
if(!/init\(\);\s*$/.test(script))throw Error('Unexpected frontend script');
class N {constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.dataset={};}append(...x){this.children.push(...x)}replaceChildren(...x){this.children=x}setAttribute(){}}
const nodes={};const document={documentElement:new N('html'),getElementById:id=>nodes[id]??=(new N('div')),createElement:t=>new N(t)};
const ctx=vm.createContext({document,localStorage:{setItem(){},getItem(){return 'light'}},URL});
vm.runInContext(script.replace(/init\(\);\s*$/,''),ctx);
const data=JSON.parse(fs.readFileSync(0,'utf8'));
vm.runInContext('data='+JSON.stringify(data)+';active="全部";render()',ctx);
const walk=n=>[n.textContent,...n.children.flatMap(walk)];
const text=walk(nodes.stories);
process.stdout.write(JSON.stringify({top_count:nodes.top.children.length,context_label:text.includes('Context / 背景'),
 importance_label:text.includes('Why it matters / 重要性'),empty_placeholders:text.filter(x=>x==='暫無資料').length}));
"""
def legacy_probe(root,preview):
    # Run real existing index.html render() against isolated DOM stubs with
    # no init/fetch/network. This is a compatibility probe, not browser E2E.
    b=preview["briefs"][0]
    fixture={"date":DATE,"essential_ids":[],"stories":[{"category":"國際","title":b["title"],"summary":b["summary"],"context":"","importance":"","sources":[b["source"]]}]}
    p=subprocess.run(["node","-e",NODE_PROBE,str(root/"index.html")],input=json.dumps(fixture),text=True,capture_output=True,check=True)
    r=strict_json(p.stdout)
    NEED(r=={"top_count":1,"context_label":True,"importance_label":True,"empty_placeholders":2},"Legacy render behavior drift")
    return {**r,"legacy_consumer_compatible":False,"scope":"actual_index_render_in_isolated_dom_stub_not_browser","production_index_modified":False}

def build(root,source,prepared,actual):
    draft,w,r,held=replay(root,source,prepared,actual)
    content=brief_content(draft,w);approval=decision(content,draft,w,r)
    preview,disposition=assemble(draft,w,r,held,approval)
    page=render(preview);probe=legacy_probe(root,preview)
    s={"version":VERSION,"writer_run":RUN,"preparation_run":live.PREP_RUN,"edition_date":DATE,"draft_sha256":DRAFT_SHA,
       "brief_count":1,"held_full_story_count":1,"held_source_count":1,"unselected_count":45,
       "brief_sha256":approval["brief_sha256"],"preview_sha256":SHA(CANON(preview)),"html_sha256":SHA(page.encode()),
       "disposition_sha256":SHA(CANON(disposition)),"legacy_probe":probe,"essential_count":0,"ranked_edition_count":0,"catchup_count":0,
       "effective_relevance_days":None,"source_requests":0,"model_requests":0,"publication_authorized":False,"shadow_only":True,"code_pins":PINS}
    return s,preview,disposition,page

def run(root,source,prepared,actual,out,reservation):
    rid,head=os.environ.get("GITHUB_RUN_ID",""),os.environ.get("GITHUB_SHA","")
    NEED(rid.isdigit() and re.fullmatch(r"[0-9a-f]{40}",head) and os.environ.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and reservation.read_text()==rid+"\n","First attempt reservation")
    s,p,d,h=build(root,source,prepared,actual);s.update(run_id=rid,head_sha=head)
    out.mkdir(parents=True,exist_ok=False)
    for n,obj in (("limited-edition-private.json",p),("editorial-disposition-private.json",d),("disposition-summary.json",s)):
        live.adapter.atomic(out/n,obj)
    (out/"limited-preview-private.html").write_text(h,encoding="utf-8")
    print("Limited shadow brief:",s["brief_count"],"full story held:",s["held_full_story_count"],"source held:",s["held_source_count"],"AI requests:",0,flush=True)

class Tests(unittest.TestCase):
    root=None;source=None;prepared=None;actual=None
    @classmethod
    def setUpClass(cls):
        cls.draft,cls.w,cls.r,cls.held=replay(cls.root,cls.source,cls.prepared,cls.actual)
        cls.approval=decision(brief_content(cls.draft,cls.w),cls.draft,cls.w,cls.r)
        cls.preview,cls.disposition=assemble(cls.draft,cls.w,cls.r,cls.held,cls.approval)
    def test_exact_original_held(self):
        self.assertEqual(SHA(CANON(self.disposition["original_draft"])),DRAFT_SHA)
        self.assertEqual(self.disposition["full_draft_status"],"held_editorial_review")
        self.assertEqual(self.disposition["legacy_edition"]["dated_edition_ids"],[])
    def test_brief_exact(self):
        b=self.preview["briefs"][0];self.assertEqual((b["title"],b["summary"]),(self.draft["title"],self.draft["summary"]))
        self.assertFalse(any(k in b for k in ("full_story","importance","watch","relevance_days")))
    def test_review_not_generic(self):
        a=copy.deepcopy(self.approval);a["brief_sha256"]="a"*64
        with self.assertRaises(ValueError):assemble(self.draft,self.w,self.r,self.held,a)
    def test_edited_draft_rejected(self):
        d=copy.deepcopy(self.draft);d["summary"]+="changed"
        with self.assertRaises(ValueError):assemble(d,self.w,self.r,self.held,self.approval)
    def test_reference_drift(self):
        r=copy.deepcopy(self.r);r["critical_anchors"]=[]
        with self.assertRaises(ValueError):assemble(self.draft,self.w,r,self.held,self.approval)
    def test_no_ranking_or_catchup(self):
        self.assertEqual(self.preview["essential_ids"],[]);self.assertEqual(self.preview["ranked_edition_ids"],[])
        self.assertEqual(self.preview["catchup_candidate_ids"],[]);self.assertIsNone(self.disposition["effective_relevance_days"])
        self.assertEqual(self.disposition["writer_relevance_raw"],14)
    def test_held_cannot_promote(self):
        h=copy.deepcopy(self.held);h["draft_created"]=True
        with self.assertRaises(ValueError):assemble(self.draft,self.w,self.r,h,self.approval)
    def test_preview_not_production(self):
        self.assertNotIn("stories",self.preview);self.assertTrue(self.preview["shadow_only"]);self.assertFalse(self.preview["publication_authorized"])
    def test_render_no_held_leakage(self):
        h=render(self.preview)
        self.assertIn(html.escape(self.draft["title"]),h);self.assertIn(html.escape(self.draft["summary"]),h)
        self.assertNotIn(self.draft["full_story"],h);self.assertNotIn(self.draft["importance"],h);self.assertNotIn("CMA",h)
        self.assertIn("完整文章及分析仍待審查",h);self.assertNotIn("<script",h)
    def test_render_rejects_rank(self):
        p=copy.deepcopy(self.preview);p["essential_ids"]=[self.draft["id"]]
        with self.assertRaises(ValueError):render(p)
    def test_legacy_actual_consumer(self):
        x=legacy_probe(self.root,self.preview);self.assertEqual(x["top_count"],1);self.assertFalse(x["legacy_consumer_compatible"])
    def test_legacy_pending_stays_held(self):
        x=legacy.legacy_partial_probe();self.assertEqual(x["pending_status"],"held_content");self.assertTrue(x["snapshot_unchanged"])
    def test_no_model_source_or_publication(self):
        s,_,_,_=build(self.root,self.source,self.prepared,self.actual)
        self.assertEqual((s["source_requests"],s["model_requests"]),(0,0));self.assertFalse(s["publication_authorized"])

def main():
    a=argparse.ArgumentParser();a.add_argument("--root",type=Path,default=Path("."));a.add_argument("--source",type=Path,required=True)
    a.add_argument("--prepared",type=Path,required=True);a.add_argument("--actual",type=Path,required=True)
    a.add_argument("--self-test",action="store_true");a.add_argument("--preflight",action="store_true");a.add_argument("--output",type=Path);a.add_argument("--reservation",type=Path)
    p=a.parse_args()
    if p.self_test:
        Tests.root=p.root;Tests.source=p.source;Tests.prepared=p.prepared;Tests.actual=p.actual;unittest.main(argv=[__file__]);return
    if p.preflight:
        s,_,_,_=build(p.root,p.source,p.prepared,p.actual);print(json.dumps(s),flush=True);return
    NEED(p.output is not None and p.reservation is not None,"Output/reservation")
    run(p.root,p.source,p.prepared,p.actual,p.output,p.reservation)
if __name__=="__main__":main()
