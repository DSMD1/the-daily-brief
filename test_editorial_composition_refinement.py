"""V60.31 one controlled editorial prompt refinement, same sources and V60.30d contract."""
import argparse,json,os,re
from pathlib import Path
import test_editorial_composition_union as u
d=u.d
w=u.w
h=u.h
p=u.p
require=u.require
VERSION="60.31"
PINS30D={"run-id.txt":"79f1afaa874a3c8e943a1fcc01d7c66cf72b7acc","summary.json":"0cc731204b8ec8f12fff6b7650fcd099198efc3f","manifest.json":"9aa0df129de252221c6397ac8a5a08462849f7ce","drafts.json":"a67e1503235a2cdf45f9d3ee9c8816dec331ce1c"}
BASE_WIRE_SHA="921669c1f216eba3a8d0ec8380b1c4ec66204bb03c6cb70291c4a293715b8d94"
BASE_WIRE_BYTES=24742
# General cross-role instructions, not case answers or facts. Keep all previous guards.
REFINEMENT="""\n補充編輯準則：先判斷來源性質及其對讀者的價值，而不是把所有內容當作即時事件。評論、訪談、文化觀察、預告或背景亦可能有獨立資訊價值；有足夠原文支持時可按其性質撰寫、清楚歸因，不需要虛構最新事件或把推測寫成事實。若即使縮窄至可靠且有用的內容仍不值得單篇報道，可以 hold，說明具體原因，不必勉強撰寫。選擇最重要、最能幫助理解的具體事實；原文有關鍵數字、比較基準、時點或來源時，避免把重要資訊壓縮成空泛結論。不要把彼此不同的功能、適用人群、條件、時程或許可合併，也不要從類比推斷實際支援範圍；標題與導語單獨閱讀也必須準確，不可先擴大宣稱再在內文補上限制。原文說法的歸因、程度與不確定性要保留，尤其公司說法、受訪者意見與作者評論；不得把有關聯寫成證實因果。只取有助讀者理解的背景，內容長短由實際資訊決定，不需要將所有細節寫入，也不需要固定小標題或強行分析。"""
REFINEMENT_SHA=p.digest(REFINEMENT.encode())
def freeze(*args):
    cases,prior=u.freeze(*args[:-1]);folder=args[-1]
    require(all(p.blob((folder/k).read_bytes())==v for k,v in PINS30D.items()),"V60.30d pins")
    r=u.verify(folder,cases,prior)
    require(r["run_id"]=="52918804124" and r["head_sha"]=="8d310833983db311bcb51cbcbfaf0d6c3e0916c2" and (folder/"run-id.txt").read_text()==r["run_id"]+"\n","prior identity")
    require(r["replay_status"]=="exact_payload" and r["wire_payload_sha256"]==BASE_WIRE_SHA and r["wire_payload_bytes"]==BASE_WIRE_BYTES and r["diagnostics"]["stage"]=="accepted" and r["model_status"]=="response_reviewed","prior result")
    require({x["id"]:x["draft_status"] for x in r["cases"]}=={"B01":"research_draft_candidate","H01":"editorial_hold","H02":"research_draft_candidate","H03":"research_draft_candidate"},"baseline drafts")
    return cases,prior
def transform(raw):
    require(len(raw)==BASE_WIRE_BYTES and p.digest(raw)==BASE_WIRE_SHA,"exact baseline wire")
    obj=h.unique_json(raw)
    require(p.encoded(obj)==raw and obj["generationConfig"]["responseJsonSchema"]==u.SCHEMA,"baseline canonical")
    part=obj["contents"][0]["parts"][0]
    original=part["text"];prefix=w.PROMPT+"\n"
    require(type(original) is str and original.startswith(prefix),"baseline prompt")
    part["text"]=w.PROMPT+REFINEMENT+"\n"+original[len(prefix):]
    variant=p.encoded(obj);require(len(variant)<=100000,"wire cap")
    part["text"]=original;require(p.encoded(obj)==raw,"prompt only")
    return variant
def prompt_delta():
    a={"contents":[{"parts":[{"text":w.PROMPT+"\n[]"}]}]}
    before=len(p.encoded(a));a["contents"][0]["parts"][0]["text"]=w.PROMPT+REFINEMENT+"\n[]"
    return len(p.encoded(a))-before
def observe(cases,prior,get,request,run,head):
    meta={}
    def refined_request(base_wire):
        variant=transform(base_wire)
        meta.update(refined_wire_sha256=p.digest(variant),refined_wire_bytes=len(variant))
        return request(variant)
    # Existing exact acquisition/base payload/schema/response acceptance unchanged; intercept only provider request.
    r=u.observe(cases,prior,get,refined_request,run,head)
    r.update(version=VERSION,prior_decision_blob=PINS30D["drafts.json"],refinement_sha256=REFINEMENT_SHA,**meta)
    validate(r,cases,prior);return r
def validate(r,cases,prior):
    require(r["version"]==VERSION and r["prior_decision_blob"]==PINS30D["drafts.json"] and r["refinement_sha256"]==REFINEMENT_SHA,"refinement binding")
    extra={"prior_decision_blob","refinement_sha256","refined_wire_sha256","refined_wire_bytes"}
    base={k:v for k,v in r.items() if k not in extra};base["version"]=u.VERSION
    u.validate(base,cases,prior)
    if r["model_calls"]:
        require(r["wire_payload_bytes"]==BASE_WIRE_BYTES and r["wire_payload_sha256"]==BASE_WIRE_SHA,"baseline wire binding")
        require(re.fullmatch("[a-f0-9]{64}",r["refined_wire_sha256"]) and r["refined_wire_sha256"]!=r["wire_payload_sha256"] and r["refined_wire_bytes"]==r["wire_payload_bytes"]+prompt_delta() and r["refined_wire_bytes"]<=100000,"variant binding")
    else:require(not ({"refined_wire_sha256","refined_wire_bytes"}&set(r)),"no variant request")
def summary(r):
    s=u.summary(r);s.update(prior_decision_blob=r["prior_decision_blob"],refinement_sha256=r["refinement_sha256"])
    for k in ("refined_wire_bytes","refined_wire_sha256"):
        if k in r:s[k]=r[k]
    # Counts are diagnostic, not quality scores or publication decisions.
    s["decision_comparison"]={x["id"]:{"baseline":"hold" if x["id"]=="H01" else "draft","refined":x.get("draft",{}).get("decision","unavailable")} for x in r["cases"]}
    return s
def verify(folder,cases,prior):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"drafts.json").read_bytes())
    for n in ("drafts.json","summary.json"):
        b=(folder/n).read_bytes();require(m["files"][n]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases,prior);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser();keys=("plan24","routing24","actual24","actual25","plan26","actual26","actual27","desk","actual28","actual29","actual30","actual30b","actual30c","actual30d")
    for k in keys+("reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");z=q.parse_args()
    cases,prior=freeze(*(getattr(z,k) for k in keys))
    if z.preflight:print("4 sealed originals; exact prior wire plus general editorial instructions, up to 1 Gemini call");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    key=os.environ.get("GEMINI_API_KEY");require(bool(key),"model key")
    os.umask(0o077);r=observe(cases,prior,p.net.fetch,lambda raw:h.provider.call(raw,key),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"drafts.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    z.output.mkdir(mode=0o700)
    for k,b in docs.items():(z.output/k).write_bytes(b)
    verify(z.output,cases,prior);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
