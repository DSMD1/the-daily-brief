"""V60.26 prospective same-response holdout, no production grants."""
import argparse,collections,json,os,re
from pathlib import Path
from urllib.parse import urlsplit,urljoin
from urllib.error import HTTPError,URLError
import test_editorial_identity_recovery as prev
p=prev.p
VERSION="60.26"
PIN="3f66e630f76ea6369c70b2fc6804b6a1547d5d27"
PARENT="52879157844"
PARENT_PINS={"summary.json":"aaf54ebc90b23dc8eada49764094b7cd90caf624","review.json":"0d1b7d9a18e27f9e287c17bd11009fab612e5349","manifest.json":"b1a0e39e522124f84b4f61e6162829b51b96c421","run-id.txt":"f16dd4096080f373374c05f17eee9c6e888ab772"}
ROUTES=("defector","hypebeast_fashion","techcrunch","thekmeal_hiphop")
HOSTS=("defector.com","hypebeast.com","techcrunch.com","thekmeal.com")
IDS=("H01","H02","H03","H04")
require=p.require

def freeze(plan,parent,old_plan,routing,old_actual):
    require(all(p.blob((parent/k).read_bytes())==v for k,v in PARENT_PINS.items()),"parent pins")
    original=prev.freeze(old_plan,routing,old_actual)
    actual=prev.verify(parent,original)
    require(actual["run_id"]==PARENT and actual["head_sha"]=="4474df4985ec0ab3d8a85374cdabd6f63ca21eb2" and (parent/"run-id.txt").read_text()==PARENT+"\n","parent")
    require(all(x["candidate_status"]=="evidence_review_candidate" and x["prior_status"]=="held" for x in actual["cases"]),"parent contrast")
    raw=plan.read_bytes();require(p.blob(raw)==PIN,"plan pin");d=json.loads(raw);cases=d["cases"]
    require(d["version"]==VERSION and d["parent_run"]==PARENT and tuple(x["id"] for x in cases)==IDS,"cohort")
    previous={x["url"] for x in p.load_plan(old_plan,routing)}
    for c,route,host in zip(cases,ROUTES,HOSTS):
        u=urlsplit(c["url"])
        require(c["route"]==route and u.scheme=="https" and u.netloc==host and u.path not in ("","/") and not u.query and not u.fragment and c["url"] not in previous,"target")
        require(c["title"] and len(c["anchors"])==2 and all(2<=a["words"]<=12 and re.fullmatch("[a-f0-9]{64}",a["sha256"]) for a in c["anchors"].values()),"anchors")
    return cases

def anchor_positions(pars,anchors):
    out={k:[] for k in anchors}
    for i,para in enumerate(pars):
        tokens=re.findall(r"\w+",para.casefold())
        for k,a in anchors.items():
            n=a["words"]
            if any(p.digest(" ".join(tokens[j:j+n]).encode())==a["sha256"] for j in range(len(tokens)-n+1)):
                out[k].append(i+1)
    return out

def inspect(c,raw):
    # V60.25 identifier E7 enabled the exact Hypebeast header exception. Map
    # only the same route to that switch; no change to its structural gates.
    r=prev.inspect(dict(c,id="E7") if c["route"]=="hypebeast_fashion" else c,raw)
    if r["candidate_status"]=="evidence_review_candidate":
        page=p.old.Page(c["route"]);page.feed(p.net.decode(raw));page.close()
        zones=[z for z,rows in page.pars.items() if rows]
        top=[z for z in zones if page.zones[z]==max(page.zones[x] for x in zones)]
        require(len(top)==1,"body zone")
        pars=page.pars[top[0]]
        require(p.digest("\n".join(pars).encode())==r["body_sha256"],"anchor body binding")
        r["anchor_positions"]=anchor_positions(pars,c["anchors"])
        r["anchor_status"]="both_observed" if all(r["anchor_positions"].values()) else "partial_or_missing"
    return r

