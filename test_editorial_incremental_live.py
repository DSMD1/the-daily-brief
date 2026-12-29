"""V59.7.5b: H4 original NASA mission update; matched current/revised prompts.
One robots check, one exact page, at most two native calls, no retries.
"""
import argparse,base64,copy,hashlib,json,os,re,unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch
import test_editorial_incremental_value as iv
import test_autonomous_editorial_pair as pair
import test_editorial_intelligence_u2 as prior
import test_autonomous_editorial_simple_live as transport

VERSION="59.7.5b"
EVENT="H4"
H4_MIN_BUDGET=5200
URL="https://www.nasa.gov/blogs/spacestation/2026/12/27/spacewalkers-successfully-install-spare-pump-module/"
ROBOTS="https://www.nasa.gov/robots.txt"
TITLE="Astronauts Complete Second Spacewalk for Pump Module Replacement"
DATE="2026-12-27"
DATETIME="2026-12-27T13:56:46-05:00"
AUTHOR="Mark A. Garcia"
ROOT="single-blog-1076247"
ALL_SHA="63cf345eab20c594f54c5df5ab71b842cd7567b4ac06900f6a318281c23b71bf"
SELECTED_SHA="b719146c3db9d703d0fa4855e91fdd547318bb07746de2dbe2f2b637a6738480"
ATTRIBUTION="NASA, Mark A. Garcia, International Space Station mission blog, December 27, 2026. NASA-origin article text only; no linked or third-party media."
need,sha,canonical=iv.need,iv.sha,iv.canonical
adapter=pair.adapter
VOID=set("area base br col embed hr img input link meta param source track wbr".split())
DENY=re.compile(r"noarchive|nosnippet|noai|notrain|no-store|max-snippet\s*:\s*0",re.I)

def normalize(s):return " ".join(s.split())
def text_digest(rows):return sha("\n".join(rows).encode())
def directives(headers):
    return " ".join(v for k,v in headers.items() if k.lower() in ("x-robots-tag","cache-control"))
def content_type(headers):
    return next((v.lower() for k,v in headers.items() if k.lower()=="content-type"),"")
def validate_robots(raw,headers):
    need("text/plain" in content_type(headers) and not DENY.search(directives(headers)),"Robots response scope")
    rows=[line.strip().lower() for line in raw.decode("utf-8-sig").splitlines() if line.strip()]
    need(rows==["user-agent: usasearch","crawl-delay: 1","allow: /","user-agent: *","allow: /"],"Reviewed robots policy drift")

class Scoped(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.capture=None;self.data=[]
        self.rows=[];self.title=[];self.author=[];self.times=[];self.canonical=[];self.root_hits=0;self.side_hits=0;self.deny=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);classes=set((a.get("class") or "").split())
        par=self.stack[-1] if self.stack else ("",None,False,False,False)
        root=a.get("id")==ROOT and tag=="div" and "single-blog-content" in classes
        side=a.get("id")=="blog-post-meta-sidebar"
        self.root_hits+=int(root);self.side_hits+=int(side)
        inside=root or par[2];insideside=side or par[3]
        hidden=par[4] or "hidden" in a or a.get("aria-hidden")=="true" or tag in ("script","style","noscript") or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden",a.get("style") or "",re.I))
        if tag=="meta" and (a.get("name") or "").lower() in ("robots","googlebot","bingbot"):
            self.deny |= bool(DENY.search(a.get("content") or ""))
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split():self.canonical.append(a.get("href"))
        if self.capture and hidden:raise ValueError("Hidden content in selected field")
        if not hidden:
            kind=None
            if par[1]==ROOT and par[2] and tag=="p" and "wp-block-paragraph" in classes:kind="rows"
            elif par[1]==ROOT and par[2] and tag=="h1":kind="title"
            elif insideside and tag=="p" and "author-name" in classes:kind="author"
            elif insideside and tag=="time":
                self.times.append(a.get("datetime"))
            if kind:
                need(self.capture is None,"Nested capture")
                self.capture=(kind,len(self.stack),tag);self.data=[]
            if tag=="br" and self.capture:self.data.append(" ")
        if tag not in VOID:self.stack.append((tag,a.get("id"),inside,insideside,hidden))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        indexes=[i for i,x in enumerate(self.stack) if x[0]==tag]
        if not indexes:return
        i=indexes[-1]
        if self.capture and i<=self.capture[1]:
            need((i,tag)==self.capture[1:],"Malformed scoped field")
            getattr(self,self.capture[0]).append(normalize("".join(self.data)))
            self.capture=None;self.data=[]
        del self.stack[i:]
    def handle_data(self,data):
        if self.capture:self.data.append(data)

