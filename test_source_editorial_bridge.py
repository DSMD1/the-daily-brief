"""V59.7.3a: bounded, two distinct editorial handoff lanes; no model calls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import test_editorial_intelligence_u2 as u2
import test_source_department_handoff as base
from test_source_portfolio_pilot import write_outputs

VERSION = "59.7.3a"
PINS = {"discovery-private.json":"02998180d947f266157522a2dddb16be97c59864",
        "prospective-selection.json":"232ec2f654357fd791a5f1fa5eee2d36ac2c1e1d",
        "editorial-reference.json":"a977be777bf571dac9e7f7de8ecb005582fe50ce"}
CASES = (("E1","uk_press:1","original_narrative"),("E2","hk_isd_zh:3","factual_reference"))
need = base.require
sha = u2.SHA

def freeze(folder):
    docs = {}
    for name,pin in PINS.items():
        raw = (folder/name).read_bytes()
        need(base.blob(raw)==pin,"Frozen input drift: "+name)
        docs[name] = u2.adapter.contract.strict_json(raw.decode())
    cohort,selection,ref = docs.values()
    need(cohort["version"]=="59.7.2a" and cohort["run_id"]==selection["parent_cohort_run"]=="52476573127"
         and len(cohort["leads"])==91 and selection["parent_cohort_blob"]==PINS["discovery-private.json"],"Cohort drift")
    need(selection["version"]==ref["version"]==VERSION and ref["selection_blob"]==PINS["prospective-selection.json"]
         and not selection["article_body_reviewed"] and not selection["model_authorized"] and not selection["publication_authorized"]
         and not any(ref[k] for k in ("model_authorized","publication_authorized","rank_authorized")),"Authorization drift")
    by={x["candidate_id"]:x for x in cohort["leads"]}
    need(tuple((x["case"],x["candidate_id"],x["lane"]) for x in selection["selection"])==CASES,"Case drift")
    for c in selection["selection"]:
        need(c==dict(by[c["candidate_id"]],case=c["case"],lane=c["lane"]) and not c["original_text_ready"],"Selection mismatch")
        rr=ref[c["case"]]
        need(rr["date"]==c["declared_date_utc"][:10],"Date mismatch")
        need((rr["identity"]["page_url"] if c["case"]=="E1" else rr["url"])==c["link"],"URL mismatch")
    return selection["selection"],ref

def view(case,rows):
    event=case["case"]; sid=event+"-S1"
    return u2.fresh.make_view({"event":event,"title":case["title"],
      "sources":[{"source_id":sid,"publisher":case["family_hint"],"title":case["title"],"published_at":case["declared_date_utc"][:10],"url":case["link"]}],
      "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":row} for i,row in enumerate(rows,1)]})

def make_candidate(v):
    b=u2.adapter.from_original("baseline",u2.adapter.contract.build(v["id"],"D_star",v))
    need(b==u2.adapter.from_original(b.arm,b.original) and len(b.payload)<=12000,"Payload bound")
    return b

def bind_payload(v, candidate_sink=None):
    b=make_candidate(v)
    if candidate_sink is not None: candidate_sink(b)
    return {"payload_sha256":b.payload_sha256,"payload_bytes":len(b.payload),"binding_id":b.binding_id,
            "evidence_units":len(v["evidence"]),"source_units":sum("source_candidate" in x["candidate_roles"] for x in v["evidence"])}

def original(case,ref,raw,headers,candidate_sink=None):
    u2.source.assess({"channel":"uk_press","title":case["title"],"date":ref["date"],"link":case["link"]},raw,headers)
    doc=u2.adapter.contract.strict_json(raw.decode("utf-8-sig"))
    p=u2.Narrative();p.feed(doc["details"]["body"]);p.close()
    rows=p.rows
    need(p.parts is None and len(rows)==ref["paragraphs"] and sum(map(len,rows))==ref["characters"]
         and sha("\n".join(rows).encode())==ref["body_sha256"],"Exact reviewed narrative mismatch")
    need(ref["omit_ordinals"]==[7],"Scope drift")
    selected=[r for i,r in enumerate(rows,1) if i not in ref["omit_ordinals"]]
    v=view(case,selected)
    v["editorial_cautions"] += ["本資料是官方年度回顧，不是獨立查證或單一新發事件。保留地域、期間與已完成／預期／未來目標差異。"]
    v,report=u2.identity.prepare(v,[ref["identity"]])
    need(report["original_body_units"]==12 and report["identity_units"]==2,"Identity contract drift")
    need(report["source_records"][0]["issuer_status"]=="explicit_description" and report["source_records"][0]["genre_status"]=="official_release_label","Identity unresolved")
    return dict(status="original_payload_prepared",reviewed_narrative_sha256=ref["body_sha256"],
                transferred_narrative_sha256=sha("\n".join(selected).encode()),attribution=ref["attribution"],
                identity_units=2,**bind_payload(v,candidate_sink))

def factual(case,ref,candidate_sink=None):
    notes=ref["notes"]
    v=view(case,[x["text"] for x in notes])
    need(len(notes)==5 and all(n["locator"].startswith("pressrelease paragraph") for n in notes),"Desk reference drift")
    for e,n in zip(v["evidence"],notes):
        need(e["unit_id"]==n["id"] and n["role"] in ("core_candidate","detail_candidate","reader_candidate","context_candidate"),"Note identity")
        e["candidate_roles"]=[n["role"]]
        e["qualifications"]=["獨立撰寫的原文事實筆記，非原文引文；官方公告所述；不可視為獨立核實。"]
    v["editorial_cautions"] += ["本路徑只有已審閱的事實筆記，不是原文閱讀。不要補充未提供的原文內容、病情判斷或成效；區別即日措施與未來計劃。"]
    result=bind_payload(v,candidate_sink)
    need(result["source_units"]==0,"Factual route mislabeled original")
    return dict(status="factual_reference_payload_prepared",note_count=len(notes),reference_sha256=sha(u2.adapter.contract.canonical(notes)),
                live_page_revalidated=False,desk_reviewed_exact_page=True,**result)

def observe(cases,ref,get,rid,head):
    reports=[]
    for c in cases:
        r=dict(case=c["case"],lane=c["lane"],target=c["link"],source_requests=0,model_authorized=False)
        try:
            if c["case"]=="E1":
                r["source_requests"]=1
                raw,headers=get(c["link"].replace("www.gov.uk/","www.gov.uk/api/content/"))
                r.update(original(c,ref["E1"],raw,headers))
            else:
                r.update(factual(c,ref["E2"]))
        except base.ERRORS as e:
            r.update(base.failure(e))
        reports.append(r)
    p=dict(version=VERSION,run_id=rid,head_sha=head,parent_run="52476573127",input_pins=PINS,cases=reports,
           page_requests=sum(x["source_requests"] for x in reports),prepared_payloads=sum(x["status"].endswith("_payload_prepared") for x in reports),
           reviewed_cases=8,unreviewed_cases=83,model_calls=0,source_ready_packets=0,raw_body_archived=False,
           raw_payload_archived=False,publication_authorized=False,rank_authorized=False,independent_origins_verified=False)
    return p,project(p)

def project(p):
    return {**p,"cases":[{k:v for k,v in r.items() if k not in ("target",)} for r in p["cases"]]}

def verify_outputs(folder):
    names=("discovery-private.json","discovery-summary.json")
    raws={n:(folder/n).read_bytes() for n in names};p,s=(json.loads(raws[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m==dict(version=VERSION,run_id=p["run_id"],head_sha=p["head_sha"],files={n:dict(bytes=len(b),sha256=sha(b)) for n,b in raws.items()},publication_authorized=False),"Manifest drift")
    need(p["version"]==VERSION and p["parent_run"]=="52476573127" and p["input_pins"]==PINS and s==project(p),"Projection drift")
    need(tuple((r["case"],r["lane"]) for r in p["cases"])==tuple((a,c) for a,b,c in CASES) and [r["source_requests"] for r in p["cases"]]==[1,0] and p["page_requests"]==1,"Lane/budget drift")
    need(p["model_calls"]==p["source_ready_packets"]==0 and not any(p[k] for k in ("publication_authorized","rank_authorized","raw_body_archived","raw_payload_archived","independent_origins_verified")) and all(not x["model_authorized"] for x in p["cases"]),"Authorization drift")
    need(p["prepared_payloads"]==sum(x["status"].endswith("_payload_prepared") for x in p["cases"]),"Payload census")
    for r in p["cases"]:
        if r["status"].endswith("_payload_prepared"):
            need(0<r["payload_bytes"]<=12000 and all(len(r[k])==64 for k in ("payload_sha256","binding_id")),"Payload metadata")
            need((r["evidence_units"],r["source_units"])==((14,12) if r["case"]=="E1" else (5,0)),"Evidence census")
    return p,s

class Tests(unittest.TestCase):
    def test_reference_payload(self):
        c={"case":"E2","title":"Local announcement","family_hint":"HK ISD","link":"https://example.com/a","declared_date_utc":"2026-12-29"}
        r={"notes":[{"id":f"E2-S1-P{i}","role":"detail_candidate","locator":"pressrelease paragraph 1","text":f"Fact {i}"} for i in range(1,6)]}
        result=factual(c,r)
        self.assertEqual((result["source_units"],result["evidence_units"]),(0,5))
        r["notes"][0]["role"]="source_candidate"
        with self.assertRaises(ValueError):factual(c,r)
    def test_original_mismatch(self):
        c={"case":"E1","title":"A","link":"https://www.gov.uk/a"}
        with patch.object(u2.source,"assess",return_value={}):
            with self.assertRaises(ValueError):original(c,{"date":"2026-12-28","paragraphs":1,"characters":1,"body_sha256":"bad"},b'{"details":{"body":"<p>a</p>"}}',{})

def main():
    a=argparse.ArgumentParser();a.add_argument("--self-test",action="store_true");a.add_argument("--input",type=Path);a.add_argument("--verify",type=Path);a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);x=a.parse_args()
    if x.self_test:unittest.main(argv=[__file__]);return
    root=Path(__file__).resolve().parent
    u2.pin_code(root)
    for name,pin in {"test_editorial_intelligence_u2.py":"cd25be6da47ec529d63b18152c5f5d8262770477","test_source_department_handoff.py":"1fbc32692778286885c3247476bdac178e0c78b0"}.items():
        need(base.blob((root/name).read_bytes())==pin,"Dependency drift: "+name)
    if x.verify:verify_outputs(x.verify);return
    cases,ref=freeze(x.input)
    if not x.output and not x.reservation:return
    need(x.output and x.reservation and not x.output.exists(),"Output/reservation required")
    rid,head=u2.source.check_dispatch(os.environ,x.reservation.read_text())
    os.umask(0o077)
    p,s=observe(cases,ref,u2.source.fetch,rid,head)
    write_outputs(x.output,p,s,version=VERSION);verify_outputs(x.output)
    print(json.dumps(s,ensure_ascii=False))
if __name__=="__main__":main()
