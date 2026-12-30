"""V60.14 matched historical metadata comparison, not event classifier or source approval."""
import argparse, collections, hashlib, json, re, unicodedata
from pathlib import Path
from urllib.parse import urlsplit
import collect_news_v2 as collector
from test_collection_baseline_audit import git_blob

PINS={"manifest.json":"db4cba7887407d8083259df98cf7851b7ed9700c","raw_news.json":"c8eda58b4192461813c61456daca244f27a25592","expanded-snapshot.json":"a831f6d4fed9e9f1ae2b9e4a7d6b0e32f864f7c0","candidate-plan.json":"2d6f3745325878786e4926898357fc6d18f603e0"}
STOP=set("a an the at to of in for and or on by is are was were be has have had it its as from that this with after over about into says say said new latest how why what who more amid will can would could should not".split())
LANES=("exact_normalized_title","strong_lexical_signal","weak_or_no_lexical_signal","insufficient_comparable_tokens")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def checked(root):
    data={n:(root/n).read_bytes() for n in PINS}
    require(all(git_blob(b)==PINS[n] for n,b in data.items()),"archive pin")
    m=json.loads(data["manifest.json"])
    require(m["run_id"]=="50442304207" and m["publication_authorized"] is False,"archive identity")
    for n,b in data.items():
        if n!="manifest.json":require(m["files"][n]=={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()},"member hash")
    return [json.loads(data[n]) for n in ("raw_news.json","expanded-snapshot.json","candidate-plan.json")]
def norm(t):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",t).casefold(),re.UNICODE))
def tokens(t):
    # English lexical retrieval only; do not conclude absence in Chinese/other languages.
    return {x for x in re.findall(r"[a-z0-9]+",norm(t)) if x not in STOP and (len(x)>=3 or x.isdigit())}
def signal(t,u):
    a,b=tokens(t),tokens(u)
    if norm(t) and norm(t)==norm(u):return 1.0,len(a&b),True
    return (len(a&b)/len(a|b) if a and b else 0.0,len(a&b),False)
def compare(baseline,expanded):
    require(baseline["collected_at"]==expanded["collected_at"],"different observation cutoff")
    def group(rows):
        d={collector.url_key(r["url"]):r for r in rows};require(len(d)==len(rows),"duplicate comparable URL");return d
    b,e=group(baseline["articles"]),group(expanded["articles"])
    require(set(b)<=set(e) and all(b[k]==e[k] for k in b),"incumbent changed")
    base=[(k,r) for k,r in sorted(b.items())];out=[]
    for k,r in sorted(e.items()):
        if k in b:continue
        t=r["title"];rank=[]
        for bk,br in base:
            score,shared,exact=signal(t,br["title"])
            if shared or exact:rank.append((score,shared,exact,bk,br))
        rank.sort(key=lambda x:(not x[2],-x[0],-x[1],x[3]))
        top=rank[:3];best=top[0] if top else (0,0,False,None,None)
        lane="exact_normalized_title" if best[2] else "insufficient_comparable_tokens" if len(tokens(t))<3 else "strong_lexical_signal" if best[0]>=.38 and best[1]>=3 else "weak_or_no_lexical_signal"
        out.append(dict(case_id=hashlib.sha256(k.encode()).hexdigest(),publisher=r["source"],collection_label=r["category"],title=t,url=k,normalized_title=norm(t),
            lexical_lane=lane,nearest=[dict(url=bk,publisher=br["source"],title=br["title"],score=round(sc,6),shared=n,exact=ex) for sc,n,ex,bk,br in top]))
    return out
def sample(rows):
    # Predetermined contrasting sample: two high/exact and two weak/insufficient per source,
    # sort by hashed URL within each stratum (not favorable judgment). No fallback filling.
    out=[]
    for source in sorted({r["publisher"] for r in rows}):
        for group,lanes in (("overlap_signal",LANES[:2]),("low_signal",LANES[2:])):
            candidates=sorted((r for r in rows if r["publisher"]==source and r["lexical_lane"] in lanes),key=lambda r:r["case_id"])
            for r in candidates[:2]:out.append(dict(stratum=group,**r))
    return out
def analyze(root):
    b,e,p=checked(root);rows=compare(b,e)
    require(len(b["articles"])==784 and len(e["articles"])==896 and len(rows)==112,"matched cohort census")
    require(p["snapshot_sha256"]==hashlib.sha256((root/"raw_news.json").read_bytes()).hexdigest() and p["expanded_snapshot_sha256"]==hashlib.sha256((root/"expanded-snapshot.json").read_bytes()).hexdigest(),"frozen plan binding")
    require(p["publication_authorized"] is False and p["source_evidence_authorized"] is False,"historical flags")
    selected=sample(rows)
    summary=dict(version="60.14",run_id="50442304207",scope="historical same-batch metadata comparison; lexical signals are review candidates, not verified events or quality",
        baseline_rows=len(b["articles"]),expanded_rows=len(e["articles"]),added_distinct_normalized_urls=len(rows),
        baseline_unchanged=True,added_by_publisher=dict(collections.Counter(r["publisher"] for r in rows)),
        added_by_collection_label=dict(collections.Counter(r["collection_label"] for r in rows)),
        lexical_lanes=dict(collections.Counter(r["lexical_lane"] for r in rows)),
        by_publisher_lanes={s:dict(collections.Counter(r["lexical_lane"] for r in rows if r["publisher"]==s)) for s in sorted({r["publisher"] for r in rows})},
        sample_count=len(selected),sample_ids=[r["case_id"] for r in selected],sample_by_stratum=dict(collections.Counter(r["stratum"] for r in selected)),sample_rule="hash-stable contrast: max two per publisher per stratum; no quotas or coverage estimate",
        baseline_google_redirects_not_resolved=True,cross_language_matching=False,source_requests=0,model_calls=0,source_ready=0,rank_authorized=False,publication_authorized=False,registry_adopted=False)
    return summary,selected
def write(path,obj):
    with path.open("x",encoding="utf8") as f:json.dump(obj,f,sort_keys=True,ensure_ascii=False,indent=2);f.write("\n")
def main():
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--summary",type=Path,required=True);p.add_argument("--private-sample",type=Path,required=True);a=p.parse_args()
    s,r=analyze(a.input);write(a.summary,s);write(a.private_sample,r)
if __name__=="__main__":main()