def bind(raw,headers):
    need("text/html" in content_type(headers) and not DENY.search(directives(headers)),"Article response scope")
    p=Scoped();p.feed(raw.decode("utf-8-sig"));p.close()
    need(not p.deny and not p.capture,"Article directives or incomplete capture")
    need(p.canonical==[URL] and p.root_hits==p.side_hits==1,"Canonical/layout drift")
    need(p.title==[TITLE] and p.author==[AUTHOR] and p.times==[DATETIME],"Title/byline/date drift")
    need(len(p.rows)==10 and text_digest(p.rows)==ALL_SHA,"Full reviewed paragraph drift")
    return make_view(p.rows[:8])

def make_view(selected):
    need(len(selected)==8 and sum(map(len,selected))==2015 and text_digest(selected)==SELECTED_SHA,"Reviewed source selection drift")
    sid=EVENT+"-S1"
    v=prior.fresh.make_view({"event":EVENT,"title":TITLE,"sources":[{"source_id":sid,"publisher":"NASA","title":TITLE,"published_at":DATE,"url":URL}],
        "units":[{"source_id":sid,"unit_id":f"{sid}-P{i}","text":s} for i,s in enumerate(selected,1)]})
    v["editorial_cautions"]+=["這是 NASA 任務更新的固定時間樣本，時間與發展狀態以原文發布當日為準；NASA 為單一官方來源，不能視作獨立查證。"]
    scope={"source_id":sid,"page_url":URL,"published_at":DATE,"channel":"nasa_mission_blog","observations":[{"kind":"author_byline","locator":"same_page_visible_byline","text":AUTHOR}]}
    v,report=prior.identity.prepare(v,[scope])
    need(report["original_body_units"]==8 and report["identity_units"]==1,"Identity scope drift")
    return v,[u["unit_id"] for u in report["identity_unit_links"]]

VIEW_PIN="e840b06a05f70ec171723595ea5be773b04f5273b59b927424dc3bcd3124fa06"
PAYLOAD_PINS=("d97376f2623a2538629685769d6cc4036ab719a2b905d600f70cbbaf2d5cfbe4","40ef3bbe887f65d0f56371179d6c8bf62e40d7185e217f0c544cae8ee8999ce0")
CODE_PINS={"test_editorial_incremental_value.py":"ef1fa685517be43b65351bd0a2bb2533777bc96e",
           "test_autonomous_editorial_pair.py":"33734d743bc73feef29d349dfcbeae9b7a33294e",
           "test_autonomous_editorial_contract.py":"104a8cf25a678617871d049e9c4ae6bfb2f8e81d",
           "test_autonomous_editorial_simple_live.py":"7de747ae146afec3cd523adf0f0c045763851f6d"}
def pin_code(root):
    transport.pin_code(root)
    for p,h in CODE_PINS.items():need(transport.blob((root/p).read_bytes())==h,"Reviewed dependency drift: "+p)

def validate_budget(value):
    need(isinstance(value,str) and value.isascii() and value.isdecimal() and len(value) in (4,5),"Enter actual remaining free neurons")
    n=int(value)
    need(H4_MIN_BUDGET<=n<=pair.MAX_BUDGET,f"Need {H4_MIN_BUDGET}–10000 confirmed free neurons")
    return n

