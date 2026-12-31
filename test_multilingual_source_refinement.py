"""V60.34a, isolated same-response refinements, no model or publishing path."""
import argparse,json,os,re
from pathlib import Path
from collections import defaultdict
from urllib.error import HTTPError,URLError
from urllib.parse import urljoin
import test_multilingual_source_qualification as old

VERSION="60.34a"
PARENT_PIN="1d9f53a249915b7e4279e2d81d97fa32f78b0639"
PARENT_RUN="52939006228"
PARENT_HEAD="e140b275954de40f3260215f1e50151053adc252"
FINGERPRINT_FIELDS=("body_sha256","paragraph_fingerprints","paragraphs","characters")
IDS=old.IDS
net,require,encoded,digest,blob=old.net,old.require,old.encoded,old.digest,old.blob
def freeze(plan,review):
    p=old.freeze(plan);raw=review.read_bytes();require(blob(raw)==PARENT_PIN,"parent review pin")
    r=json.loads(raw);old.validate(r,p)
    require(r["run_id"]==PARENT_RUN and r["head_sha"]==PARENT_HEAD and r["model_calls"]==0 and all(x["status"]=="held" for x in r["cases"]),"parent lineage")
    require(r["cases"][0]["stage"]=="robots" and r["cases"][0]["http_status"]==404 and r["cases"][1]["inspection"]["headline"]=="conflict" and r["cases"][2]["inspection"]["declared_language"]=="conflict","parent contrasts")
    require(r["cases"][1]["inspection"]["body"]==r["cases"][2]["inspection"]["body"]=="scoped_candidate","parent body")
    return p,r

class StructurePage(old.Page):
    """Same parser with ordered heading/paragraph evidence, never fetch links/media."""
    def __init__(self):
        super().__init__();self.blocks=defaultdict(list);self.zone_roots={};self.zone_langs=defaultdict(list)
    def handle_starttag(self,tag,attrs):
        n=len(self.zones);super().handle_starttag(tag,attrs);a=dict(attrs)
        if tag in old.VOID or not self.stack:return
        x=self.stack[-1]
        if x["tag"]!=tag or x["hidden"] or x["zone"] is None:return
        z=x["zone"]
        if len(self.zones)>n:self.zone_roots[z]=(tag,set((a.get("class") or "").split()))
        for k in ("lang","xml:lang"):
            if k in a:self.zone_langs[z].append(a[k] or "")
        if tag in ("h2","h3","h4","h5") and not any(v["tag"]=="header" for v in self.stack):x["capture"]=[]
    def handle_endtag(self,tag):
        if tag in ("p","h1","h2","h3","h4","h5","h6"):
            for x in reversed(self.stack):
                if x["tag"]==tag:
                    if x["zone"] is not None and x["capture"] is not None and not x["hidden"]:
                        t=old.norm("".join(x["capture"]))
                        if t:self.blocks[x["zone"]].append((tag,t))
                    break
        super().handle_endtag(tag)
def bound(p,c):
    return [x for doc in p.ld for x in old.nodes(doc) if set(x.get("@type",[]) if isinstance(x.get("@type"),list) else [x.get("@type")])&old.TYPES and c["url"] in [old.ref(x.get(k)) for k in ("url","@id","mainEntityOfPage")]]
def exact(c,t):
    t=old.norm(t);title=old.norm(c["title"])
    return t==title or any(t==title+sep+brand for brand in c["publisher_names"] for sep in (" | "," - "))
def korean(v):return isinstance(v,str) and bool(re.fullmatch(r"ko(?:-[a-zA-Z]{2})?",v,re.I))
def best_zone(p):
    zones=[z for z,pars in p.pars.items() if pars]
    best=[z for z in zones if p.zones[z]==max(p.zones[k] for k in zones)]
    return best[0] if len(best)==1 else None
def parent_match(v,prior):
    before=prior.get("inspection",{})
    if v.get("body")!="scoped_candidate" or before.get("body")!="scoped_candidate":return "unavailable"
    return "same" if all(v.get(k)==before.get(k) for k in FINGERPRINT_FIELDS) else "changed"
