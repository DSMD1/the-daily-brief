"""V59.6.7: frozen News Sitemap format hints and pair review candidates.
No network, model, event consolidation, editorial ranking or source authorization.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit, unquote

from test_news_sitemap_discovery import ROUTES, url_ok

VERSION="59.6.7"
PARENT_SHA="94bf71a3cbdc400f9bccfa8b1cc43d18f105e15dc34efb967e33b0e26327b621"
PARENT_RUN="51905865586"
PARENT_HEAD="eb5eb9602814bf57d6f598efaa006dddfd1fd0af"
HOSTS={r[0]:urlsplit(r[2]).netloc for r in ROUTES}
EXPECTED={"euronews":30,"kyiv_independent":10,"times_of_israel":30}
STOP=set("a an the and or for of at in on to from by as is are was were be been has have had its their his her it this that these those with after before during over under about into up out says say said reportedly reports report reported latest news live video update updates blog entry".split())
MIN_SHARED=4
MIN_CONTAINMENT=.50
MIN_JACCARD=.25
MAX_HOURS=24

def require(ok,reason):
    if not ok:raise ValueError(reason)

def load_input(raw):
    require(hashlib.sha256(raw).hexdigest()==PARENT_SHA,"parent hash mismatch")
    d=json.loads(raw)
    require(d["version"]=="59.6.6" and d["run_id"]==PARENT_RUN and d["head_sha"]==PARENT_HEAD,"parent identity mismatch")
    require(d["retained"]==d["distinct_urls"]==len(d["leads"])==70,"parent census mismatch")
    require(not d["publication_authorized"] and not d["selection_performed"],"parent status mismatch")
    require(Counter(r["channel"] for r in d["leads"])==EXPECTED,"parent channel census mismatch")
    require(len({r["link"] for r in d["leads"]})==70,"duplicate exact URL")
    require(len({(r["channel"],r["position"]) for r in d["leads"]})==70,"duplicate candidate ID")
    for r in d["leads"]:
        require(r["channel"] in HOSTS and url_ok(r["link"],"https://"+HOSTS[r["channel"]]),"invalid source URL")
        require(not r["publication_time_verified"] and not r["original_text_ready"],"unexpected readiness")
        require(datetime.fromisoformat(r["declared_date_utc"]).utcoffset() is not None,"unqualified timestamp")
    return d

def candidate_id(row):
    return f'{row["channel"]}:{row["position"]}'

def format_hint(row):
    path=urlsplit(row["link"]).path
    # Publisher-specific path evidence, not universal genre rules.
    if row["channel"]=="euronews" and path.startswith("/video/"):return "video_path_hint"
    if row["channel"]=="times_of_israel" and re.match(r"^/liveblog(?:_|-)",path):return "liveblog_path_hint"
    return "article_shaped_or_unknown"

def slug_terms(link):
    path=urlsplit(link).path.rstrip("/")
    slug=unquote(path.rsplit("/",1)[-1]).casefold()
    # Ignore numeric tokens; dates/casualty figures are not event identity.
    return {w for w in re.findall(r"[a-z]{3,}",slug) if w not in STOP}

def propose(a,b,ta,tb):
    delta=abs((datetime.fromisoformat(a["declared_date_utc"])-datetime.fromisoformat(b["declared_date_utc"])).total_seconds())/3600
    if delta>MAX_HOURS:return None
    shared=len(ta&tb)
    if shared<MIN_SHARED or not ta or not tb:return None
    containment=shared/min(len(ta),len(tb))
    jaccard=shared/len(ta|tb)
    if containment<MIN_CONTAINMENT or jaccard<MIN_JACCARD:return None
    return dict(a=candidate_id(a),b=candidate_id(b),shared_terms=shared,
                containment=round(containment,4),jaccard=round(jaccard,4),
                date_gap_hours=round(delta,3),cross_publisher=a["channel"]!=b["channel"],
                identity="uncertain",review_only=True,merge_authorized=False)

def run(parent):
    leads=parent["leads"]
    candidates=[]
    for row in leads:
        hint=format_hint(row)
        candidates.append(dict(id=candidate_id(row),channel=row["channel"],position=row["position"],
            link=row["link"],declared_date_utc=row["declared_date_utc"],format_hint=hint,
            readiness_lane="ordinary_article_review" if hint=="article_shaped_or_unknown" else "format_specific_review",
            actual_genre_verified=False,publication_time_verified=False,original_text_ready=False,
            editorial_selected=False,excluded=False))
    terms=[slug_terms(r["link"]) for r in leads]
    pairs=[]
    for i,j in combinations(range(len(leads)),2):
        p=propose(leads[i],leads[j],terms[i],terms[j])
        if p:pairs.append(p)
    pairs.sort(key=lambda p:(-p["shared_terms"],-p["jaccard"],p["a"],p["b"]))
    # Pairwise hints are not transitive clusters. Every source remains distinct.
    counts=Counter(r["format_hint"] for r in candidates)
    channels={ch:dict(Counter(r["format_hint"] for r in candidates if r["channel"]==ch)) for ch in EXPECTED}
    summary=dict(version=VERSION,parent_run=PARENT_RUN,parent_head=PARENT_HEAD,parent_sha256=PARENT_SHA,
        candidates=len(candidates),format_hints=dict(counts),format_by_channel=channels,
        pairs_screened=len(leads)*(len(leads)-1)//2,review_pairs=len(pairs),
        cross_publisher_review_pairs=sum(p["cross_publisher"] for p in pairs),
        thresholds=dict(min_shared=MIN_SHARED,min_containment=MIN_CONTAINMENT,min_jaccard=MIN_JACCARD,max_hours=MAX_HOURS),
        pair_evidence="English URL slug lexical overlap only; publication dates declared only",
        unflagged_pairs_are_different_events=False,confirmed_events=0,merged_candidates=0,discarded_candidates=0,
        publisher_page_requests=0,model_calls=0,source_ready_packets=0,editorial_selection_performed=False,
        independent_origins_verified=False,publication_authorized=False)
    return {**summary,"candidate_rows":candidates,"pair_rows":pairs},summary

class Tests(unittest.TestCase):
    def row(self,ch,path,pos=1,day="2026-12-26T05:00:00+00:00"):
        return dict(channel=ch,position=pos,link="https://"+HOSTS[ch]+path,declared_date_utc=day)
    def pair(self,a,b):return propose(a,b,slug_terms(a["link"]),slug_terms(b["link"]))
    def test_video_hint(self):
        self.assertEqual(format_hint(self.row("euronews","/video/2026/12/26/sample")),"video_path_hint")
        self.assertEqual(format_hint(self.row("kyiv_independent","/video/sample/")),"article_shaped_or_unknown")
    def test_liveblog_hint(self):
        for path in ("/liveblog_entry/abc/","/liveblog-december-26-2026/"):
            self.assertEqual(format_hint(self.row("times_of_israel",path)),"liveblog_path_hint")
        self.assertEqual(format_hint(self.row("times_of_israel","/report-on-liveblogging/")),"article_shaped_or_unknown")
    def test_pair_review_not_merge(self):
        a=self.row("euronews","/2026/12/26/port-authority-reopens-bridge-after-storm")
        b=self.row("kyiv_independent","/storm-port-bridge-authority-reopens/")
        p=self.pair(a,b);self.assertIsNotNone(p);self.assertEqual(p["identity"],"uncertain");self.assertFalse(p["merge_authorized"])
    def test_topic_alone(self):
        a=self.row("euronews","/climate-scientists-warn-about-rising-temperatures")
        b=self.row("kyiv_independent","/climate-election-candidates-debate-economic-policy")
        self.assertIsNone(self.pair(a,b))
    def test_common_numbers_not_identity(self):
        a=self.row("euronews","/the-report-says-123-2026")
        b=self.row("kyiv_independent","/report-says-123-2026")
        self.assertIsNone(self.pair(a,b))
    def test_same_publisher_pair_not_removed(self):
        a=self.row("times_of_israel","/harbour-closure-ferry-service-weather",1)
        b=self.row("times_of_israel","/liveblog_entry/harbour-closure-ferry-service-weather",2)
        p=self.pair(a,b);self.assertIsNotNone(p);self.assertFalse(p["cross_publisher"])
    def test_distant_date(self):
        a=self.row("euronews","/port-bridge-authority-reopens-storm")
        b=self.row("kyiv_independent","/port-bridge-authority-reopens-storm",day="2026-12-24T05:00:00+00:00")
        self.assertIsNone(self.pair(a,b))
    def test_no_discard_no_transitive(self):
        rows=[self.row("euronews","/video/2026/12/26/harbour-closure-ferry-service-weather",1),
              self.row("kyiv_independent","/harbour-closure-ferry-service-weather/",2),
              self.row("times_of_israel","/liveblog_entry/harbour-closure-ferry-service-weather/",3)]
        p,s=run({"leads":rows});self.assertEqual(s["candidates"],3);self.assertEqual(len(p["pair_rows"]),3)
        self.assertEqual(s["confirmed_events"],0);self.assertEqual(s["discarded_candidates"],0)
        self.assertTrue(all(not x["editorial_selected"] for x in p["candidate_rows"]))
        self.assertEqual(s,{k:v for k,v in p.items() if k not in ("candidate_rows","pair_rows")})
    def test_parent_drift(self):
        with self.assertRaises(ValueError):load_input(b"{}")

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--input",type=Path);p.add_argument("--output",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    if not a.input or not a.output:p.error("input/output required")
    os.umask(0o077)
    parent=load_input(a.input.read_bytes());private,summary=run(parent)
    a.output.mkdir(mode=0o700,exist_ok=False)
    files={}
    for name,data in (("candidate-private.json",private),("candidate-summary.json",summary)):
        raw=(json.dumps(data,sort_keys=True,ensure_ascii=False,indent=2)+"\n").encode()
        (a.output/name).write_bytes(raw);files[name]={"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
    (a.output/"manifest.json").write_text(json.dumps(dict(version=VERSION,parent_sha256=PARENT_SHA,files=files,publication_authorized=False),sort_keys=True,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False))

if __name__=="__main__":main()