def execute(bound,pins,budget,request,save):
    info=iv.verify(bound)
    need(type(budget) is int and H4_MIN_BUDGET<=budget<=pair.MAX_BUDGET,"Budget gate")
    need(tuple(info["payload_sha256"])==tuple(pins),"Frozen payload pair drift")
    state={**info,"status":"not_started","attempts_reserved":0,"rows":[],"initial_confirmed_planning_budget":budget,
           "minimum_admission_neurons":H4_MIN_BUDGET,"reserve_neurons":pair.RESERVE,"remaining_planning_estimate":budget,
           "billing_verified":False,"rank_authorized":False,"production_changed":False}
    def persist():save(copy.deepcopy(state))
    persist()
    for arm,b in zip(iv.ORDER,bound):
        if state["remaining_planning_estimate"] is None or state["remaining_planning_estimate"]<pair.RESERVE:
            state["status"]="budget_hold";persist();break
        row={"arm":arm,"event":b.event,"payload_sha256":b.payload_sha256,"binding_id":b.binding_id,"payload_bytes":len(b.payload),
             "outcome":"attempt_reserved","reserve_neurons":pair.RESERVE}
        state["rows"].append(row);state["attempts_reserved"]+=1;state["status"]="attempt_reserved";persist()
        usage={}
        try:
            raw=request(b)
            if not isinstance(raw,bytes) or len(raw)>adapter.MAX_RESPONSE:row["outcome"]="response_bound"
            else:
                row.update(raw_response_base64=base64.b64encode(raw).decode("ascii"),raw_response_sha256=sha(raw))
                response=adapter.contract.strict_json(raw.decode("utf-8"))
                usage=pair.compat.response_usage(response)
                row.update(iv.assess(bound,pins,arm,response,b.binding_id))
        except HTTPError as e:row.update(outcome="http_error",http_status=e.code)
        except (URLError,TimeoutError,OSError):row["outcome"]="transport_failure"
        except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):row["outcome"]="invalid_response"
        except Exception:row["outcome"]="local_error"
        debit=pair.budget_model.debit_for(usage)
        row.update(usage=usage,planning_debit=debit)
        state["remaining_planning_estimate"]=None if debit is None else max(0,state["remaining_planning_estimate"]-debit)
        valid=row["outcome"] in ("structurally_accepted","writer_abstained")
        row["status"]=(row["outcome"] if not valid else "usage_unverified" if debit is None else "usage_above_reserve" if debit>pair.RESERVE else "held_for_semantic_review")
        state["status"]=row["status"];persist()
        if row["status"]!="held_for_semantic_review":break
    if len(state["rows"])==2 and all(r["status"]=="held_for_semantic_review" for r in state["rows"]):
        state["status"]="pair_held_for_semantic_review";persist()
    return state

def verify_outputs(folder):
    names=("writer-summary.json","writer-private.json")
    raw={n:(folder/n).read_bytes() for n in names}
    s,p=(json.loads(raw[n]) for n in names)
    m=json.loads((folder/"manifest.json").read_bytes())
    need(m=={"version":VERSION,"run_id":s["run_id"],"head_sha":s["head_sha"],"files":{n:{"bytes":len(b),"sha256":sha(b)} for n,b in raw.items()},"publication_authorized":False},"Manifest mismatch")
    need(s==pair.public_summary(p) and s["version"]==VERSION and s["event"]==EVENT,"Projection mismatch")
    need(0<=s["source_requests"]<=2 and s["attempts_reserved"]==len(s["rows"])<=2 and tuple(r["arm"] for r in s["rows"])==iv.ORDER[:len(s["rows"])],"Request census")
    need(not any(s[k] for k in ("semantic_evaluation_complete","publication_authorized","rank_authorized","billing_verified","production_changed")),"Authority drift")
    for i,r in enumerate(p["rows"]):
        need(r["payload_sha256"]==PAYLOAD_PINS[i],"Payload pin")
        if "raw_response_base64" in r:
            b=base64.b64decode(r["raw_response_base64"],validate=True)
            need(len(b)<=adapter.MAX_RESPONSE and sha(b)==r["raw_response_sha256"],"Response digest")
    return s,p

def source_only(fetch,output,env):
    # Mode is independent of model credentials and private live reservation.
    need(env.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT")=="1","Source-only dispatch guard")
    need(re.fullmatch(r"[0-9]+",env.get("GITHUB_RUN_ID","")) and re.fullmatch(r"[0-9a-f]{40}",env.get("GITHUB_SHA","")),"Dispatch identity")
    output.mkdir(mode=0o700,exist_ok=False)
    state={"version":VERSION,"event":EVENT,"mode":"source_only","run_id":env["GITHUB_RUN_ID"],"head_sha":env["GITHUB_SHA"],"source_requests":0,
           "status":"held_source","model_requests":0,"writer_authorized":False,"publication_authorized":False,"raw_source_archived":False}
    def save():adapter.atomic(output/"source-summary.json",state)
    save()
    try:
        state["source_requests"]+=1;save();validate_robots(*fetch(ROBOTS))
        state["source_requests"]+=1;save();v,ids=bind(*fetch(URL))
        bound=iv.prepare(v,ids,VIEW_PIN)
        need(tuple(b.payload_sha256 for b in bound)==PAYLOAD_PINS,"Frozen payload pair drift")
        state.update(status="source_bound",source_body_sha256=ALL_SHA,selected_sha256=SELECTED_SHA,view_sha256=VIEW_PIN,payload_sha256=list(PAYLOAD_PINS))
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,prior.source.FeedError):pass
    save();return state