def ranked_structure(c,p,v):
    out=dict(status="held",reason="no_matching_list_zone",rank_count=0)
    z=best_zone(p)
    if z is None or p.malformed or p.zone_roots.get(z,(None,set()))[0]!="section" or not {"zn-post__content","gh-content"}<=p.zone_roots[z][1]:return out
    if v.get("body")!="scoped_candidate":return dict(out,reason="body_held")
    blocks=p.blocks[z];pars=[t for tag,t in blocks if tag=="p"]
    if len(pars)!=v["paragraphs"] or digest("\n".join(pars).encode())!=v["body_sha256"] or [digest(t.encode()) for t in pars]!=v["paragraph_fingerprints"]:return dict(out,reason="paragraph_binding_changed")
    ranks=[];groups=[];intro=[];ordered=[];idx=0;active=None
    for tag,t in blocks:
        if tag=="p":
            idx+=1
            if active is None:intro.append(idx)
            else:active["paragraphs"].append(idx)
            ordered.append(dict(kind="paragraph",index=idx,sha256=digest(t.encode())))
        elif tag=="h1":
            m=re.fullmatch(r"(\d{1,2})\s+(.+)",t)
            if not m or not m.group(2).strip():return dict(out,reason="invalid_rank_heading")
            rank=int(m.group(1));ranks.append(rank);active=dict(rank=rank,heading_sha256=digest(t.encode()),paragraphs=[]);groups.append(active)
            ordered.append(dict(kind="heading",rank=rank,sha256=active["heading_sha256"]))
        else:return dict(out,reason="unclassified_heading")
    out["rank_count"]=len(ranks)
    if ranks!=list(range(20,0,-1)) or any(not g["paragraphs"] for g in groups):return dict(out,reason="rank_sequence_or_association_held")
    return dict(status="structured_candidate",reason=None,rank_count=20,intro_paragraphs=intro,groups=groups,sequence_sha256=digest(encoded(ordered)))
def inspect(c,raw,prior):
    v=old.inspect(c,raw);p=StructurePage();p.feed(net.decode(raw));p.close();a=bound(p,c)
    z=best_zone(p);title=old.norm(c["title"])
    headline="unchanged";language="unchanged";structure=dict(status="not_required",reason=None,rank_count=0)
    common=v["access"]=="no_restriction_observed" and v["canonical"]==v["publisher"]==v["publication"]=="matched" and v["body"]=="scoped_candidate"
    if c["id"]=="K02" and common and v["headline"]=="conflict" and v["declared_language"]=="matched":
        # The fresh browser observed precisely R&amp;B in a bound JSON-LD headline.
        # Normalize only that exact literal entity on this case, not arbitrary HTML.
        og=p.meta["og:title"];met=p.meta["headline"];schema=[x["headline"] for x in a if isinstance(x.get("headline"),str)]
        bad=[x for x in schema if not exact(c,x)]
        if p.headings["h1"]==[title] and og and all(exact(c,t) for t in og+met) and bad and all("R&amp;B" in t and t.count("R&amp;B")==1 and exact(c,t.replace("R&amp;B","R&B")) for t in bad):
            headline="schema_amp_entity_candidate"
    if c["id"]=="K03":
        structure=ranked_structure(c,p,v) if v["access"]=="no_restriction_observed" else dict(status="held",reason="access_held",rank_count=0)
        if common and v["headline"]=="matched" and v["declared_language"]=="conflict" and p.lang==["kr"] and not any("inLanguage" in x for x in a) and not p.meta["og:locale"] and not p.meta["content-language"] and z is not None and all(korean(t) for vals in p.zone_langs.values() for t in vals) and v["hangul_per_mille"]>=800 and len([ch for ch in title if "\uac00"<=ch<="\ud7a3"])>=4 and structure["status"]=="structured_candidate":
            language="template_kr_discrepancy_candidate"
    ok=common and (v["headline"]=="matched" or headline=="schema_amp_entity_candidate") and (v["declared_language"]=="matched" or language=="template_kr_discrepancy_candidate") and structure["status"] in ("not_required","structured_candidate")
    return dict(prior_rule_inspection=v,parent_paragraph_binding=parent_match(v,prior),headline_resolution=headline,language_resolution=language,structure=structure,status="qualification_candidate" if ok else "held")

