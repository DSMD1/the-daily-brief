"""V59.7.7b: private, offline, retrospective temporal-context projection.
Manual source/Watch observations only; no automatic date/prose parsing, no
publication authority, no model/source requests and no mutation of originals.
"""
import argparse,copy,hashlib,html,json,unittest
from datetime import date
from pathlib import Path

VERSION="59.7.7b"
AS_OF="2026-12-29"
PINS={
"H1-private.json":"1e6256965edf0ff3c22b445ac4dde919ee9db4891c60540345475ed7b3298e00",
"H1-reference.json":"596551b61bcd9903f65df1d7ebfc30a8c2a4cd57cb7bcffb081ea075a53444fd",
"H2-private.json":"20294dcd877d7e220df1b26d763fd46bb7b54ed5c26513e7409ae181d37a6a75",
"H2-reference.json":"5a66e609bffdf2c45e2f53333a4acf9880e5703e2098a71171cd12b82cbaeb0f",
"H4-private.json":"eecba3b12dbb1ac964535bd1c68e72c85bf5d5c10ec303478f5c97dd8aa60c15",
"H4-reference.json":"a5b18f912af3400cafe45389c3da368168371bcec2d51d96d1bb4124faa2ad1b",
"H9-private.json":"0c73ed22ce2fe10bbd932be31bfc819f007995239952e65af4719e80c1f7e186",
"H9-reference.json":"bd08f3315b3919a3ae3bcbb2a4572a0d949b63cd442030e2b75c71fe5a7c1543",
"cross-case-review.json":"a23e9bb5156ea088b470cba4714eacdbcb955886758c82c38c421afc1a117e4d"}
CASES=("H1","H2","H4","H9")
ARMS={"H1":"candidate","H2":"candidate","H4":"revised","H9":"H9"}
DRAFT_PINS={
"H1":"ef52d6bb33db9016339c92922a0fc451cbe3c8365547f7de0d673fcb172fde4a",
"H2":"064afb200f93f5f88614786556282cf26e04badebe6a757a8ab305a2d1181320",
"H4":"33c4f44caf7f16b952ea5ddcf376ff9db3ea501111b769ab5f6f0c3f4577edff",
"H9":"5d9bccc8897a9b63b792af9a668fae803f99688b7fa10a8f1d7810c288a8141f"}
SHA=lambda b:hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def read_day(s):
    need(isinstance(s,str),"Day required")
    try:d=date.fromisoformat(s)
    except ValueError:raise ValueError("Exact calendar day required")
    need(d.isoformat()==s,"No inferred precision")
    return d
# Independently reviewed notes. Dates refer to original source-local calendar
# days, not a precise HKT instant. No claim of current verification.
REVIEW={
"H1":{"published_day":"2026-12-18","reported":"政府公布改革方案，部分措施仍屬計劃或建議。","basis":"H1-A1/A2/A3; KU169/185","watch":[
    ("undated_plan",None,"原文表示新一年公布白皮書，沒有確實日期。","H1 context row22; KU185"),
    ("undated_plan",None,"下一輪2030年後項目接駁報價；結果未確認。","H1-A2; KU185"),
    ("undated_plan",None,"Ofgem仍屬罰則建議，落實日期未確認。","H1-A3; KU169/185")]},
"H2":{"published_day":"2026-12-21","reported":"政府公布臨時出口許可延期期，並非完成收購。","basis":"H2 standalone/full-story anchors; KU171/185","watch":[
    ("held_mismatch","2027-03-20","原文第一階段是表達收購意向，不是正式收購要約；原Watch程序表達有誤。","H2 full-story anchor; KU171/185"),
    ("conditional",None,"第二個六個月延期期取決於簽署選擇權協議，沒有確實開始日期。","H2 full-story anchor; KU171/185")]},
"H4":{"published_day":"2026-12-27","reported":"第二次太空行走及馬達短暫測試已完成；四條液體管線仍待接駁。","basis":"H4 standalone/full story/Watch anchors; KU175/185","watch":[
    ("not_before","2026-12-29","原文第三次太空行走最早可於該日進行，不是已確認完成。","H4 Watch anchor; KU175/185"),
    ("not_before","2026-12-29","故障模組移往永久位置屬同一次原文第三次太空行走計劃；所列最早日期屬母計劃，並非獨立確認的行動日期或結果。","H4 Watch anchor; KU175/185")]},
"H9":{"published_day":"2026-11-18","reported":"原文公布五個威爾斯志願團體獲獎，並交代下一年度提名安排。","basis":"H9 standalone/Watch anchors; KU184/185","watch":[
    ("deadline","2026-12-01","原文當時的下一年度提名截止日；沒有後續結果或新期限資料。","H9 Watch anchor; KU184/185")]}}
