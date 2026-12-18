"""V58.4.4 zero-Gemini diagnostic collection focused on direct multi-source candidates."""
import argparse
import json
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
import test_writer_direct_source_fresh as old
import test_writer_fresh_acquisition as acquisition
import test_source_locator as locator
import extract_article as ex

VERSION="58.4.4"
AFTER=datetime.fromisoformat("2026-12-18T12:23:16.101181+00:00")
MAX_GROUPS=12
PER_GROUP=3
MIN_SHARED=2
MIN_SCORE=.25
MAX_HOURS=24
PREVIOUS_PINS={"candidate-plan.json":"d882828881705222acfe72c86304b6b360508e17437b69f810fb66f114187818",
               "fresh-acquisition.json":"82e71aa13c47467cad6afc5c38f0284bdc4817156f341e3c4db0c2e1c3c24076"}
STOP=set("a an the of in on to for and or at is are was were be been being as by from with this that it its has have had says say said how why what when news latest live after before over into new more amid".split())
need,sha=old.need,old.sha
POLICY="Diagnostic direct-only distinct-publisher and outlet-domain title retrieval: >=2 shared non-stopword tokens and Jaccard >=0.25, publication distance <=24h; pair order descending score/shared count then URL SHA; no repeated URL, third member must match both; max12 groups/max3 members, no singleton fill, no replacement. Retrieval hints not event identity or independent origin."

def words(title):
    return ex.tokens(title)-STOP

def outlet(url):
    host=urlsplit(url).hostname or ""
    d=next((d for d in sorted(ex.DOMAINS,key=len,reverse=True) if host==d or host.endswith("."+d)),"")
    return "bbc" if d in ("bbc.com","bbc.co.uk") else d

def match(a,b):
    if locator.same_publisher(a["source"],b["source"]) or a["url"]==b["url"] or outlet(a["url"])==outlet(b["url"]):return None
    delta=abs((datetime.fromisoformat(a["published_at"])-datetime.fromisoformat(b["published_at"])).total_seconds())/3600
    if delta>MAX_HOURS:return None
    x,y=words(a["title"]),words(b["title"]);common=len(x&y)
    score=common/len(x|y) if x|y else 0
    return (score,common) if common>=MIN_SHARED and score>=MIN_SCORE else None

def select(snapshot,history):
    rows=old.validate_snapshot(snapshot)
    need(datetime.fromisoformat(snapshot["collected_at"])>AFTER,"Snapshot must postdate V58.4.2")
    direct=[a for a in rows if old.direct(a)]
    prior=[a for a in direct if acquisition.overlap(a,"",None,history)]
    prior_urls={a["url"] for a in prior}
    pool=sorted((a for a in direct if a["url"] not in prior_urls),key=old.key)
    pairs=[]
    for i,a in enumerate(pool):
        for b in pool[i+1:]:
            m=match(a,b)
            if m:pairs.append((-m[0],-m[1],old.key(a),old.key(b),a,b))
    pairs.sort(key=lambda p:p[:4])
    groups=[];used=set()
    for neg,shared,_,_,a,b in pairs:
        if len(groups)>=MAX_GROUPS:break
        if a["url"] in used or b["url"] in used:continue
        members=[a,b]
        options=[]
        for c in pool:
            if c["url"] in used or c["url"] in (a["url"],b["url"]):continue
            ma,mb=match(a,c),match(b,c)
            if ma and mb:options.append((-min(ma[0],mb[0]),-min(ma[1],mb[1]),old.key(c),c))
        if options:members.append(min(options,key=lambda p:p[:3])[3])
        gid=f"M{len(groups)+1:02d}"
        groups.append({"group_id":gid,"sampling_stratum":"direct_multi_hint","event_identity_reviewed":False,
                       "members":[{"candidate_id":f"{gid}-S{i}","article":c,"role":"anchor" if i==1 else "retrieval_candidate",
                                   "title_similarity":None if i==1 else match(a,c)[0]} for i,c in enumerate(members,1)]})
        used.update(c["url"] for c in members)
    return groups,{"direct_pool":len(direct),"prior_exact_metadata_excluded":len(prior),"eligible_direct_pool":len(pool),
                   "lexical_pair_count":len(pairs),"group_count":len(groups)}

def prior_index(history_path,previous):
    history=old.old_index(history_path)
    files={}
    for name,pin in PREVIOUS_PINS.items():
        raw=(Path(previous)/name).read_bytes();need(sha(raw)==pin,"Previous archive pin mismatch")
        files[name]=json.loads(raw)
    plan,acq=(files[k] for k in PREVIOUS_PINS)
    need(plan["snapshot_sha256"]==acq["snapshot_sha256"] and acq["metrics"]["acquisition_complete"] is True,"Prior acquisition identity")
    members=[m for g in plan["groups"] for m in g["members"]]
    need(len(members)==len(acq["rows"])==28,"Prior census")
    rows={r["candidate_id"]:r for r in acq["rows"]}
    need(all(rows[m["candidate_id"]]["article"]==m["article"] for m in members),"Prior metadata drift")
    for r in acq["rows"]:
        for u in sorted({u for u in (r["original_url"],r["resolved_url"],r["attempted_url"]) if u}):
            history.append({"event":r["group_id"],"url":u,"title":r["article"]["title"],"body_sha256":r["text_sha256"]})
    return history