def observe(plan,parent,get,run,head):
    results=[]
    for c,before in zip(plan["cases"],parent["cases"]):
        u=urljoin(c["url"],"/robots.txt")
        x=dict(id=c["id"],source_ref=digest(c["url"].encode()),robots_requests=1,page_requests=0,robots_status="unconfirmed",stage="robots",reason="guard_or_parse_hold",status="held")
        try:
            try:
                raw=get(u)
                allowed=old.robots(raw,c["url"]);x["robots_status"]="allowed" if allowed else "disallowed"
            except HTTPError as e:
                # Explicit exact-endpoint 404 only for the one predeclared IZM case.
                headers=e.headers or {}
                if c["id"]!="K01" or e.code!=404 or e.geturl()!=u or old.DIRECTIVE.search(headers.get("X-Robots-Tag","")):raise
                allowed=True;x["robots_status"]="unavailable_404";x["robots_http_status"]=404
            if not allowed:x["reason"]="robots_disallowed"
            else:
                x.update(stage="page",page_requests=1);raw=get(c["url"]);i=inspect(c,raw,before)
                x.update(stage="inspection",reason="observed",inspection=i,status=i["status"])
        except HTTPError as e:x.update(reason="http_error",http_status=e.code)
        except (URLError,OSError,TimeoutError):x["reason"]="network_failure"
        except (ValueError,net.Hold,TypeError,KeyError,AttributeError,RecursionError):x["reason"]="guard_or_parse_hold"
        results.append(x)
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=old.PLAN_PIN,parent_review_blob=PARENT_PIN,parent_run=PARENT_RUN,cases=results,robots_requests=3,page_requests=sum(x["page_requests"] for x in results),model_calls=0,media_requests=0,raw_body_archived=False,writer_authorized=False,publication_authorized=False)
    validate(r,plan,parent);return r
def verify_structure(s,v,i):
    require(s["status"] in ("not_required","held","structured_candidate") and type(s["rank_count"]) is int and s["rank_count"]>=0,"structure")
    if i!="K03":require(s==dict(status="not_required",reason=None,rank_count=0),"not a ranked case");return
    if s["status"]=="held":
        require(set(s)=={"status","reason","rank_count"} and s["reason"] in ("no_matching_list_zone","body_held","paragraph_binding_changed","invalid_rank_heading","unclassified_heading","rank_sequence_or_association_held","access_held"),"held structure");return
    require(s["status"]=="structured_candidate" and set(s)=={"status","reason","rank_count","intro_paragraphs","groups","sequence_sha256"} and s["reason"] is None and s["rank_count"]==20 and v["body"]=="scoped_candidate" and v["access"]=="no_restriction_observed","list binding")
    require([g["rank"] for g in s["groups"]]==list(range(20,0,-1)),"ranks")
    ordered=[];positions=[]
    def add_pars(pars):
        for pos in pars:
            require(type(pos) is int and 1<=pos<=v["paragraphs"],"paragraph position")
            positions.append(pos);ordered.append(dict(kind="paragraph",index=pos,sha256=v["paragraph_fingerprints"][pos-1]))
    add_pars(s["intro_paragraphs"])
    for g in s["groups"]:
        require(set(g)=={"rank","heading_sha256","paragraphs"} and re.fullmatch("[0-9a-f]{64}",g["heading_sha256"]) and bool(g["paragraphs"]),"group")
        ordered.append(dict(kind="heading",rank=g["rank"],sha256=g["heading_sha256"]));add_pars(g["paragraphs"])
    require(positions==list(range(1,v["paragraphs"]+1)) and s["sequence_sha256"]==digest(encoded(ordered)),"structured order")