LABELS={"before_deadline":"原文所列截止日尚未到（未重新確認開放狀態）","on_deadline":"截止日期同日（時間及開放狀態未確認）",
"past_deadline":"原文歷史截止日（後續情況未確認）","before_not_before":"原文最早計劃日期尚未到","on_not_before":"已到原文最早計劃日期（結果未確認）",
"past_not_before":"已過原文最早計劃日期（結果未確認）","undated_plan":"原文計劃（確實日期未明）","conditional":"原文條件式後續（未確認）","held_mismatch":"原Watch有語義問題，暫不展示為後續","unknown":"時間與狀態未明"}
def temporal(role,day,as_of):
    today=read_day(as_of)
    if role=="held_mismatch":
        if day is not None:read_day(day)
        key="held_mismatch"
    elif role in ("deadline","not_before"):
        if day is None:key="unknown"
        else:
            d=read_day(day)
            key=("before" if today<d else "on" if today==d else "past")+"_"+role
    elif role in ("undated_plan","conditional","unknown"):
        need(day is None,"Undated roles cannot fabricate exact day");key=role
    else:raise ValueError("Unreviewed role")
    # Same-day boundaries are calendar-only; never assert actual completion.
    lane="dated_prospective_candidate" if key in ("before_deadline","before_not_before") else "undated_source_plan_candidate" if key in ("undated_plan","conditional") else "held_or_historical_context"
    return {"status":key,"label":LABELS[key],"lane":lane,"current_state_verified":False,"outcome_inferred":False}
def load(root):
    out={}
    for n,p in PINS.items():
        raw=(root/n).read_bytes();need(SHA(raw)==p,"Frozen input drift: "+n);out[n]=json.loads(raw)
    return out
def select(d,event):
    obj=d[event+"-private.json"];need(obj["event"]==event and obj["publication_authorized"] is False,"Original identity/authority")
    rows=[r for r in obj["rows"] if r.get("arm",r.get("event"))==ARMS[event]]
    need(len(rows)==1 and rows[0]["outcome"]=="structurally_accepted" and rows[0]["publication_authorized"] is False,"Held draft binding")
    draft=rows[0]["draft"];need(draft["id"]==event and set(draft)=={"id","title","summary","full_story","importance","watch"},"Original draft shape")
    return copy.deepcopy(draft)
def project(d,as_of=AS_OF):
    read_day(as_of);need([x["event"] for x in d["cross-case-review.json"]["evidence"]]==list(CASES),"Review scope")
    cases=[]
    for event in CASES:
        ref=d[event+"-reference.json"]
        need(ref.get("event",ref.get("case"))==event and ref["publication_authorized"] is False,"Reference identity")
        original=select(d,event);observations=REVIEW[event]
        need(len(original["watch"])==len(observations["watch"]),"Watch review census")
        need(read_day(observations["published_day"])<=read_day(as_of),"Source after review date")
        rows=[]
        for i,(role,day,note,basis) in enumerate(observations["watch"]):
            rows.append({"index":i,"original_watch":original["watch"][i],"role":role,"source_day":day,"reviewed_note":note,"support":basis,**temporal(role,day,as_of)})
        cases.append({"case":event,"arm":ARMS[event],"original":original,"original_digest":SHA(canonical(original)),
            "context":{"published_day":observations["published_day"],"edition_calendar_day":as_of,"reported_state":observations["reported"],"basis":observations["basis"],
                       "watch_review":rows,"live_verified":False},"disposition":"held_research_only","publication_authorized":False,"rank_authorized":False})
    return {"version":VERSION,"as_of":as_of,"cases":cases,"originals_unchanged":True,"semantic_authority":False,"publication_authorized":False,"rank_authorized":False,"model_calls":0,"source_requests":0}
