"""V59.7.7e source-only discovery for H10; not Writer eligibility.
No provider credentials/calls, no raw body or payload persisted.
"""
import argparse, os, re, unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
import test_editorial_depth_contrast_source_live as src
import test_temporal_context_writer as tw

VERSION="59.7.7e"
EVENT="H10"
URL="https://www.lta.gov.sg/content/ltagov/en/newsroom/2026/12/news-releases/lta-awards-largest-public-sector-nec4-contract-for-thomson-east-.html"
ROBOTS="https://www.lta.gov.sg/robots.txt"
TITLE="LTA Awards Largest Public Sector NEC4 Contract For Thomson East Coast Line Extension"
DATE="2026-12-02"
DISPLAY_DATE="02 Dec 2026"
need,sha,canonical=tw.need,tw.sha,tw.canonical
BLOCKS={"p","h1","h2","h3","h4","h5","h6","li"}
START="Construction of Facility Building and Tunnels between Sungei Bedok Station and Changi Airport Terminal 5 Station"
MID="Piloting the NEC4 Framework"
END="About the TELe"

def leaf_blocks(root):
    return [n for n in root.walk() if n.tag in BLOCKS and not n.hidden and n.text()
            and not any(c.tag in BLOCKS and not c.hidden and c.text() for c in n.walk())]

def inspect(raw,headers):
    tree=src.parse(raw,headers)
    need(not tree.canon or tree.canon==[URL],"Canonical drift")
    nodes=list(tree.root.walk())
    title=src.unique([n for n in nodes if n.tag in ("h1","h2","h3") and not n.hidden and n.text()==TITLE])
    date_nodes=[n for n in nodes if not n.hidden and n.text()==DISPLAY_DATE and not any(c.text()==DISPLAY_DATE for c in n.walk() if not c.hidden)]
    need(len(date_nodes)==1,"Date identity")
    # Smallest enclosing node with the visible title, date and three reviewed section headings.
    candidates=[]
    for n in nodes:
        if n.hidden or n.tag in ("html","body","nav","footer"):continue
        descendants=list(n.walk())
        if title in descendants and date_nodes[0] in descendants and all(any(c.text()==x and not c.hidden for c in descendants) for x in (START,MID,END)):
            candidates.append(n)
    need(bool(candidates),"Article container absent")
    root=min(candidates,key=lambda n:len(list(n.walk())))
    rows=[n.text() for n in leaf_blocks(root)]
    need(rows.count(TITLE)==1,"Title block scope")
    start=rows.index(TITLE)+1
    end=[i for i,x in enumerate(rows) if x.startswith("Enclosed:")]
    need(len(end)==1 and start<end[0],"End marker")
    body=rows[start:end[0]]
    # Date/category may appear in a paragraph; remove only exact labels.
    body=[x for x in body if x not in (DISPLAY_DATE,"News Releases","News Releases "+DISPLAY_DATE)]
    need(9<=len(body)<=25 and sum(map(len,body))<6500,"Body scope bound")
    need(all(body.count(x)==1 for x in (START,MID,END)) and body.index(START)<body.index(MID)<body.index(END),"Section order drift")
    # Scope indicators, not evidence evaluation.
    need(any("433.14 million" in x for x in body) and any("26 December 2026" in x for x in body)
         and any("second quarter of 2027" in x for x in body),"Expected landmarks absent")
    foot=[n.text() for n in leaf_blocks(root) if "Working name for the new station." in n.text()]
    need(len(foot)==1 and len(foot[0])<120,"Station-name qualification missing")
    body+=foot
    sid=EVENT+"-S1"
    view={"id":EVENT,"original_event":TITLE,"sources":[{"source_id":sid,"publisher":"Land Transport Authority (Singapore)","title":TITLE,"published_at":DATE,"url":URL}],
          "evidence":[{"unit_id":f"{sid}-P{i}","source_id":sid,"text":x,"candidate_roles":["source_candidate"],"qualifications":[]} for i,x in enumerate(body,1)],
          "editorial_cautions":["這是歷史官方交通工程公告，內容為 LTA 發布當日所述，不能視為獨立查證或今天的最新工程狀態。"]}
    pin=sha(canonical(view))
    out={"raw_body_sha256":sha(raw),"canonical_present":bool(tree.canon),"container_tag":root.tag,
         "container_id":root.attrs.get("id"),"container_classes":root.attrs.get("class"),"body_rows":len(body),
         "rows":[{"unit_id":u["unit_id"],"chars":len(u["text"]),"sha256":sha(u["text"].encode())} for u in view["evidence"]],
         "view_sha256":pin,"status":"source_scope_observed"}
    try:
        a,b=tw.prepare(view,[],pin)
        out.update(payload_sha256=[a.payload_sha256,b.payload_sha256],payload_bytes=[len(a.payload),len(b.payload)],pair_status="prepared_unreviewed")
    except ValueError:
        out.update(pair_status="held_payload")
    return out

