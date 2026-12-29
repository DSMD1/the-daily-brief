"""V59.7.6d: H7-only bounded diagnostic after H9 source verified.
Same route, agent, frozen body/identity and guard; no retries, no raw prose,
model credentials or calls, no bypass or relaxed acceptance.
"""
import argparse
import os
import re
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from unittest.mock import patch
import test_editorial_depth_contrast_source_live as prior

VERSION="59.7.6d"
H9_RUN="52538803597"
H9_HEAD="fe81d111d25cc4e7b76bc71143676e10d32426dd"
H9_ARTIFACT=18151557599
h7=prior.h7
need,sha=prior.need,prior.sha
URL=h7.URL;ROBOTS=prior.CASES[0][2]
REASONS={"Response scope":"response_scope","Page directives":"page_directive","HTML nesting bound":"html_nesting_bound",
         "Canonical drift":"canonical_drift","Missing or ambiguous scoped identity":"missing_or_ambiguous_identity",
         "Status layout drift":"status_layout_drift","Status scope drift":"status_scope_drift",
         "Reviewed identity drift":"reviewed_identity_drift","Reviewed status text drift":"reviewed_text_drift",
         "Reviewed view drift":"reviewed_view_drift","Reviewed payload drift":"reviewed_payload_drift",
         "Robots disallowed/unconfirmed":"robots_disallowed_or_unconfirmed",
         "unexpected_response":"unexpected_response","response_limit":"response_limit","robots_format_unconfirmed":"robots_format_unconfirmed"}

def structural_observation(raw,headers):
    # Never expose header contents, body text, unscoped metadata or arbitrary errors.
    flags={"html_content_type":"text/html" in prior.prev.content_type(headers),
           "header_directive_present":bool(prior.prev.DENY.search(prior.prev.directives(headers)))}
    if not flags["html_content_type"] or flags["header_directive_present"]:return flags
    try:t=prior.parse(raw,headers)
    except (ValueError,UnicodeError,RecursionError):return flags
    flags["canonical_absent_or_exact"]=not t.canon or t.canon==[URL]
    roots=[n for n in t.root.walk() if n.tag=="div" and n.has("cec-main-col-width") and not n.hidden]
    flags["visible_root_count"]=len(roots)
    if len(roots)!=1:return flags
    root=roots[0];direct=[c for c in root.children if isinstance(c,prior.Node) and not c.hidden]
    flags["direct_visible_count"]=len(direct)
    flags["direct_prefix_h1_p_h2"]=tuple(n.tag for n in direct[:3])==("h1","p","h2")
    titles=[n for n in direct if n.tag=="h1"]
    flags["direct_title_count"]=len(titles);flags["title_match"]=len(titles)==1 and titles[0].text()==h7.TITLE
    flags["photos_heading_match"]=len(direct)>=3 and direct[2].tag=="h2" and direct[2].text()=="Photos of completed works"
    paragraphs=[n for n in direct if n.tag=="p"]
    flags["direct_paragraph_count"]=len(paragraphs)
    if len(direct)>=2 and direct[1].tag=="p":
        selected=direct[1].text()
        flags["first_status_bytes"]=len(selected.encode())
        flags["first_status_digest_match"]=sha(selected.encode())==h7.SOURCE_PIN
    reviews=[n for n in root.walk() if n.tag=="p" and n.has("pt-5") and n.text().startswith("Page last reviewed:")]
    flags["review_count"]=len(reviews);flags["review_match"]=len(reviews)==1 and reviews[0].text()==h7.REVIEW
    return flags

