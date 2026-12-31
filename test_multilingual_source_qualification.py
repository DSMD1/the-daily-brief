"""V60.34 isolated historical Korean-original qualification diagnostics. No AI."""
import argparse,datetime as dt,hashlib,json,os,re,unicodedata
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,urljoin
from urllib.error import HTTPError,URLError
import test_specialist_discovery as net

VERSION="60.34"
PLAN_PIN="345030b392882674501bce972a9c2c8ec5e29eb1"
HOSTS=("www.izm.co.kr","glowupmag.com","www.realzenerate.com")
IDS=("K01","K02","K03")
KST=dt.timezone(dt.timedelta(hours=9))
BODY={"article-body","article-content","entry-content","post-content","gh-content","story-body","article__body","post__content","articleBody","story-content"}
VOID=set("area base br col embed hr img input link meta param source track wbr".split())
HIDE=re.compile(r"(^|[-_\s])(related|share|social|newsletter|advertisement|advertising|cookie|promo|comments|sidebar|caption|byline)([-_\s]|$)",re.I)
ACCESS=re.compile(r"(?:^|[-_\s])(?:paywall|members-only|subscriber-only|login-required|subscription-required)(?:$|[-_\s])",re.I)
DIRECTIVE=re.compile(r"\b(?:noarchive|nosnippet|noai|noimageai|no-store)\b",re.I)
TYPES={"Article","NewsArticle","BlogPosting","ReportageNewsArticle","OpinionNewsArticle","AnalysisNewsArticle","ReviewNewsArticle"}
def require(ok,msg):net.require(ok,msg)
def encoded(d):return (json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def norm(t):return " ".join(unicodedata.normalize("NFC",t).split()) if isinstance(t,str) else ""
def freeze(path):
    raw=path.read_bytes();require(blob(raw)==PLAN_PIN,"plan pin")
    p=json.loads(raw)
    require(p["version"]==VERSION and p["scope"]=="historical_korean_original_qualification_only" and p["parent_knowledge"]=="KU285/KU287" and p["max_robots"]==p["max_pages"]==3 and p["model_calls"]==p["media_requests"]==0 and p["production"] is False,"plan scope")
    require(tuple(c["id"] for c in p["cases"])==IDS,"case census")
    for c,host in zip(p["cases"],HOSTS):
        u=urlsplit(c["url"])
        require(u.scheme=="https" and u.netloc==host and u.path not in ("","/") and not u.fragment and u.query==("id=34325" if c["id"]=="K01" else ""),"exact route")
        require(c["language"]=="ko" and c["market"]=="South Korea" and c["role"] in ("artist_interview","editorial_criticism_list") and bool(c["publisher_names"]) and bool(c["title"]) and c["heading_tags"]==(["h1","h6"] if c["id"]=="K01" else ["h1"]),"case scope")
        dt.date.fromisoformat(c["date"])
    return p
def robots(raw,url):
    # Keep the existing conservative ASCII pattern contract, but match path AND query
    # for a sealed IZM article. Encoded/non-ASCII rule patterns hold, never bypass.
    text=net.decode(raw)
    require(not DIRECTIVE.search(text) and not re.search(r"<(?:html|!doctype)",text,re.I),"robots format")
    groups=[];agents=[];rules=[];has=False
    for line in text.splitlines():
        k,sep,v=line.partition("#")[0].partition(":")
        if not sep:continue
        k=k.strip().lower();v=v.strip()
        if k=="user-agent":
            if has:groups.append((agents,rules));agents=[];rules=[];has=False
            require(bool(v),"robots agent");agents.append(v.lower())
        elif k in ("allow","disallow"):
            require(bool(agents),"robots group");has=True
            if v:rules.append((k,v))
    if agents:groups.append((agents,rules))
    require(bool(groups),"robots group")
    token=net.AGENT.split("/")[0].lower()
    matched=[(max((len(n) if n!="*" else 0 for n in a if n=="*" or n in token),default=-1),r) for a,r in groups]
    best=max(n for n,_ in matched)
    u=urlsplit(url);path=u.path+("?" +u.query if u.query else "")
    hits=[]
    for n,rs in matched:
        if n<0 or n!=best:continue
        for k,pat in rs:
            require(pat.isascii() and "%" not in pat and pat.startswith("/"),"robots pattern unconfirmed")
            literal=pat[:-1] if pat.endswith("$") else pat
            if re.search("^"+".*".join(re.escape(x) for x in literal.split("*"))+("$" if pat.endswith("$") else ""),path):
                hits.append((len(literal.replace("*","")),k=="allow"))
    return max(hits,default=(0,True))[1]
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.stack=[];self.meta=defaultdict(list);self.canonical=[];self.lang=[];self.headings=defaultdict(list);self.zones={};self.pars=defaultdict(list);self.ld=[];self.directive=False;self.restricted=False;self.malformed=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);parent=self.stack[-1] if self.stack else None
        mark=(a.get("id") or "")+" "+(a.get("class") or "")
        hidden=(parent and parent["hidden"]) or tag in {"script","style","noscript","nav","aside","footer","figure","button","form","iframe","video","audio","svg"} or a.get("aria-hidden")=="true" or "hidden" in a or bool(HIDE.search(mark)) or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or "",re.I))
        if ACCESS.search(mark) or a.get("itemprop")=="isAccessibleForFree" and str(a.get("content","")).lower()=="false":self.restricted=True
        if tag=="html":self.lang.append(a.get("lang") or "")
        if tag=="meta":
            key=(a.get("property") or a.get("name") or a.get("itemprop") or "").lower();v=a.get("content") or ""
            self.meta[key].append(v)
            if (key=="robots" or key.endswith("bot")) and DIRECTIVE.search(v):self.directive=True
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split():self.canonical.append(a.get("href") or "")
        if tag=="time" and a.get("itemprop")=="datePublished":self.meta["datepublished"].append(a.get("datetime") or "")
        zone=parent["zone"] if parent else None
        explicit=bool(set(mark.split())&BODY) or a.get("itemprop")=="articleBody"
        priority=2 if explicit else 1 if tag=="article" else 0
        if not hidden and priority and (zone is None or self.zones[zone]<priority):
            zone=len(self.zones)+1;self.zones[zone]=priority
        capture=None
        if not hidden and (tag in ("h1","h6") or tag=="p" and not any(x["tag"]=="header" for x in self.stack)):capture=[]
        if tag=="script" and (a.get("type") or "").lower()=="application/ld+json":capture=[]
        if tag not in VOID:self.stack.append(dict(tag=tag,hidden=bool(hidden),zone=zone,capture=capture))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if not self.stack:return
        if self.stack[-1]["hidden"]:
            x=self.stack[-1]
            if x["tag"]=="script" and x["capture"] is not None:x["capture"].append(data)
            return
        for x in reversed(self.stack):
            if x["capture"] is not None:x["capture"].append(data);break
    def handle_endtag(self,tag):
        if tag in VOID:return
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]["tag"]!=tag:continue
            for x in reversed(self.stack[i:]):
                if x["capture"] is None:continue
                if x is not self.stack[i]:self.malformed=True;continue
                t=norm("".join(x["capture"]))
                if tag=="script":
                    try:self.ld.append(json.loads("".join(x["capture"])))
                    except (ValueError,RecursionError):pass
                elif tag in ("h1","h6") and t:self.headings[tag].append(t)
                elif tag=="p" and x["zone"] is not None and t:self.pars[x["zone"]].append(t)
            del self.stack[i:];return