def observe(cases,get,run,head):
    rows=[]
    for c in cases:
        r=dict(id=c["id"],target_sha256=p.digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",candidate_status="held",candidate_reason="unknown",**p.FLAGS)
        try:
            allowed=p.net.robot_policy(get(urljoin(c["url"],"/robots.txt")),c["url"],False)
            r["robots_status"]="allowed" if allowed else "disallowed"
            if allowed:r["page_requests"]=1;r.update(inspect(c,get(c["url"])))
            else:r["candidate_reason"]="robots_disallowed"
        except HTTPError as e:r.update(candidate_reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):r["candidate_reason"]="network_failure"
        except (p.net.Hold,ValueError,UnicodeError,RecursionError):r["candidate_reason"]="scope_or_parse_unconfirmed"
        rows.append(r)
    result=dict(version=VERSION,run_id=run,head_sha=head,parent_run=PARENT,plan_blob=PIN,cases=rows,
                robots_requests=len(rows),page_requests=sum(x["page_requests"] for x in rows),model_calls=0,media_requests=0,raw_body_archived=False)
    validate(result,cases);return result

def validate(r,cases):
    require(r["version"]==VERSION and r["parent_run"]==PARENT and r["plan_blob"]==PIN and tuple(x["id"] for x in r["cases"])==IDS,"scope")
    require(r["robots_requests"]==4 and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=4 and r["model_calls"]==r["media_requests"]==0 and r["raw_body_archived"] is False,"budget")
    # Reuse V60.25 row validator by projecting each pair to its original shape.
    for x,c in zip(r["cases"],cases):
        require(x["id"]==c["id"] and x["target_sha256"]==p.digest(c["url"].encode()),"identity")
        y={k:v for k,v in x.items() if k not in ("anchor_positions","anchor_status")}
        cid="E7" if c["route"]=="hypebeast_fashion" else "B02"
        other="B02" if cid=="E7" else "E7"
        z=dict(id=other,target_sha256=y["target_sha256"],robots_requests=1,page_requests=0,robots_status="unconfirmed",candidate_status="held",candidate_reason="dummy_validation_only",**p.FLAGS)
        pair=[dict(y,id=cid),z] if cid=="B02" else [z,dict(y,id=cid)]
        prev.validate(dict(version=prev.VERSION,parent_run=prev.RUN,plan_blob=p.PLAN_PIN,cases=pair,robots_requests=2,page_requests=y["page_requests"],model_calls=0,media_requests=0,raw_body_archived=False),[dict(c,id=i) for i in prev.IDS])
        if x["candidate_status"]=="evidence_review_candidate":
            a=x["anchor_positions"]
            require(set(a)==set(c["anchors"]) and all(v==sorted(set(v)) and all(type(i)==int and 1<=i<=x["body_paragraphs"] for i in v) for v in a.values()),"anchor positions")
            require(x["anchor_status"]==("both_observed" if all(a.values()) else "partial_or_missing"),"anchor status")
        else:require("anchor_positions" not in x and "anchor_status" not in x,"held anchor")
def summary(r):
    return dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],parent_run=PARENT,plan_blob=PIN,
        robots_requests=4,page_requests=r["page_requests"],model_calls=0,media_requests=0,
        prior_statuses=dict(collections.Counter(x.get("prior_status","not_assessed") for x in r["cases"])),
        candidate_statuses=dict(collections.Counter(x["candidate_status"] for x in r["cases"])),
        anchor_statuses=dict(collections.Counter(x.get("anchor_status","not_assessed") for x in r["cases"])),
        source_ready_packets=0,writer_grants=0,publication_grants=0,raw_body_archived=False)
def verify(folder,cases):
    m=json.loads((folder/"manifest.json").read_bytes());r=json.loads((folder/"review.json").read_bytes())
    for name in ("review.json","summary.json"):
        b=(folder/name).read_bytes();require(m["files"][name]=={"bytes":len(b),"sha256":p.digest(b)},"manifest")
    validate(r,cases)
    require(m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding")
    return r
def main():
    q=argparse.ArgumentParser()
    for k in ("plan","parent","old-plan","routing","old-actual","reservation","output"):q.add_argument("--"+k,type=Path)
    q.add_argument("--preflight",action="store_true");a=q.parse_args()
    cases=freeze(a.plan,a.parent,a.old_plan,a.routing,a.old_actual)
    if a.preflight:print("4 sealed holdout cases, max 4 robots + 4 original pages");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and a.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not a.output.exists(),"dispatch")
    os.umask(0o077);r=observe(cases,p.net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    docs={"review.json":p.encoded(r),"summary.json":p.encoded(summary(r))}
    docs["manifest.json"]=p.encoded(dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={k:{"bytes":len(v),"sha256":p.digest(v)} for k,v in docs.items()}))
    a.output.mkdir(mode=0o700)
    for k,b in docs.items():(a.output/k).write_bytes(b)
    verify(a.output,cases);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