def observe(get,env):
    rid=env.get("GITHUB_RUN_ID","");head=env.get("GITHUB_SHA","")
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT")=="1" and re.fullmatch(r"[0-9]+",rid) and re.fullmatch(r"[a-f0-9]{40}",head),"Dispatch guard")
    r={"version":VERSION,"run_id":rid,"head_sha":head,"event":"H7","status":"held_source","stage":"robots_fetch",
       "robots_requests":0,"article_requests":0,"model_requests":0,"writer_authorized":False,"publication_authorized":False,"raw_source_archived":False,
       "h9_prior":{"run_id":H9_RUN,"head_sha":H9_HEAD,"artifact_id":H9_ARTIFACT,"payload_sha256":prior.h9.PAYLOAD_PIN,"repeated":False}}
    try:
        r["robots_requests"]+=1;raw,headers=get(ROBOTS)
        r["stage"]="robots_policy";prior.allowed(raw,headers,URL)
        r["stage"]="article_fetch";r["article_requests"]+=1;raw,headers=get(URL)
        r["stage"]="article_bind";r["structural_observation"]=structural_observation(raw,headers)
        b=prior.bind7(raw,headers)
        need(b.event=="H7" and b.payload_sha256==h7.PAYLOAD_PIN and len(b.payload)==4201,"Reviewed payload drift")
        r.update(status="source_bound",stage="complete",view_sha256=h7.VIEW_PIN,payload_sha256=h7.PAYLOAD_PIN,payload_bytes=len(b.payload))
    except HTTPError as e:r.update(status="http_error",reason="http_error",http_status=e.code)
    except (URLError,TimeoutError,OSError):r.update(reason="network_or_timeout")
    except UnicodeError:r.update(reason="decode_failure")
    except RecursionError:r.update(reason="nesting_failure")
    except (ValueError,TypeError,KeyError,prior.prev.prior.source.FeedError) as e:r.update(reason=REASONS.get(str(e),"other_validation_failure"))
    return r

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--output",type=Path);a=p.parse_args()
    if a.self_test:unittest.main(argv=[__file__]);return
    need(a.output is not None,"Output required")
    root=Path(__file__).resolve().parent;prior.pin_code(root)
    need(prior.prev.transport.blob((root/"test_editorial_depth_contrast_source_live.py").read_bytes())=="9428ec803e0d5747eb719f2386b2ce527868e602","Reviewed code drift")
    r=observe(prior.fetch_source,os.environ);a.output.mkdir(mode=0o700,exist_ok=False);prior.prev.adapter.atomic(a.output/"source-summary.json",r)
    print(r["status"],r["stage"],r.get("reason","verified"))
    if r["status"]!="source_bound":raise SystemExit(1)

class Tests(unittest.TestCase):
    def env(self):return prior.Tests().env()
    def simulate(self,raw=b"<p>unreviewed text</p>",headers=None,deny=False):
        seen=[]
        def get(url):
            seen.append(url)
            if url==ROBOTS:return (b"User-agent: *\nDisallow: /" if deny else b"User-agent: *\nDisallow:"),{"Content-Type":"text/plain"}
            return raw,headers or {"Content-Type":"text/html"}
        return observe(get,self.env()),seen
    def test_robots_hold(self):
        r,seen=self.simulate(deny=True);self.assertEqual(seen,[ROBOTS]);self.assertEqual(r["stage"],"robots_policy");self.assertEqual(r["article_requests"],0)
    def test_scope_hold(self):
        r,seen=self.simulate(headers={"Content-Type":"text/html","Cache-Control":"no-store"})
        self.assertEqual(seen,[ROBOTS,URL]);self.assertEqual(r["reason"],"response_scope")
        self.assertTrue(r["structural_observation"]["header_directive_present"])
        self.assertNotIn("visible_root_count",r["structural_observation"])
    def test_layout_hold(self):
        r,seen=self.simulate()
        self.assertEqual((seen,r["reason"],r["structural_observation"]["visible_root_count"]),([ROBOTS,URL],"missing_or_ambiguous_identity",0))
        self.assertNotIn("unreviewed text",str(r));self.assertFalse(r["h9_prior"]["repeated"])
    def test_text_drift(self):
        raw=f'<div class="cec-main-col-width"><h1>{h7.TITLE}</h1><p>different</p><h2>Photos of completed works</h2><p class="pt-5">{h7.REVIEW}</p></div>'.encode()
        r,_=self.simulate(raw);self.assertEqual(r["reason"],"reviewed_text_drift");self.assertFalse(r["structural_observation"]["first_status_digest_match"]);self.assertTrue(r["structural_observation"]["review_match"])
    def test_success_no_model(self):
        from types import SimpleNamespace
        with patch.object(prior,"bind7",return_value=SimpleNamespace(event="H7",payload_sha256=h7.PAYLOAD_PIN,payload=b"x"*4201)):
            r,seen=self.simulate()
        self.assertEqual(r["status"],"source_bound");self.assertEqual(seen,[ROBOTS,URL]);self.assertEqual(r["model_requests"],0);self.assertFalse(r["publication_authorized"])
    def test_unknown_errors_sanitized(self):
        with patch.object(prior,"bind7",side_effect=ValueError("private arbitrary body")):
            r,_=self.simulate()
        self.assertEqual(r["reason"],"other_validation_failure");self.assertNotIn("private arbitrary body",str(r))
    def test_network(self):
        def get(url):raise URLError("private network detail")
        r=observe(get,self.env());self.assertEqual(r["reason"],"network_or_timeout");self.assertNotIn("private network detail",str(r))
    def test_guard(self):
        e=self.env();e["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaises(ValueError):observe(lambda _:None,e)

if __name__=="__main__":main()
