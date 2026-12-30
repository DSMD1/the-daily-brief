"""Offline audit of five historically verified V2 ordinary-collection snapshots.
Counts retained rows/collector labels and acquisition routes, not unique events.
No raw source material emitted, no network, no AI, no publication.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

PINS = {
    ".v5851-private": ("51058723821", "b94ecf0be5d1e997f187a10b0a5a7e5326063187"),
    ".v5862-private": ("51071606772", "3a00a2bda59876698952d04c2840ecefca57e9a0"),
    ".v5862b-private": ("51291315319", "1a3afdf565f86ee3307cfceb20be10263f51b180"),
    ".v5865-private": ("51341466899", "0115882ff91ca5faef1985400088af529f37911b"),
    ".v5865b-private": ("51551185572", "34df786d6f40e32da089841ae43684f48ec880a7"),
}
def require(ok, message):
    if not ok:
        raise ValueError(message)
def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
def read_input(folder, run, pin):
    manifest = (folder / "manifest.json").read_bytes()
    require(git_blob(manifest) == pin, "Manifest drift")
    m = json.loads(manifest)
    require(str(m["run_id"]) == run, "Run binding")
    result = []
    for n in ("raw_news.json", "collector.log"):
        b = (folder / n).read_bytes()
        require(m["files"][n] == {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}, "Input drift")
        result.append(b)
    return json.loads(result[0]), result[1].decode()
def audit(folder, run, pin):
    raw, log = read_input(folder, run, pin)
    rows = raw["articles"]
    groups = defaultdict(Counter)
    direct = Counter()
    for row in rows:
        k = row["category"]
        route = "google" if urlsplit(row["url"]).hostname == "news.google.com" else "non_google"
        groups[k]["rows"] += 1
        groups[k][route] += 1
        if route == "non_google":
            direct[row["source"]] += 1
    parsed = re.findall(r"^(.+?) / (.+?): (\d+) articles$", log, re.M)
    logged = defaultdict(Counter)
    for label, source, n in parsed:
        n = int(n)
        logged[label]["rows"] += n
        logged[label]["google" if source == "Google News" else "non_google"] += n
    require(dict(groups) == dict(logged), "URL-route counts do not match collector logs")
    failed = len(re.findall(r"^WARNING ", log, re.M))
    require(len(parsed) + failed == 35, "Feed census")
    return dict(run_id=run, collected_at=raw["collected_at"], rows=len(rows),
                google=sum(v["google"] for v in groups.values()),
                distinct_source_labels=len({r["source"] for r in rows}),
                direct_source_labels=dict(direct), successful_routes=len(parsed), failed_routes=failed,
                google_successful_routes=sum(s == "Google News" for _,s,_ in parsed),
                google_capped_routes=sum(s == "Google News" and int(n)==30 for _,s,n in parsed),
                first_collection_labels={k:dict(v) for k,v in groups.items()})
def run(root):
    summaries = [audit(root / name / "actual", run, pin) for name,(run,pin) in PINS.items()]
    total = defaultdict(Counter)
    for s in summaries:
        for k,v in s["first_collection_labels"].items():
            total[k].update(v)
    return dict(population="historical retained row observations; repeated across runs possible",
                source_calls=0, model_calls=0, publication_authorized=False,
                runs=summaries, total_rows=sum(s["rows"] for s in summaries),
                total_google=sum(s["google"] for s in summaries),
                google_successful_routes=sum(s["google_successful_routes"] for s in summaries),
                google_capped_routes=sum(s["google_capped_routes"] for s in summaries),
                first_collection_labels={k:dict(v) for k,v in total.items()})
if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path("."))
    args=p.parse_args()
    print(json.dumps(run(args.root),ensure_ascii=False,indent=2))