def main():
    a=argparse.ArgumentParser();a.add_argument("--self-test",action="store_true");a.add_argument("--source-only",action="store_true");a.add_argument("--confirmed",action="store_true");a.add_argument("--available-neurons");a.add_argument("--reservation",type=Path);a.add_argument("--output",type=Path);a.add_argument("--verify",type=Path);x=a.parse_args()
    if x.self_test:unittest.main(argv=[__file__]);return
    if x.verify:verify_outputs(x.verify);return
    if x.source_only:
        need(not x.confirmed and x.available_neurons is None and x.reservation is None,"Source-only mode cannot reserve Writer")
        pin_code(Path(__file__).resolve().parent)
        result=source_only(prior.source.fetch,x.output,os.environ)
        print("Source-only:",result["status"],"requests:",result["source_requests"])
        if result["status"]!="source_bound":raise SystemExit(1)
        return
    need(x.confirmed,"Free plan confirmation required");budget=validate_budget(x.available_neurons);pin_code(Path(__file__).resolve().parent)
    rid,head=prior.source.check_dispatch(os.environ,x.reservation.read_text())
    account,token=os.getenv("CLOUDFLARE_ACCOUNT_ID",""),os.getenv("CLOUDFLARE_API_TOKEN","")
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account) and bool(token),"Missing credentials")
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    requests=0
    def save(state):
        p={**state,"version":VERSION,"run_id":rid,"head_sha":head,"source_requests":requests,"source_url":URL,
           "source_body_sha256":ALL_SHA,"selected_sha256":SELECTED_SHA,"source_attribution":ATTRIBUTION,
           "source_as_of_publication":True,"raw_source_archived":False,"raw_payload_archived":False}
        s=pair.public_summary(p);files={"writer-summary.json":s,"writer-private.json":p}
        for n,v in files.items():adapter.atomic(x.output/n,v)
        adapter.atomic(x.output/"manifest.json",{"version":VERSION,"run_id":rid,"head_sha":head,"publication_authorized":False,
            "files":{n:{"bytes":(x.output/n).stat().st_size,"sha256":sha((x.output/n).read_bytes())} for n in files}})
    held={"event":EVENT,"status":"source_reserved","attempts_reserved":0,"rows":[],"semantic_evaluation_complete":False,
          "publication_authorized":False,"rank_authorized":False,"billing_verified":False,"production_changed":False}
    save(held)
    try:
        requests+=1;save(held);validate_robots(*prior.source.fetch(ROBOTS))
        requests+=1;save(held);v,ids=bind(*prior.source.fetch(URL))
        bound=iv.prepare(v,ids,VIEW_PIN)
        need(tuple(b.payload_sha256 for b in bound)==PAYLOAD_PINS,"Frozen payload pair drift")
    except (ValueError,KeyError,TypeError,UnicodeError,OSError,URLError,prior.source.FeedError):
        held["status"]="held_source";save(held);verify_outputs(x.output);raise SystemExit(1)
    result=execute(bound,PAYLOAD_PINS,budget,lambda b:transport.native_request(b,account,token),save)
    verify_outputs(x.output);print("Matched attempts reserved:",result["attempts_reserved"],"status:",result["status"])
    if result["status"]!="pair_held_for_semantic_review":raise SystemExit(1)