def observe(get,env):
    rid,head=env.get("GITHUB_RUN_ID",""),env.get("GITHUB_SHA","")
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT")=="1" and re.fullmatch(r"[0-9]+",rid) and re.fullmatch(r"[a-f0-9]{40}",head),"Dispatch guard")
    out={"version":VERSION,"event":EVENT,"run_id":rid,"head_sha":head,"source_url":URL,
         "robots_requests":0,"article_requests":0,"model_requests":0,"status":"held_source",
         "writer_authorized":False,"publication_authorized":False,"raw_source_archived":False}
    try:
        out["robots_requests"]+=1;src.allowed(*get(ROBOTS),URL)
        out["article_requests"]+=1;out.update(inspect(*get(URL)))
    except HTTPError as e:out.update(status="http_error",http_status=e.code)
    except (ValueError,TypeError,KeyError,UnicodeError,OSError,URLError,RecursionError,src.prev.prior.source.FeedError):
        pass
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);x=p.parse_args()
    os.umask(0o077);x.output.mkdir(mode=0o700,exist_ok=False)
    result=observe(src.fetch_source,os.environ)
    src.prev.adapter.atomic(x.output/"source-summary.json",result)
    print(result["status"],result.get("pair_status","not_prepared"))
    if result["status"]!="source_scope_observed":raise SystemExit(1)

class Tests(unittest.TestCase):
    def env(self):
        return dict(GITHUB_ACTIONS="true",GITHUB_REF="refs/heads/dev/v58-writer",GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_RUN_ATTEMPT="1",GITHUB_RUN_ID="123",GITHUB_SHA="a"*40)
    def test_dispatch(self):
        with self.assertRaises(ValueError):observe(lambda _:self.fail(),{**self.env(),"GITHUB_RUN_ATTEMPT":"2"})
    def test_robot_hold(self):
        seen=[]
        def get(url):seen.append(url);return b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"}
        r=observe(get,self.env());self.assertEqual(seen,[ROBOTS]);self.assertFalse(r["writer_authorized"])
    def test_fixed_urls_no_retry(self):
        seen=[]
        def get(url):
            seen.append(url)
            return (b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}) if url==ROBOTS else (b"<html>fake</html>",{"Content-Type":"text/html"})
        r=observe(get,self.env());self.assertEqual(seen,[ROBOTS,URL]);self.assertEqual(r["status"],"held_source");self.assertEqual(r["model_requests"],0)
    def test_directive(self):
        with self.assertRaises(ValueError):inspect(b'<meta name="robots" content="noai">',{"Content-Type":"text/html"})
    def test_synthetic_structure(self):
        # Structural test fixture only, not actual LTA content or result.
        body=["Mock 433.14 million",START,"Mock tunnel","Mock second quarter of 2027",MID,"Mock framework","Mock evaluation",END,"Mock 26 December 2026","Mock connection"]
        html="<html><body><main><h1>"+TITLE+"</h1><time>"+DISPLAY_DATE+"</time>"+"".join("<p>"+x+"</p>" for x in body)+"<p>Enclosed:</p><p>Working name for the new station.</p></main></body></html>"
        r=inspect(html.encode(),{"Content-Type":"text/html"})
        self.assertEqual(r["status"],"source_scope_observed");self.assertEqual(r["pair_status"],"prepared_unreviewed")
        self.assertEqual(len(r["rows"]),11);self.assertNotIn("Mock",str(r))
        with self.assertRaises(ValueError):inspect(html.replace("Enclosed:","Missing").encode(),{"Content-Type":"text/html"})

if __name__=="__main__":main()