def summary(plan,rows,calls,complete):
    s=old.public(plan,rows,calls,complete)
    s["version"]=VERSION;s["selection_metrics"]=plan["selection_metrics"]
    s["groups_with_two_retrieved_noncap_bodies"]=sum(sum(r["group_id"]==g["group_id"] and r["status"]=="article" and not r["possible_truncation_hold"] for r in rows)>=2 for g in plan["groups"])
    s["same_event_or_independent_origin_verified"]=False
    return s

def run(args):
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    history=prior_index(args.history,args.previous)
    raw,snapshot,meta=old.collect_frozen(out)
    groups,metrics=select(snapshot,history)
    plan={"version":VERSION,"snapshot_sha256":sha(raw),**meta,"sampling_policy":POLICY,"selection_metrics":metrics,
          "historical_overlap_scope":"nine V58.2.31c entries and 28 V58.4.2 frozen candidates including resolved links/body hashes; not all prior stories",
          "groups":groups,"event_identity_reviewed":False,"source_evidence_authorized":False,"publication_authorized":False}
    old.write_json(out/"candidate-plan.json",plan)
    def save(rows,calls,complete):
        s=summary(plan,rows,calls,complete)
        old.write_json(out/"fresh-acquisition.json",{"version":VERSION,"snapshot_sha256":plan["snapshot_sha256"],"candidate_plan_sha256":sha((out/"candidate-plan.json").read_bytes()),"rows":rows,"metrics":s})
        old.write_json(out/"fresh-summary.json",s)
    budget=acquisition.Budget()
    old.acquire_plan(groups,[a for a in snapshot["articles"] if old.direct(a)],history,budget,save)
    print((out/"fresh-summary.json").read_text())

class Tests(unittest.TestCase):
    def snapshot(self):
        def a(i,source,title):
            return {"category":"world","source":source,"title":title,"url":f"https://{['bbc.co.uk','channelnewsasia.com','reuters.com','apnews.com','npr.org'][i-1]}/news/{i}","published_at":"2026-12-18T13:00:00+00:00","summary":""}
        return {"collected_at":"2026-12-18T14:00:00+00:00","articles":[a(1,"BBC","Harbor bridge opens Monday"),a(2,"CNA","Harbor bridge opens for traffic"),a(3,"Reuters","Harbor bridge opens after delays"),a(4,"AP","Harbor music festival"),a(5,"NPR","Unrelated art exhibition")]}
    def test_direct_groups(self):
        g,m=select(self.snapshot(),[]);self.assertEqual(len(g),1);self.assertEqual(len(g[0]["members"]),3);self.assertEqual(m["lexical_pair_count"],3)
    def test_deterministic(self):
        d=self.snapshot();a=select(d,[]);d["articles"].reverse();self.assertEqual(a,select(d,[]))
    def test_prior_exact_excluded(self):
        d=self.snapshot();a=d["articles"][0];g,m=select(d,[{"event":"old","url":a["url"],"title":"","body_sha256":None}])
        self.assertEqual(m["prior_exact_metadata_excluded"],1);self.assertEqual(len(g[0]["members"]),2)
    def test_no_singleton_or_google_fill(self):
        d=self.snapshot()
        for a in d["articles"][1:]:a["url"]="https://news.google.com/rss/articles/"+a["url"].split("/")[-1]
        self.assertEqual(select(d,[])[0],[])
    def test_old_snapshot_rejected(self):
        d=self.snapshot();d["collected_at"]="2026-12-18T12:00:00+00:00"
        with self.assertRaises(ValueError):select(d,[])
    def test_shared_generic_rejected(self):
        a,b=self.snapshot()["articles"][:2];a["title"]="The new latest politics";b["title"]="The new latest football"
        self.assertIsNone(match(a,b))
    def test_time_and_alias(self):
        a,b=self.snapshot()["articles"][:2];b["published_at"]="2026-12-17T12:00:00+00:00"
        self.assertIsNone(match(a,b))
        b["published_at"]=a["published_at"];b["source"]=a["source"];self.assertIsNone(match(a,b))
    def test_same_outlet_rejected(self):
        a,b=self.snapshot()["articles"][:2];b["url"]="https://bbc.com/news/2"
        self.assertIsNone(match(a,b))
    def test_public_no_source_authority(self):
        g,m=select(self.snapshot(),[]);plan={"groups":g,"selection_metrics":m,"snapshot_sha256":"x","collected_at":"x","snapshot_count":5,"feed_attempts":1,"failed_feeds":0}
        s=summary(plan,[],0,False);self.assertNotIn("Harbor",json.dumps(s));self.assertFalse(s["same_event_or_independent_origin_verified"])
    def test_budget_preserves_candidates(self):
        g,_=select(self.snapshot(),[]);b=acquisition.Budget();b.calls=old.HTTP_LIMIT
        rows=old.acquire_plan(g,[],[],b,lambda *a:None,lambda *a:self.fail("network"))
        self.assertEqual(len(rows),3);self.assertTrue(all(r["status"]=="network_budget_exhausted" for r in rows))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--history");p.add_argument("--previous");p.add_argument("--output");args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        try:run(args)
        except Exception as e:print("Multisource acquisition failed:",type(e).__name__,flush=True);raise SystemExit(1)