def validate(r,plan,parent):
    base={"version","run_id","head_sha","plan_blob","parent_review_blob","parent_run","cases","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","writer_authorized","publication_authorized"}
    require(set(r)==base and r["version"]==VERSION and r["plan_blob"]==old.PLAN_PIN and r["parent_review_blob"]==PARENT_PIN and r["parent_run"]==PARENT_RUN and r["robots_requests"]==3 and r["model_calls"]==r["media_requests"]==0 and all(r[k] is False for k in ("raw_body_archived","writer_authorized","publication_authorized")),"scope")
    require(tuple(x["id"] for x in r["cases"])==IDS and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=3,"census")
    old_rows=[]
    for x,c,b in zip(r["cases"],plan["cases"],parent["cases"]):
        require(x["source_ref"]==digest(c["url"].encode()) and x["robots_requests"]==1 and x["page_requests"] in (0,1) and x["stage"] in ("robots","page","inspection") and bool(x["page_requests"])==(x["stage"]!="robots"),"source")
        require(x["robots_status"] in ("allowed","disallowed","unconfirmed","unavailable_404") and bool(x["page_requests"])==(x["robots_status"] in ("allowed","unavailable_404")),"robots binding")
        require((x["robots_status"]=="unavailable_404")==("robots_http_status" in x) and ("robots_http_status" not in x or c["id"]=="K01" and x["robots_http_status"]==404),"404 scope")
        allowed_keys={"id","source_ref","robots_requests","page_requests","stage","reason","status","robots_status","robots_http_status","http_status","inspection"}
        require(set(x)<=allowed_keys,"row fields")
        proxy={k:v for k,v in x.items() if k not in ("robots_status","robots_http_status","inspection")}
        if "inspection" in x:
            i=x["inspection"];v=i["prior_rule_inspection"]
            require(set(i)=={"prior_rule_inspection","parent_paragraph_binding","headline_resolution","language_resolution","structure","status"} and i["parent_paragraph_binding"]==parent_match(v,b),"same response/prior binding")
            require(i["headline_resolution"] in ("unchanged","schema_amp_entity_candidate") and i["language_resolution"] in ("unchanged","template_kr_discrepancy_candidate"),"resolution")
            common=v["access"]=="no_restriction_observed" and v["canonical"]==v["publisher"]==v["publication"]=="matched" and v["body"]=="scoped_candidate"
            if i["headline_resolution"]!="unchanged":require(c["id"]=="K02" and common and v["headline"]=="conflict" and v["declared_language"]=="matched","title scope")
            if i["language_resolution"]!="unchanged":require(c["id"]=="K03" and common and v["headline"]=="matched" and v["declared_language"]=="conflict" and v["hangul_per_mille"]>=800 and i["structure"]["status"]=="structured_candidate","language scope")
            verify_structure(i["structure"],v,c["id"])
            ok=common and (v["headline"]=="matched" or i["headline_resolution"]!="unchanged") and (v["declared_language"]=="matched" or i["language_resolution"]!="unchanged") and i["structure"]["status"]!="held"
            require(i["status"]==x["status"]==("qualification_candidate" if ok else "held") and x["reason"]=="observed" and x["stage"]=="inspection","candidate")
            proxy.update(inspection=v,status=v["status"])
        else:require(x["status"]=="held" and x["stage"]!="inspection","held")
        old_rows.append(proxy)
    # Validate the prior inspector's contract using the same observed responses;
    # K01 is a conditional old-inspector comparison, not an old transport replay.
    proxy={k:v for k,v in r.items() if k not in ("parent_review_blob","parent_run")};proxy.update(version=old.VERSION,cases=old_rows)
    old.validate(proxy,plan)
def summary(r):
    s={k:v for k,v in r.items() if k!="cases"};s["cases"]=[]
    for x in r["cases"]:
        y={k:v for k,v in x.items() if k not in ("source_ref","inspection")}
        if "inspection" in x:
            i=x["inspection"];v=i["prior_rule_inspection"]
            y["inspection"]={k:z for k,z in i.items() if k not in ("prior_rule_inspection","structure")}
            y["inspection"]["prior_rule_inspection"]={k:z for k,z in v.items() if k not in ("body_sha256","paragraph_fingerprints")}
            y["inspection"]["structure"]={k:z for k,z in i["structure"].items() if k in ("status","reason","rank_count")}
        s["cases"].append(y)
    return s
def verify(folder,plan,parent):
    m=json.loads((folder/"manifest.json").read_bytes());require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])=={"review.json","summary.json"},"manifest")
    for n in m["files"]:
        b=(folder/n).read_bytes();require(m["files"][n]==dict(bytes=len(b),sha256=digest(b)),"hash")
    r=json.loads((folder/"review.json").read_bytes());validate(r,plan,parent);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"manifest binding");return r
def main():
    a=argparse.ArgumentParser();a.add_argument("--plan",type=Path,required=True);a.add_argument("--parent",type=Path,required=True);a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);a.add_argument("--preflight",action="store_true");z=a.parse_args();p,parent=freeze(z.plan,z.parent)
    if z.preflight:print("Sealed V60.34 plan and actual parent verified; no model calls");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    os.umask(0o077);r=observe(p,parent,net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"]);files={"review.json":encoded(r),"summary.json":encoded(summary(r))};m=dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={n:dict(bytes=len(b),sha256=digest(b)) for n,b in files.items()});z.output.mkdir(mode=0o700)
    for n,b in files.items():(z.output/n).write_bytes(b)
    (z.output/"manifest.json").write_bytes(encoded(m));verify(z.output,p,parent);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
