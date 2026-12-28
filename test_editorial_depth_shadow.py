"""V59.6.12: offline mixed-status reader shadow, not a release or semantic gate.
Human-reviewed example only. No fetch, model, ranking, mutation or publication.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit

VERSION = "59.6.12"
PINS = {
    "u2-assessment.json":"b6fcb815b266a12b5d3e90aa7d0a00d0153c929e2bce28d9b952a2fc29b0aea2",
    "u2-writer.json":"0b8800a98a9ac377432cb3e3389a4d9fa7ffedc98d6c0d0c3d86b180641b2b33",
    "u2-reference.json":"094eacc94597778bb26967b0bcf4d2dbec6d4337d01de8bdf1d388796e3c2878",
    "u1-writer.json":"05aacd5fe2d44acaa71410a1fa8379f0836f9a51ac3e0da615fca1f5b215ea47",
    "s1-review.json":"d7f613aec509f4a484a84f51107716e66f1f508b04459ecce59680e6faefe2fa",
    "sitemap-readiness.json":"5dab5505a4651415aff5a0fd24de2f476c5d616c759335870d64d6bd1f5a0ac2",
    "f1-hold.json":"5053368941b364bb721a261b952a7cb78bbf0b93b0e504f0f4650b5cc43afaaf",
    "prior-reference.json":"f234543b49be571d54efedb682c52438979660ba0bb8a1b63f0e1b8c18cab300",
    "f-selection.json":"b5a26efc05ae5528b2cf19db5692b96047d2df4573d485e4f2472d8fe2b0963c",
    "manual-u2.json":"5ee896c1b83e20fb152a38ab8aa732c86511362fd6163503d0dfa742feda2bfe",
}
SHA = lambda b: hashlib.sha256(b).hexdigest()
PRESENTATIONS = {"brief_candidate","context_link_candidate","source_link_pending","held"}

def require(ok, reason):
    if not ok: raise ValueError(reason)

def load_exact(folder):
    d = {}
    for name, digest in PINS.items():
        raw = (folder/name).read_bytes()
        require(SHA(raw) == digest, "frozen input drift: " + name)
        d[name] = json.loads(raw)
    return d

def safe_link(url):
    p = urlsplit(url)
    require(p.scheme == "https" and p.hostname and not p.username and not p.password
            and not p.fragment and not any(c.isspace() for c in url), "unsafe source link")
    return url

def row(id, status, presentation="held", **fields):
    require(presentation in PRESENTATIONS, "unsupported presentation")
    item = dict(id=id, original_disposition=status, presentation=presentation,
                publication_authorized=False, rank_authorized=False, **fields)
    # Explicit surface allow-list: no original draft, full story, watch or hidden text.
    allowed = {"id","original_disposition","presentation","publication_authorized","rank_authorized"}
    if presentation != "held":
        allowed |= {"label","source_url"}
        safe_link(item["source_url"])
        require(bool(item["label"]), "missing label")
    if presentation == "brief_candidate":
        allowed |= {"title","summary","importance","support"}
        require(bool(item.get("title")) and bool(item.get("summary")), "missing brief")
        require(set(item["support"]) == ({"title","summary","importance"} if item.get("importance") else {"title","summary"})
                and all(isinstance(a,list) and a for a in item["support"].values()), "manual support missing")
    require(set(item) <= allowed, "forbidden surface content")
    return item

def replay(d):
    uw, u1 = d["u2-writer.json"],d["u1-writer.json"]
    ref, adj, m = d["u2-reference.json"],d["u2-assessment.json"],d["manual-u2.json"]
    for parent, event in ((uw,"U2"),(u1,"U1")):
        s = parent["summary"]
        require(s["event"]==event and s["status"]=="held_for_semantic_review"
                and not s["publication_authorized"] and not s["semantic_evaluation_complete"], "writer status drift")
    require(adj["run_id"]==uw["summary"]["run_id"] and m["case"]=="U2"
            and m["original_draft_status"]==uw["summary"]["status"]
            and not m["publication_authorized"], "manual review binding")
    valid = {a["id"] for a in ref["independent_review_expectations"]}
    require(all(set(a)<=valid for a in m["support"].values()), "unknown support anchor")
    cases = [row("U2",uw["summary"]["status"],"brief_candidate",
                 label="人工校訂短訊候選｜未刊登",source_url=ref["url"],
                 title=m["title"],summary=m["summary"],importance=m["importance"],support=m["support"]),
             row("U1",u1["summary"]["status"])]
    prior = {c["id"]:c for c in d["prior-reference.json"]["cases"]}
    require(prior["R1"]["genre"]=="contributor_analysis" and not prior["R1"]["writer_ready"]
            and not prior["I7"]["writer_ready"],"context/hold drift")
    cases.append(row("R1","context_or_labeled_recommended_candidate","context_link_candidate",
                     label="Rest of World｜作者觀點（背景閱讀候選）",source_url=prior["R1"]["source_url"]))
    cases.append(row("I7",prior["I7"]["automated_access"]))
    s = {c["id"]:c for c in d["sitemap-readiness.json"]["cases"]}
    require(set(s)=={"S1","S2","S3"} and all(not c["writer_authorized"] for c in s.values()),"source scope drift")
    desk = d["s1-review.json"]
    require(desk["body_match"] and desk["url"]==s["S1"]["target"]
            and desk["body_sha256"]==s["S1"]["body_sha256"],"S1 evidence mismatch")
    cases += [row("S1","body_verified_writer_scope_held","source_link_pending",
                  label="Euronews｜原文連結（待編輯；翻譯版本）",source_url=desk["url"]),
              row("S2",s["S2"]["reason"]),row("S3","http_"+str(s["S3"]["http_status"]))]
    f = d["f1-hold.json"]
    sel = {c["id"]:c for c in d["f-selection.json"]["cases"]}
    require(f["target"]==sel["F1"]["link"] and f["result"]["status"]=="held_source"
            and set(sel)=={"F1","F2","F3"} and all(not c["writer_authorized"] for c in sel.values()),"F cohort drift")
    cases += [row("F1",f["result"]["reason"]),row("F2","selection_hold"),row("F3","selection_hold")]
    require(len({x["id"] for x in cases})==10,"case census")
    return dict(version=VERSION,mode="private_mixed_status_shadow_only",cases=cases,
                original_drafts_unchanged=True,publication_authorized=False,rank_authorized=False,
                essential_ids=[],model_calls=0,source_requests=0)

def render(packet):
    require(not packet["publication_authorized"] and not packet["rank_authorized"]
            and packet["essential_ids"]==[],"publication/rank scope")
    e = lambda s: html.escape(s,quote=True)
    out = ['<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><title>Editorial depth shadow</title>',
           '<main><h1>編輯深度測試｜非正式版次</h1><p>私人研究預覽，未授權刊登。</p>']
    for c in packet["cases"]:
        # Revalidate projection even if caller supplies a modified packet.
        keys={"id","original_disposition","presentation","publication_authorized","rank_authorized"}
        require(c["publication_authorized"] is False and c["rank_authorized"] is False,"item authority")
        row(c["id"],c["original_disposition"],c["presentation"],**{k:v for k,v in c.items() if k not in keys})
        if c["presentation"]=="held": continue
        out.append('<article data-case="'+e(c["id"])+'"><p>'+e(c["label"])+'</p>')
        if c["presentation"]=="brief_candidate":
            out += ['<h2>'+e(c["title"])+'</h2>','<p>'+e(c["summary"])+'</p>']
            if c.get("importance"):
                out += ['<h3>Why it matters</h3><p>'+e(c["importance"])+'</p>']
        out += ['<a href="'+e(c["source_url"])+'" rel="noreferrer">原始來源</a></article>']
    out.append('</main></html>'); return "\n".join(out)

def summary(packet, rendered):
    return dict(version=VERSION,mode=packet["mode"],
                cases=[{k:c[k] for k in ("id","original_disposition","presentation")} for c in packet["cases"]],
                reader_shadow_items=sum(c["presentation"]!="held" for c in packet["cases"]),
                held_ledger_only=sum(c["presentation"]=="held" for c in packet["cases"]),
                full_stories=0,publication_authorized=False,rank_authorized=False,model_calls=0,source_requests=0,
                preview_sha256=SHA(rendered.encode()),original_drafts_unchanged=True)

class Tests(unittest.TestCase):
    def brief(self,importance=None):
        kw=dict(label="未刊登",source_url="https://example.org/report",title="政策計劃",summary="有條件的政策。",
                support={"title":["A1"],"summary":["A1"]})
        if importance is not None:
            kw.update(importance=importance);kw["support"]["importance"]=["A2"]
        return row("B","held_for_semantic_review","brief_candidate",**kw)
    def packet(self,*cases):
        return dict(cases=list(cases),publication_authorized=False,rank_authorized=False,essential_ids=[])
    def test_no_forced_why(self):
        self.assertNotIn("Why it matters",render(self.packet(self.brief())))
    def test_grounded_optional_section(self):
        self.assertIn("Why it matters",render(self.packet(self.brief("有資料支持的影響"))))
    def test_held_not_rendered(self):
        self.assertNotIn('data-case="H"',render(self.packet(row("H","held_source"))))
    def test_no_held_text(self):
        with self.assertRaises(ValueError):row("H","held_source",summary="unreviewed text")
    def test_no_full_story(self):
        with self.assertRaises(ValueError):row("H","held_source","full_story")
    def test_context_link_no_generated_summary(self):
        with self.assertRaises(ValueError):row("R","context","context_link_candidate",label="context",source_url="https://example.org/a",summary="unreviewed")
    def test_rank_cannot_leak(self):
        p=self.packet(self.brief());p["essential_ids"]=["B"]
        with self.assertRaises(ValueError):render(p)
    def test_publish_cannot_leak(self):
        p=self.packet(self.brief());p["cases"][0]["publication_authorized"]=True
        with self.assertRaises(ValueError):render(p)
    def test_escape(self):
        self.assertIn("&lt;script&gt;",render(self.packet(self.brief("<script>"))))
    def test_invalid_link(self):
        with self.assertRaises(ValueError):row("S","pending","source_link_pending",label="source",source_url="javascript:alert(1)")
    def test_missing_anchor(self):
        b=self.brief();b["support"]={}
        with self.assertRaises(ValueError):render(self.packet(b))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path);p.add_argument("--output",type=Path)
    p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__])
    else:
        packet=replay(load_exact(a.input));page=render(packet);s=summary(packet,page)
        a.output.mkdir(parents=True,exist_ok=False)
        for name,obj in (("shadow-private.json",packet),("shadow-summary.json",s)):
            (a.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (a.output/"shadow.html").write_text(page,encoding="utf-8")
        print(json.dumps(s,ensure_ascii=False,indent=2))