def validate(packet):
    need(packet["version"]==VERSION and packet["semantic_authority"] is False and packet["publication_authorized"] is False and packet["rank_authorized"] is False and packet["originals_unchanged"] is True and packet["model_calls"]==packet["source_requests"]==0,"Research authority")
    need(tuple(c["case"] for c in packet["cases"])==CASES,"Case census")
    for c in packet["cases"]:
        need(c["publication_authorized"] is False and c["rank_authorized"] is False and c["disposition"]=="held_research_only","Research authority")
        need(SHA(canonical(c["original"]))==c["original_digest"]==DRAFT_PINS[c["case"]],"Original mutation")
        v=c["context"];ref=REVIEW[c["case"]]
        need(v["live_verified"] is False and v["published_day"]==ref["published_day"] and v["reported_state"]==ref["reported"] and v["basis"]==ref["basis"] and v["edition_calendar_day"]==packet["as_of"],"Context drift")
        need(len(v["watch_review"])==len(c["original"]["watch"])==len(ref["watch"]),"Watch census")
        for i,row in enumerate(v["watch_review"]):
            role,day,note,basis=ref["watch"][i]
            expected={"index":i,"original_watch":c["original"]["watch"][i],"role":role,"source_day":day,"reviewed_note":note,"support":basis,**temporal(role,day,packet["as_of"])}
            need(row==expected,"Watch projection drift")
def render(packet):
    validate(packet);e=lambda s:html.escape(str(s),quote=True)
    out=['<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Reader Surface Context｜私人研究</title>',
         '<style>body{font:16px/1.7 system-ui,sans-serif;background:#f5f3ef;color:#20201e;margin:0}main{max-width:1180px;margin:auto;padding:24px}h1,h2,h3{line-height:1.25}h1{font-size:30px}section{margin:24px 0}.pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.panel{background:#fff;padding:20px;border:1px solid #d8d6d0;border-radius:8px}.notice{padding:12px;background:#f1e9db}.context{padding:12px;background:#e8f1ed;border-left:4px solid #48745e}.watch{border:1px solid #ddd;padding:10px;margin:10px 0}p{white-space:pre-wrap}small{color:#54554f}details{margin:12px 0}@media(max-width:740px){.pair{grid-template-columns:1fr}}</style>',
         '<main><h1>Reader Surface Context</h1><p class="notice">私人研究比較｜四篇原始草稿全部未獲刊登授權；右側脈絡是人工核對資料，不是最新新聞或自動修正。</p>']
    for c in packet["cases"]:
        event=c["case"];d=c["original"];v=c["context"]
        def article():
            return '<h3>'+e(d["title"])+'</h3><p>'+e(d["summary"])+'</p><details><summary>原始內文及 Why（未修正）</summary><p>'+e(d["full_story"])+'</p>'+('<h3>Why</h3><p>'+e(d["importance"])+'</p>' if d["importance"] else '')+'</details>'
        out+=['<section data-case="'+e(event)+'"><h2>'+e(event)+'</h2><div class="pair"><div class="panel" data-side="original"><small>原始草稿｜未刊登</small>',article(),'<h3>原始 Watch</h3><ul>']
        out+=['<li>'+e(x)+'</li>' for x in d["watch"]];out+=['</ul></div><div class="panel" data-side="context"><small>研究比較｜非正式版次</small>',
          '<div class="context"><strong>原文發布日：'+e(v["published_day"])+'</strong><br>閱讀日（研究）：'+e(v["edition_calendar_day"])+'<p>'+e(v["reported_state"])+'</p><small>僅反映原文時間，後續未重新確認。</small></div>',article(),'<h3>後續脈絡（人工核對）</h3>']
        for row in v["watch_review"]:
            out+=['<div class="watch" data-lane="'+e(row["lane"])+'"><strong>'+e(row["label"])+'</strong>'+('<p>原文日期：'+e(row["source_day"])+'</p>' if row["source_day"] else '')+'<p>'+e(row["reviewed_note"])+'</p>']
            # Only a reviewed future or undated plan can retain original wording
            # as a candidate, never imply scheduled/confirmed present status.
            if row["lane"] in ("dated_prospective_candidate","undated_source_plan_candidate"):
                out+=['<details><summary>原Watch（候選，未刊登）</summary><p>'+e(row["original_watch"])+'</p></details>']
            out+=['</div>']
        out+=['</div></div></section>']
    out+=['</main></html>'];return "\n".join(out)
def summary(packet):
    validate(packet)
    rows=[r for c in packet["cases"] for r in c["context"]["watch_review"]]
    return {"version":VERSION,"as_of":packet["as_of"],"cases":[{"id":c["case"],"original_digest":c["original_digest"],"watch_status":[r["status"] for r in c["context"]["watch_review"]]} for c in packet["cases"]],
            "actual_drafts":len(packet["cases"]),"original_watch_items":len(rows),"dated_prospective_candidates":sum(r["lane"]=="dated_prospective_candidate" for r in rows),"undated_plan_candidates":sum(r["lane"]=="undated_source_plan_candidate" for r in rows),"held_or_historical":sum(r["lane"]=="held_or_historical_context" for r in rows),"source_requests":0,"model_calls":0,"publication_authorized":False}
