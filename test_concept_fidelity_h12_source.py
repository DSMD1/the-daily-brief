"""V59.7.8a H12 original-reporting source candidate, frozen before model calls."""
import unittest
from unittest.mock import patch
import test_concept_fidelity as c
import test_editorial_depth_contrast_source_live as src
import test_editorial_incremental_live as prev

EVENT="H12"
URL="https://restofworld.org/2026/chinas-ai-data-center-boom-is-drawing-in-non-tech-companies-and-debt/"
ROBOTS="https://restofworld.org/robots.txt"
TITLE="China’s AI data center boom is drawing in non-tech companies — and debt"
AUTHOR="Viola Zhou"
DATE="2026-12-28"
AS_OF="2026-12-30"
ROOT="post-97699"
ALL_SHA="b16ed5b50a2b7109461fe0d3d8b4ccf713b356b70764c0254bf85c4bf595c3c7"
VIEW_PIN="7ebd6efaaa989ad37cd072736eefef0b33762a4e8140194182730ee99a396f6a"
PINS=("ce8ed3ba11948943f633cd644acd5610ddfdb8b6f3e784c26bcc6681e46a5396","d14d1b00581b7f2e0f1925983c950e6cc1d63aed6a990c6ae575dcefe42cf19d")
SIZES=(10432,10782)
GROUPS=((0,3),(3,6),(6,9),(9,12),(12,15),(15,18))
need,sha,canonical=c.need,c.sha,c.canonical

def make_view(rows):
    need(len(rows)==18 and sum(map(len,rows))==5144 and prev.text_digest(rows)==ALL_SHA,"Reviewed narrative drift")
    units=["\n".join(rows[a:b]) for a,b in GROUPS]
    need("\n".join(units)=="\n".join(rows),"Coalescing drift")
    sid=EVENT+"-S1"
    v={"id":EVENT,"original_event":TITLE,"sources":[{"source_id":sid,"publisher":"Rest of World","title":TITLE,"url":URL,"published_at":DATE}],
       "evidence":[{"unit_id":f"{sid}-P{i}","source_id":sid,"text":x,"candidate_roles":["source_candidate"],"qualifications":[]} for i,x in enumerate(units,1)],
       "editorial_cautions":["這是 Rest of World 記者報道的固定樣本，來源歸因及報道內的引用須保留；不代表獨立查證或最新狀態。"]}
    v["evidence"].append({"unit_id":sid+"-P7","source_id":sid,"text":AUTHOR,"candidate_roles":["context_candidate"],"qualifications":["作者身分，並非事件證據。"]})
    return v,[sid+"-P7"]

def prepare(rows):
    v,ids=make_view(rows)
    pair=c.prepare(v,ids,VIEW_PIN,AS_OF)
    need(tuple(b.payload_sha256 for b in pair)==PINS and tuple(len(b.payload) for b in pair)==SIZES,"Candidate pair drift")
    return v,ids,pair

def bind(raw,headers):
    t=src.parse(raw,headers)
    need(t.canon==[URL],"Canonical drift")
    root=src.unique([n for n in t.root.walk() if n.attrs.get("id")==ROOT and not n.hidden])
    nodes=[n for n in root.walk() if not n.hidden]
    need(src.unique([n for n in nodes if n.tag=="h1" and n.attrs.get("id")=="headline"]).text()==TITLE,"Headline drift")
    need(src.unique([n for n in nodes if n.tag=="a" and n.has("author") and n.has("fn")]).text()==AUTHOR,"Author drift")
    need(src.unique([n for n in nodes if n.tag=="time"]).attrs.get("datetime")==DATE,"Publication date drift")
    need(any(n.tag=="a" and n.text().lower()=="innovation" for n in nodes),"Visible reporting section drift")
    body=src.unique([n for n in nodes if n.tag=="div" and n.has("post-content")])
    children=[n for n in body.children if isinstance(n,src.Node) and not n.hidden]
    need([n.tag for n in children]==["p","p","p","figure","p","p","p","p","h2","p","p","figure","p","p","h2","p","p","p","p","p","p","p"],"Article body layout drift")
    ps=[n for n in children if n.tag=="p"]
    need(all(n.has("wp-block-paragraph") for n in ps),"Paragraph scope drift")
    return prepare([n.text() for n in ps])

class Tests(unittest.TestCase):
    def test_rows_require_exact(self):
        with self.assertRaises(ValueError):prepare(["fake"]*18)
    def test_group_lossless(self):
        self.assertEqual([i for a,b in GROUPS for i in range(a,b)],list(range(18)))
    def test_guard(self):
        with self.assertRaises(ValueError):bind(b'<meta name="robots" content="noai">',{"Content-Type":"text/html"})
    def test_structure(self):
        tags=["p","p","p","figure","p","p","p","p","h2","p","p","figure","p","p","h2","p","p","p","p","p","p","p"]
        html=f'<link rel="canonical" href="{URL}"><article id="{ROOT}"><h1 id="headline">{TITLE}</h1><a class="author url fn">{AUTHOR}</a><time datetime="{DATE}"></time><a>Innovation</a><div class="post-content">'
        html+="".join('<p class="wp-block-paragraph">fixture</p>' if t=="p" else f'<{t}></{t}>' for t in tags)+"</div></article>"
        with patch(__name__+".prepare",side_effect=lambda rows:rows):
            self.assertEqual(bind(html.encode(),{"Content-Type":"text/html"}),["fixture"]*18)
            for bad in (html.replace("Innovation","Ideas"),html.replace(AUTHOR,"Different"),html.replace('<figure></figure>','<p class="wp-block-paragraph">extra</p>',1)):
                with self.assertRaises(ValueError):bind(bad.encode(),{"Content-Type":"text/html"})

if __name__=="__main__":unittest.main()
