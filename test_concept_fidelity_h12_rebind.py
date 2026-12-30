"""V59.7.8c — exact H12 source rebind with strictly identical author duplicates.
No changes to frozen evidence, body hash, source identity or Writer payload.
"""
import unittest
from unittest.mock import patch
from test_concept_fidelity_h12_source import (EVENT,URL,ROBOTS,TITLE,AUTHOR,DATE,AS_OF,ROOT,ALL_SHA,VIEW_PIN,PINS,SIZES,need,src,prepare)

def bind(raw,headers):
    t=src.parse(raw,headers)
    need(t.canon==[URL],"Canonical drift")
    root=src.unique([n for n in t.root.walk() if n.attrs.get("id")==ROOT and not n.hidden])
    nodes=[n for n in root.walk() if not n.hidden]
    need(src.unique([n for n in nodes if n.tag=="h1" and n.attrs.get("id")=="headline"]).text()==TITLE,"Headline drift")
    authors=[n for n in nodes if n.tag=="a" and n.has("author") and n.has("fn")]
    need(1<=len(authors)<=2,"Author multiplicity drift")
    need(all(n.text()==AUTHOR for n in authors),"Author identity conflict")
    need(src.unique([n for n in nodes if n.tag=="time"]).attrs.get("datetime")==DATE,"Publication date drift")
    need(any(n.tag=="a" and n.text().lower()=="innovation" for n in nodes),"Visible reporting section drift")
    body=src.unique([n for n in nodes if n.tag=="div" and n.has("post-content")])
    children=[n for n in body.children if isinstance(n,src.Node) and not n.hidden]
    need([n.tag for n in children]==["p","p","p","figure","p","p","p","p","h2","p","p","figure","p","p","h2","p","p","p","p","p","p","p"],"Article body layout drift")
    ps=[n for n in children if n.tag=="p"]
    need(all(n.has("wp-block-paragraph") for n in ps),"Paragraph scope drift")
    return prepare([n.text() for n in ps])

class Tests(unittest.TestCase):
    def fixture(self,authors):
        tags=["p","p","p","figure","p","p","p","p","h2","p","p","figure","p","p","h2","p","p","p","p","p","p","p"]
        author_html="".join(f'<a class="author url fn">{a}</a>' for a in authors)
        html=f'<link rel="canonical" href="{URL}"><article id="{ROOT}"><h1 id="headline">{TITLE}</h1>{author_html}<time datetime="{DATE}"></time><a>Innovation</a><div class="post-content">'
        html+="".join('<p class="wp-block-paragraph">fixture</p>' if t=="p" else f'<{t}></{t}>' for t in tags)+"</div></article>"
        return html.encode()
    def test_identical_only(self):
        with patch(__name__+".prepare",side_effect=lambda rows:rows):
            for authors in ([AUTHOR],[AUTHOR,AUTHOR]):
                self.assertEqual(bind(self.fixture(authors),{"Content-Type":"text/html"}),["fixture"]*18)
            for authors in ([],[AUTHOR,"Other"],["Other",AUTHOR],[AUTHOR,AUTHOR,AUTHOR],["Other"],[AUTHOR,""]):
                with self.assertRaises(ValueError):bind(self.fixture(authors),{"Content-Type":"text/html"})
    def test_other_guards_unchanged(self):
        original=self.fixture([AUTHOR,AUTHOR])
        for r in (original.replace(b'Innovation',b'Ideas'),original.replace(DATE.encode(),b'2026-12-29'),
                  original.replace(b'<figure></figure>',b'<p class="wp-block-paragraph">extra</p>',1),
                  original.replace(URL.encode(),b'https://example.test/'),
                  b'<meta name="robots" content="noai">'+original):
            with self.assertRaises(ValueError):bind(r,{"Content-Type":"text/html"})
        with self.assertRaises(ValueError):bind(original,{"Content-Type":"text/html","X-Robots-Tag":"noai"})
    def test_changed_body_rejected(self):
        # Runtime offline regression is independent of private source text.
        with self.assertRaises(ValueError):bind(self.fixture([AUTHOR,AUTHOR]),{"Content-Type":"text/html"})
if __name__=="__main__":unittest.main()