class Tests(unittest.TestCase):
    def test_deadline_edges(self):
        for day,status in (("2026-11-30","before_deadline"),("2026-12-01","on_deadline"),("2026-12-02","past_deadline")):
            r=temporal("deadline","2026-12-01",day);self.assertEqual(r["status"],status);self.assertFalse(r["outcome_inferred"])
    def test_planned_day_edges(self):
        for day,status in (("2026-12-28","before_not_before"),("2026-12-29","on_not_before"),("2026-12-30","past_not_before")):
            r=temporal("not_before","2026-12-29",day);self.assertEqual(r["status"],status);self.assertFalse(r["current_state_verified"])
    def test_unknown_and_condition(self):
        self.assertEqual(temporal("deadline",None,AS_OF)["status"],"unknown")
        self.assertEqual(temporal("conditional",None,AS_OF)["status"],"conditional")
        with self.assertRaises(ValueError):temporal("conditional","2027-01-01",AS_OF)
    def test_mismatch_even_future(self):
        self.assertEqual(temporal("held_mismatch","2027-03-20",AS_OF)["lane"],"held_or_historical_context")
    def test_date_precision(self):
        for bad in ("2027","2027-03","20270320","2027-02-30"):
            with self.assertRaises(ValueError):temporal("deadline",bad,AS_OF)
class ActualTests(unittest.TestCase):
    def test_actual_projection(self):
        d=load(Path(".v5977b-input"));before=canonical(d);p=project(d)
        self.assertEqual(canonical(d),before)
        s=summary(p);self.assertEqual(s["actual_drafts"],4);self.assertEqual(s["original_watch_items"],8)
        self.assertEqual(s["dated_prospective_candidates"],0);self.assertEqual(s["undated_plan_candidates"],4)
        self.assertEqual(s["held_or_historical"],4)
        self.assertEqual([r["status"] for r in p["cases"][3]["context"]["watch_review"]],["past_deadline"])
    def test_render_no_historical_as_candidate(self):
        p=project(load(Path(".v5977b-input")));page=render(p)
        self.assertEqual(page.count('data-side="original"'),4);self.assertEqual(page.count('data-side="context"'),4)
        self.assertEqual(page.count('data-lane="held_or_historical_context"'),4)
        self.assertEqual(page.count("原Watch（候選，未刊登）"),4)
        self.assertIn("後續情況未確認",page)
    def test_tampering(self):
        p=project(load(Path(".v5977b-input")));p["cases"][3]["context"]["watch_review"][0]["lane"]="dated_prospective_candidate"
        with self.assertRaises(ValueError):render(p)
        p=project(load(Path(".v5977b-input")));p["cases"][0]["original"]["summary"]="modified"
        p["cases"][0]["original_digest"]=SHA(canonical(p["cases"][0]["original"]))
        with self.assertRaises(ValueError):render(p)
    def test_hold_authority(self):
        p=project(load(Path(".v5977b-input")));p["cases"][1]["publication_authorized"]=True
        with self.assertRaises(ValueError):render(p)
    def test_historical_boundary_without_new_evidence(self):
        p=project(load(Path(".v5977b-input")),"2027-03-21")
        self.assertEqual(p["cases"][1]["context"]["watch_review"][0]["status"],"held_mismatch")
        self.assertEqual(p["cases"][2]["context"]["watch_review"][0]["status"],"past_not_before")
        self.assertFalse(p["cases"][2]["context"]["watch_review"][0]["outcome_inferred"])
def main():
    a=argparse.ArgumentParser();a.add_argument("--input",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    need(x.input is not None and x.output is not None,"Paths required")
    packet=project(load(x.input));x.output.mkdir(mode=0o700,exist_ok=False)
    for n,v in (("context-private.json",packet),("context-summary.json",summary(packet))):
        (x.output/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n")
    (x.output/"reader-context-preview.html").write_text(render(packet))
    files={name:{"bytes":(x.output/name).stat().st_size,"sha256":SHA((x.output/name).read_bytes())} for name in ("context-private.json","context-summary.json","reader-context-preview.html")}
    (x.output/"manifest.json").write_text(json.dumps({"version":VERSION,"as_of":AS_OF,"files":files,"publication_authorized":False},indent=2)+"\n")
    print(json.dumps(summary(packet),ensure_ascii=False))
if __name__=="__main__":main()