def nodes(v,depth=0):
    if depth>10:return
    if isinstance(v,list):
        for x in v:yield from nodes(x,depth+1)
    elif isinstance(v,dict):
        yield v
        for k in ("@graph","hasPart","mainEntity"):
            if k in v:yield from nodes(v[k],depth+1)
def ref(v):
    return v if isinstance(v,str) else (v.get("@id") or v.get("url")) if isinstance(v,dict) else None
def date_label(v):
    if not isinstance(v,str):return None
    v=v.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):return dt.date.fromisoformat(v).isoformat()
        if re.fullmatch(r"\d{4}[./]\d{2}[./]\d{2}",v):return dt.date.fromisoformat(v.replace(".","-").replace("/","-")).isoformat()
        t=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
        return t.astimezone(KST).date().isoformat() if t.tzinfo else None
    except ValueError:return None
def state(vals,expected):
    if not vals:return "missing"
    return "matched" if all(v==expected for v in vals) else "conflict"
def inspect(c,raw):
    p=Page();p.feed(net.decode(raw));p.close()
    a=[x for doc in p.ld for x in nodes(doc) if set(x.get("@type",[]) if isinstance(x.get("@type"),list) else [x.get("@type")])&TYPES and c["url"] in [ref(x.get(k)) for k in ("url","@id","mainEntityOfPage")]]
    restricted=p.restricted or any(str(x.get("isAccessibleForFree","")).lower()=="false" for doc in p.ld for x in nodes(doc))
    row=dict(access="held" if restricted or p.directive else "no_restriction_observed",canonical=state(p.canonical+p.meta["og:url"],c["url"]),publisher="missing",headline="missing",publication="missing",declared_language="missing",body="missing",zones=len(p.zones),paragraphs=0,characters=0,hangul_per_mille=0,status="held")
    # Canonical link is mandatory, not merely the requested URL.
    if not p.canonical:row["canonical"]="missing"
    names=p.meta["og:site_name"]+[x["publisher"].get("name","") for x in a if isinstance(x.get("publisher"),dict) and "name" in x["publisher"]]
    allowed={norm(x).casefold() for x in c["publisher_names"]}
    if names:row["publisher"]="matched" if all(norm(x).casefold() in allowed for x in names) else "conflict"
    title=norm(c["title"]);titles=p.meta["og:title"]+p.meta["headline"]+[x["headline"] for x in a if isinstance(x.get("headline"),str)]
    # Exact title or exact declared brand suffix, not fuzzy translation or substring.
    def exact(x):
        x=norm(x)
        return x==title or any(x==title+sep+brand for brand in c["publisher_names"] for sep in (" | "," - "))
    heading_count=sum(t==title for k in c["heading_tags"] for t in p.headings[k])
    row["headline"]="matched" if heading_count==1 and titles and all(exact(t) for t in titles) else "conflict" if titles or heading_count else "missing"
    dates=p.meta["article:published_time"]+p.meta["datepublished"]+[x["datePublished"] for x in a if "datePublished" in x]
    row["publication"]=state([date_label(x) for x in dates],c["date"])
    langs=p.lang+[x["inLanguage"] for x in a if isinstance(x.get("inLanguage"),str)]
    if langs:row["declared_language"]="matched" if all(re.fullmatch(r"ko(?:-[a-zA-Z]{2})?",x,re.I) for x in langs) else "conflict"
    if row["access"]=="held":return row
    zones=[z for z,pars in p.pars.items() if pars]
    best=[z for z in zones if p.zones[z]==max(p.zones[k] for k in zones)]
    if len(best)>1:row["body"]="ambiguous"
    elif best:
        pars=p.pars[best[0]];body="\n".join(pars);letters=sum(ch.isalpha() for ch in body);hangul=sum("\uac00"<=ch<="\ud7a3" for ch in body)
        row.update(paragraphs=len(pars),characters=len(body),hangul_per_mille=1000*hangul//max(1,letters))
        if p.malformed:row["body"]="malformed"
        elif not 3<=len(pars)<=120 or not 200<=len(body)<=20000:row["body"]="size_held"
        elif row["hangul_per_mille"]<300:row["body"]="language_held"
        else:
            row["body"]="scoped_candidate";row["body_sha256"]=digest(body.encode());row["paragraph_fingerprints"]=[digest(x.encode()) for x in pars]
    if all(row[k]=="matched" for k in ("canonical","publisher","headline","publication","declared_language")) and row["body"]=="scoped_candidate":row["status"]="qualification_candidate"
    return row
def observe(plan,get,run,head):
    results=[]
    for c in plan["cases"]:
        x=dict(id=c["id"],source_ref=digest(c["url"].encode()),robots_requests=1,page_requests=0,stage="robots",reason="unconfirmed",status="held")
        try:
            robot=get(urljoin(c["url"],"/robots.txt"))
            if not robots(robot,c["url"]):x["reason"]="robots_disallowed"
            else:
                x.update(stage="page",page_requests=1);raw=get(c["url"]);x.update(stage="inspection",reason="observed",inspection=inspect(c,raw));x["status"]=x["inspection"]["status"]
        except HTTPError as err:x.update(reason="http_error",http_status=err.code)
        except (URLError,OSError,TimeoutError):x["reason"]="network_failure"
        except (ValueError,net.Hold,TypeError,KeyError,AttributeError,RecursionError):x["reason"]="guard_or_parse_hold"
        results.append(x)
    r=dict(version=VERSION,run_id=run,head_sha=head,plan_blob=PLAN_PIN,cases=results,robots_requests=3,page_requests=sum(x["page_requests"] for x in results),model_calls=0,media_requests=0,raw_body_archived=False,writer_authorized=False,publication_authorized=False)
    validate(r,plan);return r
def validate(r,plan):
    require(set(r)=={"version","run_id","head_sha","plan_blob","cases","robots_requests","page_requests","model_calls","media_requests","raw_body_archived","writer_authorized","publication_authorized"} and r["version"]==VERSION and r["plan_blob"]==PLAN_PIN and r["robots_requests"]==3 and r["model_calls"]==r["media_requests"]==0 and all(r[k] is False for k in ("raw_body_archived","writer_authorized","publication_authorized")),"result scope")
    require(tuple(x["id"] for x in r["cases"])==IDS and r["page_requests"]==sum(x["page_requests"] for x in r["cases"])<=3,"census")
    for x,c in zip(r["cases"],plan["cases"]):
        require(x["source_ref"]==digest(c["url"].encode()) and x["robots_requests"]==1 and x["page_requests"] in (0,1) and x["stage"] in ("robots","page","inspection") and bool(x["page_requests"])==(x["stage"]!="robots"),"source scope")
        base={"id","source_ref","robots_requests","page_requests","stage","reason","status"}
        require(set(x)<=base|{"http_status","inspection"} and x["reason"] in ("observed","robots_disallowed","http_error","network_failure","guard_or_parse_hold"),"row scope")
        if "http_status" in x:require(x["reason"]=="http_error" and isinstance(x["http_status"],int) and 100<=x["http_status"]<=599,"http")
        if "inspection" not in x:require(x["status"]=="held" and x["reason"]!="observed","held");continue
        v=x["inspection"];require(x["stage"]=="inspection" and x["reason"]=="observed","inspection")
        keys={"access","canonical","publisher","headline","publication","declared_language","body","zones","paragraphs","characters","hangul_per_mille","status"}
        require(set(v) in (keys,keys|{"body_sha256","paragraph_fingerprints"}) and v["access"] in ("held","no_restriction_observed") and all(v[k] in ("missing","conflict","matched") for k in ("canonical","publisher","headline","publication","declared_language")) and v["body"] in ("missing","ambiguous","malformed","size_held","language_held","scoped_candidate"),"inspection state")
        require(all(type(v[k]) is int and v[k]>=0 for k in ("zones","paragraphs","characters","hangul_per_mille")) and v["hangul_per_mille"]<=1000,"counters")
        if v["body"]=="scoped_candidate":
            require(v["access"]!="held" and set(v)==keys|{"body_sha256","paragraph_fingerprints"} and 3<=v["paragraphs"]<=120 and 200<=v["characters"]<=20000 and v["hangul_per_mille"]>=300 and len(v["paragraph_fingerprints"])==v["paragraphs"] and all(re.fullmatch(r"[0-9a-f]{64}",h) for h in [v["body_sha256"]]+v["paragraph_fingerprints"]),"fingerprints")
        else:require(set(v)==keys,"no unqualified body fingerprint")
        expected="qualification_candidate" if v["access"]!="held" and all(v[k]=="matched" for k in ("canonical","publisher","headline","publication","declared_language")) and v["body"]=="scoped_candidate" else "held"
        require(x["status"]==v["status"]==expected,"status")
def summary(r):
    return {k:v for k,v in r.items() if k!="cases"}|{"cases":[{k:v for k,v in x.items() if k not in ("source_ref","inspection")}|({"inspection":{k:v for k,v in x["inspection"].items() if k not in ("body_sha256","paragraph_fingerprints")}} if "inspection" in x else {}) for x in r["cases"]]}
def verify(folder,plan):
    m=json.loads((folder/"manifest.json").read_bytes());require(set(m)=={"version","run_id","head_sha","files"} and set(m["files"])=={"review.json","summary.json"},"manifest")
    for n in m["files"]:
        raw=(folder/n).read_bytes();require(m["files"][n]==dict(bytes=len(raw),sha256=digest(raw)),"hash")
    r=json.loads((folder/"review.json").read_bytes());validate(r,plan);require(m["version"]==VERSION and m["run_id"]==r["run_id"] and m["head_sha"]==r["head_sha"] and json.loads((folder/"summary.json").read_bytes())==summary(r),"binding");return r
def main():
    a=argparse.ArgumentParser();a.add_argument("--plan",type=Path,required=True);a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);a.add_argument("--preflight",action="store_true");z=a.parse_args();p=freeze(z.plan)
    if z.preflight:print("Three sealed historical Korean originals; no AI calls");return
    require(os.environ["GITHUB_REF"]=="refs/heads/dev/v58-writer" and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and z.reservation.read_text()==os.environ["GITHUB_RUN_ID"]+"\n" and not z.output.exists(),"dispatch")
    os.umask(0o077);r=observe(p,net.fetch,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"]);files={"review.json":encoded(r),"summary.json":encoded(summary(r))};m=dict(version=VERSION,run_id=r["run_id"],head_sha=r["head_sha"],files={n:dict(bytes=len(b),sha256=digest(b)) for n,b in files.items()});z.output.mkdir(mode=0o700)
    for n,b in files.items():(z.output/n).write_bytes(b)
    (z.output/"manifest.json").write_bytes(encoded(m));verify(z.output,p);print(json.dumps(summary(r),sort_keys=True))
if __name__=="__main__":main()
