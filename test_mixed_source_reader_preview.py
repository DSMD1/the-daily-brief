"""V59.7.1d private same-cohort desk reference. Not Writer output or publication."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import html
import json
from pathlib import Path
import unittest
from html.parser import HTMLParser
from test_editorial_depth_shadow import safe_link, row

VERSION="59.7.1d"
PINS={
 "editorial-review.json":"239856d6bc2b2620bf20c7c7b7e0f3df7961113f",
 "prospective-selection.json":"1a2bb4b6404d6177cf823a5de896b890034f6727",
 "phase-b-private.json":"b2482c730226165dfd4781ffe7274c6d1b520f9b",
 "phase-a-private.json":"b10eb88b894a2f6f251c6fba00cb220fadc14c2e",
 "curated-briefs.json":"fe2b6773651119a3f628aa192afe828d1e715f07",
}
CASES=("B1","B2","B3","B4")
SHA=lambda b:hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def load(folder):
    require(blob(Path(__file__).with_name("test_editorial_depth_shadow.py").read_bytes())=="2027d719d6bfbb8d8df68a58c122d38b1d37d75e","renderer contract drift")
    data={}
    for n,h in PINS.items():
        raw=(folder/n).read_bytes();require(blob(raw)==h,"frozen input drift: "+n)
        data[n]=json.loads(raw)
    return data

def bind(d,now):
    a,b,s,r,m=(d[n] for n in ("phase-a-private.json","phase-b-private.json","prospective-selection.json","editorial-review.json","curated-briefs.json"))
    require(a["run_id"]==s["parent_run"]==b["parent_run"]=="52277627965" and b["run_id"]==r["parent_run"]=="52472441906","parent run mismatch")
    require(r["parent_private_blob"]==PINS["phase-b-private.json"] and r["selection_blob"]==b["selection_blob"]==PINS["prospective-selection.json"] and m["review_blob"]==PINS["editorial-review.json"],"binding drift")
    require(tuple(x["case"] for x in r["cases"])==tuple(x["case"] for x in m["items"])==tuple(x["case"] for x in s["selection"])==CASES,"sample drift")
    by={x["id"]:x for x in b["cases"]}
    lead={x["candidate_id"]:x for x in a["leads"]}
    require(len(lead)==len(a["leads"])==len(s["ledger"])==63 and set(lead)=={x["candidate_id"] for x in s["ledger"]},"census mismatch")
    selected={x["candidate_id"] for x in s["selection"]}
    require(len(selected)==4 and r["writer_eligible"]==0 and b["source_ready_packets"]==0 and not any((m["publication_authorized"],m["rank_authorized"],r["publication_authorized"],r["rank_authorized"])),"authority drift")
    rows=[]
    for sel,rev,brief in zip(s["selection"],r["cases"],m["items"]):
        k=sel["case"];orig=by[k];l=lead[sel["candidate_id"]]
        require(sel["candidate_id"]==rev["candidate_id"]==orig["candidate_id"] and sel["link"]==rev["url"]==orig["target"]==l["link"]==brief["source_url"],"case binding drift")
        require(not rev["source_ready"] and not rev["writer_authorized"] and not orig["writer_authorized"] and not brief["writer_authorized"] and not brief["independently_corroborated"],"case authority drift")
        require(rev["runner_digest"]==(orig.get("body_sha256") or orig.get("text_sha256")),"digest drift")
        match=rev["desk_body"]["sha256"]==rev["runner_digest"]
        require(match==rev["desk_body"]["exact_runner_match"] and brief["source_binding"]==("exact_desk_runner_match" if match else "desk_only_runner_scope_unresolved"),"case scope drift")
        require(brief["visible_date_utc"]==rev["visible_date_utc"] and brief["presentation"]=="limited_brief_candidate","surface metadata drift")
        require(set(brief)=={"case","title","summary","detail","label","support","presentation","independently_corroborated","writer_authorized","source_binding","visible_date_utc","source_url"},"unreviewed field")
        require(set(brief["support"])=={"title","summary","detail"} and all(isinstance(i,int) and 1<=i<=len(rev["anchors"]) for ids in brief["support"].values() for i in ids) and all(brief["support"].values()),"anchor reference drift")
        # Use prior explicit surface allowlist (detail is optional grounded context).
        row(k,"writer_scope_held","brief_candidate",label=brief["label"],source_url=safe_link(brief["source_url"]),title=brief["title"],summary=brief["summary"],importance=brief["detail"],support={"title":brief["support"]["title"],"summary":brief["support"]["summary"],"importance":brief["support"]["detail"]})
        pub=datetime.fromisoformat(brief["visible_date_utc"].replace("Z","+00:00"))
        age=(now-pub).total_seconds()/3600
        require(age>=0,"future source timestamp")
        rows.append(dict(**brief,age_hours_at_render=round(age,2),within_36h_at_render=age<=36,original_disposition="writer_scope_held"))
    ledger=[dict(candidate_id=x["candidate_id"],disposition="desk_curated_limited_brief" if x["candidate_id"] in selected else "not_selected_not_reviewed") for x in s["ledger"]]
    return dict(version=VERSION,as_of_utc=now.isoformat(),mode="private_desk_curated_reference",source_cohort=a["run_id"],source_review=PINS["editorial-review.json"],cases=rows,ledger=ledger,rank_authorized=False,publication_authorized=False,writer_authorized=False,model_calls=0,source_requests=0)

def render(p):
    require(not any(p[k] for k in ("rank_authorized","publication_authorized","writer_authorized")) and p["model_calls"]==p["source_requests"]==0,"scope drift")
    require(tuple(c["case"] for c in p["cases"])==CASES and len(p["ledger"])==63,"render census")
    e=lambda s:html.escape(str(s),quote=True)
    hk=timezone(timedelta(hours=8))
    stamp=lambda s:datetime.fromisoformat(s.replace("Z","+00:00")).astimezone(hk).strftime("%Y-%m-%d %H:%M HKT")
    out=['<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>The Daily Brief | Reader Preview</title>',
         '<style>*{box-sizing:border-box}body{margin:0;background:#f4f1eb;color:#202423;font:16px/1.65 system-ui,sans-serif}main{max-width:960px;margin:auto;padding:40px 28px 56px}header{border-bottom:2px solid #242c2b;padding-bottom:22px}h1{font:700 clamp(35px,6vw,58px)/1.05 Georgia,serif;letter-spacing:-1.5px;margin:0 0 14px}header p{margin:7px 0;color:#52605e}h2{font-size:22px;line-height:1.35;margin:10px 0 14px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin-top:24px}article{background:#fffdf9;border-top:3px solid #315b55;padding:24px;display:flex;flex-direction:column;min-width:0}article p{margin:0 0 14px}.meta{font-size:12px;line-height:1.5;color:#56635f}.detail{border-top:1px solid #ddd8cf;padding-top:12px;color:#414b49;font-size:14px}.source{margin-top:auto;padding-top:12px;font-size:13px;color:#315b55;overflow-wrap:anywhere}a{color:#18574e;text-underline-offset:3px}footer{margin-top:26px;padding-top:18px;border-top:1px solid #bbb7ae;color:#56635f;font-size:13px}@media(max-width:640px){main{padding:25px 16px 40px}.grid{grid-template-columns:1fr;gap:18px}article{padding:20px}h2{font-size:21px}}</style></head><body><main>',
         '<header><h1>The Daily Brief</h1><p>12月28日樣本・私人閱讀預覽</p><p>由開發夥伴核對並整理的四則短訊，非自動 Writer 產出、非正式版次。'+e(stamp(p["as_of_utc"]))+' 製作。</p></header><section class="grid" aria-label="新聞短訊">']
    for c in p["cases"]:
        require(not c["writer_authorized"] and not c["independently_corroborated"] and c["original_disposition"]=="writer_scope_held","case authority drift")
        age="樣本報道時距不超過36小時" if c["within_36h_at_render"] else "歷史樣本（超過36小時）"
        out += ['<article data-case="'+e(c["case"])+'"><p class="meta">'+e(stamp(c["visible_date_utc"]))+' · '+e(age)+'</p><h2>'+e(c["title"])+'</h2><p>'+e(c["summary"])+'</p><p class="detail">'+e(c["detail"])+'</p><div class="source">'+e(c["label"])+' · <a href="'+e(safe_link(c["source_url"]))+'" rel="noreferrer">閱讀原文</a></div></article>']
    out+=['</section><footer>本研究樣本共63個候選，4則經桌面編輯審查後呈現；其餘59個未選取及未審查。短訊未獲刊登授權，未經獨立多來源事實核實。排序非重要性排名。</footer></main></body></html>']
    return "\n".join(out)+"\n"

class Surface(HTMLParser):
    def __init__(self):super().__init__();self.cases=[];self.links=[];self.scripts=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="article":self.cases.append(a.get("data-case"))
        if tag=="a":self.links.append(a.get("href"))
        if tag=="script":self.scripts+=1
def verify(p,page):
    s=Surface();s.feed(page);s.close()
    require(s.cases==list(CASES) and s.links==[c["source_url"] for c in p["cases"]] and s.scripts==0,"surface projection drift")
    require(all(x not in page for x in ("runner_digest","writer_hold","candidate_id","research/v59.","<script")),"private field leaked")
    return dict(version=VERSION,cohort=63,selected=4,not_selected=59,desk_curated_briefs=4,full_story=0,automatic_writer=0,exact_desk_runner_matches=2,writer_ready=0,source_families=2,age_within_36h_at_render=sum(c["within_36h_at_render"] for c in p["cases"]),publication_authorized=False,rank_authorized=False,preview_sha256=SHA(page.encode()),as_of_utc=p["as_of_utc"])

class Tests(unittest.TestCase):
    folder=None
    def fresh(self):return load(self.folder)
    def p(self,d=None):return bind(d or self.fresh(),datetime(2026,12,29,8,tzinfo=timezone.utc))
    def test_actual_exact(self):
        p=self.p();self.assertEqual(len(p["ledger"]),63);self.assertEqual(verify(p,render(p))["desk_curated_briefs"],4)
    def test_source_drift(self):
        d=self.fresh();d["curated-briefs.json"]["items"][0]["source_url"]="https://example.org"
        with self.assertRaises(ValueError):self.p(d)
    def test_anchor_drift(self):
        d=self.fresh();d["curated-briefs.json"]["items"][2]["support"]["title"]=[99]
        with self.assertRaises(ValueError):self.p(d)
    def test_writer_authority(self):
        d=self.fresh();d["curated-briefs.json"]["items"][0]["writer_authorized"]=True
        with self.assertRaises(ValueError):self.p(d)
    def test_unknown_field(self):
        d=self.fresh();d["curated-briefs.json"]["items"][0]["full_story"]="unreviewed"
        with self.assertRaises(ValueError):self.p(d)
    def test_no_rank(self):
        p=self.p();p["rank_authorized"]=True
        with self.assertRaises(ValueError):render(p)
    def test_no_duplicate(self):
        d=self.fresh();d["curated-briefs.json"]["items"][1]["case"]="B1"
        with self.assertRaises(ValueError):self.p(d)
    def test_historical_age(self):
        p=bind(self.fresh(),datetime(2026,12,31,8,tzinfo=timezone.utc));self.assertEqual(verify(p,render(p))["age_within_36h_at_render"],0)
    def test_escape(self):
        p=self.p();p["cases"][0]["title"]="<script>alert(1)</script>";page=render(p)
        self.assertIn("&lt;script&gt;",page);verify(p,page)
    def test_scope_drift(self):
        d=self.fresh();d["curated-briefs.json"]["items"][3]["source_binding"]="exact_desk_runner_match"
        with self.assertRaises(ValueError):self.p(d)

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--input",required=True,type=Path);ap.add_argument("--output",type=Path);ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:Tests.folder=a.input;unittest.main(argv=[__file__])
    else:
        p=bind(load(a.input),datetime.now(timezone.utc));page=render(p);s=verify(p,page)
        a.output.mkdir(mode=0o700,exist_ok=False)
        for name,obj in (("preview-private.json",p),("preview-summary.json",s)):
            (a.output/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
        (a.output/"reader-preview.html").write_text(page)
        print(json.dumps(s,ensure_ascii=False))