class Tests(unittest.TestCase):
    def test_robots(self):
        r=b"User-agent: usasearch\nCrawl-delay: 1\nAllow: /\n\nUser-agent: *\nAllow: /"
        h={"Content-Type":"text/plain"}
        validate_robots(r,h)
        with self.assertRaises(ValueError):validate_robots(r+b"\nDisallow: /",h)
    def test_parser(self):
        p=Scoped();p.feed(f'<link rel="canonical" href="{URL}"><div id="blog-post-meta-sidebar"><p class="author-name">A</p><time datetime="T">Date</time></div>'
         f'<article><div id="{ROOT}" class="single-blog-content"><h1>Title</h1><figure><p class="wp-block-paragraph">caption</p></figure>'
         '<p class="wp-block-paragraph">One <a href="https://example.com/">link</a> &amp; text.</p><p class="wp-block-paragraph">Two</p></div></article>')
        self.assertEqual((p.rows,p.title,p.author,p.times,p.canonical),(["One link & text.","Two"],["Title"],["A"],["T"],[URL]))
    def test_hidden(self):
        p=Scoped()
        with self.assertRaises(ValueError):p.feed(f'<div id="{ROOT}" class="single-blog-content"><p class="wp-block-paragraph">A<span hidden>B</span></p></div>')
    def test_wrong_source(self):
        for raw,headers in ((b"xxx",{"Content-Type":"text/html"}),(b"",{"Content-Type":"text/html","X-Robots-Tag":"noai"})):
            with self.assertRaises(ValueError):bind(raw,headers)
    def test_selection_drift(self):
        with self.assertRaises(ValueError):make_view(["wrong"]*8)
    def simulate(self,neurons,budget=6800):
        b=iv.Tests().pair();pins=tuple(x.payload_sha256 for x in b);calls=[];snapshots=[]
        def req(x):
            calls.append(x.binding_id)
            self.assertEqual(snapshots[-1]["attempts_reserved"],len(calls))
            n=neurons[len(calls)-1]
            if isinstance(n,Exception):raise n
            r=iv.current.Tests().response()
            if n is not None:r["usage"]={"neurons":n}
            return json.dumps(r).encode()
        s=execute(b,pins,budget,req,snapshots.append)
        return s,calls
    def test_both_same_validator(self):
        s,c=self.simulate([852,555]);self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
        self.assertEqual([r["arm"] for r in s["rows"]],list(iv.ORDER))
        self.assertTrue(all(r["outcome"]=="structurally_accepted" for r in s["rows"]))
    def test_adaptive_boundary(self):
        s,c=self.simulate([2600,100]);self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
        s,c=self.simulate([2601]);self.assertEqual((len(c),s["status"]),(1,"budget_hold"))
    def test_h4_admission_and_adaptive_boundary(self):
        s,c=self.simulate([851.65,555.20],budget=5300)
        self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
        s,c=self.simulate([1100,100],budget=5300)
        self.assertEqual((len(c),s["status"]),(2,"pair_held_for_semantic_review"))
        s,c=self.simulate([1101],budget=5300)
        self.assertEqual((len(c),s["status"],s["remaining_planning_estimate"]),(1,"budget_hold",4099))
    def test_stops(self):
        for n,outcome in ((None,"usage_unverified"),(4100,"usage_above_reserve"),(URLError("down"),"transport_failure")):
            s,c=self.simulate([n]);self.assertEqual((len(c),s["status"]),(1,outcome))
    def test_source_only_robots_hold(self):
        import tempfile
        env={"GITHUB_REF":"refs/heads/dev/v58-writer","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"1","GITHUB_SHA":"a"*40}
        calls=[]
        def fetch(url):calls.append(url);return b"Disallow: /",{"Content-Type":"text/plain"}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out";r=source_only(fetch,p,env)
            self.assertEqual((r["status"],r["source_requests"],r["model_requests"],calls),("held_source",1,0,[ROBOTS]))
            self.assertEqual(json.loads((p/"source-summary.json").read_text()),r)
    def test_source_only_article_hold(self):
        import tempfile
        env={"GITHUB_REF":"refs/heads/dev/v58-writer","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"1","GITHUB_SHA":"a"*40}
        calls=[]
        def fetch(url):
            calls.append(url)
            if url==ROBOTS:return b"User-agent: usasearch\nCrawl-delay: 1\nAllow: /\nUser-agent: *\nAllow: /",{"Content-Type":"text/plain"}
            raise URLError("blocked")
        with tempfile.TemporaryDirectory() as d:
            r=source_only(fetch,Path(d)/"out",env)
            self.assertEqual((r["status"],r["source_requests"],r["model_requests"],calls),("held_source",2,0,[ROBOTS,URL]))
    def test_source_only_success(self):
        import tempfile
        env={"GITHUB_REF":"refs/heads/dev/v58-writer","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"1","GITHUB_SHA":"a"*40}
        v,ids=iv.Tests().fixture()[:2];pin=sha(canonical(v));b=iv.prepare(v,ids,pin);pins=tuple(x.payload_sha256 for x in b)
        calls=[]
        def fetch(url):
            calls.append(url)
            return b"x",{}
        with tempfile.TemporaryDirectory() as d,patch(__name__+".validate_robots"),patch(__name__+".bind",return_value=(v,ids)),patch(__name__+".VIEW_PIN",pin),patch(__name__+".PAYLOAD_PINS",pins):
            r=source_only(fetch,Path(d)/"out",env)
            self.assertEqual((r["status"],r["source_requests"],r["model_requests"],calls),("source_bound",2,0,[ROBOTS,URL]))
            self.assertFalse(r["writer_authorized"])
    def test_budget(self):
        self.assertEqual(validate_budget("5200"),5200)
        self.assertEqual(validate_budget("5300"),5300)
        self.assertEqual(validate_budget("10000"),10000)
        for value in ("5199","10001","5.3k","５３００",5300):
            with self.assertRaises(ValueError):validate_budget(value)
if __name__=="__main__":main()
