"""V59.7.7i: novel NASA original-reading source, frozen before model output."""
import unittest
from unittest.mock import patch
import test_edition_awareness as ea
import test_editorial_depth_contrast_source_live as src
import test_editorial_incremental_live as prev
EVENT="H11"
URL="https://www.nasa.gov/blogs/missions/2026/12/28/artemis-iii-sls-short-stack-arrives-at-pad-for-tanking-test/"
ROBOTS="https://www.nasa.gov/robots.txt"
TITLE="Artemis III SLS Short Stack Arrives at Pad for Tanking Test"
AUTHOR="Laura Aguiar"
STAMP="2026-12-28T17:54:45-05:00"
ROOT="single-blog-1074912"
AS_OF="2026-12-30"
CAP=10000
ALL_SHA="0a15982f4fc7cd69653452bd8d3bdb7ac5b8e171b58f8ca8aeab0877b91f1e08"
SELECTED_SHA="fd7dec75f8822e774a81121e6e7dcac5b2bfc15b7882ef99472ebdb8c421ab3e"
VIEW_PIN="e20f2502278242d57dd546a8c4860c09ac424604ebdb04c1f7caa68e484a4fb5"
PAYLOAD_PIN="e693bbaa46da9f9794fc508d2220b00802a502c660b854f890a747d84d2eb16d"
need,sha,canonical=ea.need,ea.sha,ea.canonical

def make_view(rows):
    need(len(rows)==4 and sum(map(len,rows))==1026 and prev.text_digest(rows)==ALL_SHA,"Reviewed body drift")
    selected=rows[:3]
    need(sum(map(len,selected))==950 and prev.text_digest(selected)==SELECTED_SHA,"Reviewed selection drift")
    sid=EVENT+"-S1"
    v={"id":EVENT,"original_event":TITLE,"sources":[{"source_id":sid,"publisher":"NASA","title":TITLE,"published_at":STAMP,"url":URL}],
       "evidence":[{"unit_id":f"{sid}-P{i}","source_id":sid,"text":x,"candidate_roles":["source_candidate"],"qualifications":[]} for i,x in enumerate(selected,1)],
       "editorial_cautions":["這是 NASA 任務更新的固定時間樣本，資料為發布時所述，不能視為獨立查證或今天的最新狀態。"]}
    v["evidence"].append({"unit_id":sid+"-P4","source_id":sid,"text":AUTHOR,"candidate_roles":["context_candidate"],"qualifications":["作者身分，並非事件證據。"]})
    return v,[sid+"-P4"]

def prepare(rows):
    v,ids=make_view(rows)
    a,b=ea.prepare(v,ids,VIEW_PIN,AS_OF,completion_cap=CAP)
    need(b.payload_sha256==PAYLOAD_PIN,"Candidate payload drift")
    return v,ids,a,b

def bind(raw,headers):
    t=src.parse(raw,headers)
    need(t.canon==[URL],"Canonical drift")
    nodes=list(t.root.walk())
    root=src.unique([n for n in nodes if n.tag=="div" and n.attrs.get("id")==ROOT and n.has("single-blog-content") and not n.hidden])
    side=src.unique([n for n in nodes if n.attrs.get("id")=="blog-post-meta-sidebar" and not n.hidden])
    direct=[n for n in root.children if isinstance(n,src.Node) and not n.hidden]
    need(src.unique([n for n in direct if n.tag=="h1"]).text()==TITLE,"Title drift")
    need(src.unique([n for n in side.walk() if n.tag=="p" and n.has("author-name") and not n.hidden]).text()==AUTHOR,"Author drift")
    need(src.unique([n for n in side.walk() if n.tag=="time" and not n.hidden]).attrs.get("datetime")==STAMP,"Time drift")
    ps=[n for n in direct if n.tag=="p"]
    need(len(ps)==5 and all(n.has("wp-block-paragraph") for n in ps) and not ps[4].text(),"Paragraph layout drift")
    return prepare([n.text() for n in ps[:4]])

class Tests(unittest.TestCase):
    def test_source_drift(self):
        with self.assertRaises(ValueError):prepare(["fake"]*4)
    def test_directives(self):
        with self.assertRaises(ValueError):bind(b'<meta name="robots" content="noai">',{"Content-Type":"text/html"})
    def test_structural_scope(self):
        # Synthetic markup with actual public metadata only, no article prose.
        html=f'<link rel="canonical" href="{URL}"><div id="blog-post-meta-sidebar"><p class="author-name">{AUTHOR}</p><time datetime="{STAMP}"></time></div><div id="{ROOT}" class="single-blog-content"><h1>{TITLE}</h1>'
        html+="".join(f'<p class="wp-block-paragraph">{x}</p>' for x in ("one","two","three","four",""))+"</div>"
        with patch(__name__+".prepare",side_effect=lambda rows:rows):
            self.assertEqual(bind(html.encode(),{"Content-Type":"text/html"}),["one","two","three","four"])
            with self.assertRaises(ValueError):bind(html.replace("four","four</p><p class=\"wp-block-paragraph\">extra").encode(),{"Content-Type":"text/html"})
    def test_layout(self):
        with self.assertRaises(ValueError):bind(b'<html>fake</html>',{"Content-Type":"text/html"})

if __name__=="__main__":unittest.main()
