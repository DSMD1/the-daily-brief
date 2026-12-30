"""V59.7.8b: read-only H12 admission diagnosis, no model/override/retry.
Original 59.7.8a pair reservation/receipt and exact source guard are unchanged.
"""
import argparse,json,os,re,unittest
from pathlib import Path
from urllib.error import HTTPError,URLError
from unittest.mock import patch

import test_concept_fidelity_h12_source as h12
import test_concept_fidelity_h12_live as live

VERSION="59.7.8b"
src=live.src
need=live.need
# Stable allowlisted guard messages only; never expose arbitrary errors, URLs or text.
GUARDS={
    "Response scope":"response_scope",
    "Page directives":"page_directives",
    "Robots disallowed/unconfirmed":"robots_disallowed_or_unconfirmed",
    "Canonical drift":"canonical_drift",
    "Missing or ambiguous scoped identity":"scope_missing_or_ambiguous",
    "Headline drift":"headline_drift",
    "Author drift":"author_drift",
    "Publication date drift":"publication_date_drift",
    "Visible reporting section drift":"section_drift",
    "Article body layout drift":"body_layout_drift",
    "Paragraph scope drift":"paragraph_scope_drift",
    "Reviewed narrative drift":"narrative_drift",
    "Coalescing drift":"coalescing_drift",
    "Candidate pair drift":"candidate_pair_drift",
    "Frozen pair drift":"frozen_pair_drift",
    "HTML nesting bound":"html_nesting_bound",
    "unexpected_response":"unexpected_response",
    "response_limit":"response_limit",
    "robots_format_unconfirmed":"robots_format_unconfirmed",
    "robots_host_mismatch":"robots_host_mismatch",
}
def classify(exc):
    if isinstance(exc,HTTPError):return {"reason":"http_error","http_status":exc.code}
    if isinstance(exc,URLError):return {"reason":"transport_error"}
    if isinstance(exc,TimeoutError):return {"reason":"timeout"}
    if isinstance(exc,UnicodeError):return {"reason":"decode_failure"}
    if len(exc.args)==1 and isinstance(exc.args[0],str) and exc.args[0] in GUARDS:
        return {"reason":GUARDS[exc.args[0]]}
    return {"reason":"guard_or_local_failure","error_type":type(exc).__name__}
def structural_metadata(raw,headers):
    # Only called after a bind failure, on exactly the same fetched bytes, with
    # the original parse/directive guard. No alternate extraction or authority.
    t=src.parse(raw,headers)
    roots=[n for n in t.root.walk() if n.attrs.get("id")==h12.ROOT and not n.hidden]
    d={"canonical_match":t.canon==[h12.URL],"root_count":len(roots)}
    if len(roots)!=1:return d
    nodes=[n for n in roots[0].walk() if not n.hidden]
    heads=[n for n in nodes if n.tag=="h1" and n.attrs.get("id")=="headline"]
    authors=[n for n in nodes if n.tag=="a" and n.has("author") and n.has("fn")]
    times=[n for n in nodes if n.tag=="time"]
    bodies=[n for n in nodes if n.tag=="div" and n.has("post-content")]
    d.update(headline_count=len(heads),headline_match=len(heads)==1 and heads[0].text()==h12.TITLE,
             author_count=len(authors),author_match=len(authors)==1 and authors[0].text()==h12.AUTHOR,
             time_count=len(times),date_match=len(times)==1 and times[0].attrs.get("datetime")==h12.DATE,
             section_match=any(n.tag=="a" and n.text().lower()=="innovation" for n in nodes),
             body_count=len(bodies))
    if len(bodies)==1:
        children=[n for n in bodies[0].children if isinstance(n,src.Node) and not n.hidden]
        ps=[n for n in children if n.tag=="p"]
        rows=[n.text() for n in ps]
        d.update(direct_child_count=len(children),direct_paragraph_count=len(ps),
                 expected_paragraph_classes=all(n.has("wp-block-paragraph") for n in ps),
                 normalized_chars=sum(map(len,rows)),
                 body_hash_match=h12.prev.text_digest(rows)==h12.ALL_SHA)
    return d
def observe(get,env):
    rid=env.get("GITHUB_RUN_ID","");head=env.get("GITHUB_SHA","")
    need(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REF")=="refs/heads/dev/v58-writer" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and env.get("GITHUB_RUN_ATTEMPT")=="1" and re.fullmatch(r"[0-9]+",rid) and re.fullmatch(r"[a-f0-9]{40}",head),"Dispatch guard")
    report={"version":VERSION,"event":h12.EVENT,"prior_run_id":"52657179183","run_id":rid,"head_sha":head,
            "source_requests":0,"model_requests":0,"writer_authorized":False,"publication_authorized":False,
            "raw_source_archived":False,"status":"held_source","stage":"robots_fetch"}
    try:
        report["source_requests"]+=1;raw,headers=get(h12.ROBOTS)
        report["stage"]="robots_guard";src.allowed(raw,headers,h12.URL)
        report["stage"]="article_fetch";report["source_requests"]+=1;raw,headers=get(h12.URL)
        report["stage"]="article_exact_bind";v,ids,bindings=h12.bind(raw,headers)
        need(tuple(b.payload_sha256 for b in bindings)==h12.PINS,"Frozen pair drift")
        report.update(status="source_bound",stage="complete",view_sha256=h12.VIEW_PIN,payload_sha256=list(h12.PINS))
    except Exception as exc:
        report.update(classify(exc))
        if report["stage"]=="article_exact_bind" and report["reason"] not in ("response_scope","page_directives","decode_failure"):
            try:report["structural_metadata"]=structural_metadata(raw,headers)
            except Exception:pass
    return report
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);args=p.parse_args()
    live.old.pin_code(Path(__file__).resolve().parent)
    os.umask(0o077);args.output.mkdir(mode=0o700,exist_ok=False)
    r=observe(src.fetch_source,os.environ)
    live.old.p.adapter.atomic(args.output/"source-summary.json",r)
    print(r["status"],r["stage"],r.get("reason",""))
    # A held source is a completed diagnostic, not a Writer pass.
if __name__=="__main__":main()
class Tests(unittest.TestCase):
    def env(self):
        return {"GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/dev/v58-writer","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_RUN_ID":"2","GITHUB_SHA":"a"*40}
    def test_robots_hold(self):
        calls=[]
        r=observe(lambda u:(calls.append(u) or (b"User-agent: *\nDisallow: /",{"Content-Type":"text/plain"})),self.env())
        self.assertEqual(calls,[h12.ROBOTS]);self.assertEqual(r["stage"],"robots_guard");self.assertEqual(r["model_requests"],0)
    def test_http_hold(self):
        calls=[]
        def get(u):
            calls.append(u)
            if u==h12.ROBOTS:return b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}
            raise HTTPError(u,403,"Forbidden",{},None)
        r=observe(get,self.env())
        self.assertEqual(calls,[h12.ROBOTS,h12.URL]);self.assertEqual(r["stage"],"article_fetch");self.assertEqual(r["http_status"],403)
    def test_layout_hold(self):
        with patch.object(h12,"bind",side_effect=ValueError("Article body layout drift")):
            r=observe(lambda _: (b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}),self.env())
        self.assertEqual(r["stage"],"article_exact_bind");self.assertEqual(r["reason"],"body_layout_drift")
    def test_success(self):
        from types import SimpleNamespace
        with patch.object(h12,"bind",return_value=(None,[],tuple(SimpleNamespace(payload_sha256=x) for x in h12.PINS))):
            r=observe(lambda _: (b"User-agent: *\nAllow: /",{"Content-Type":"text/plain"}),self.env())
        self.assertEqual(r["status"],"source_bound");self.assertFalse(r["writer_authorized"])
    def test_untrusted_error_not_logged(self):
        self.assertEqual(classify(ValueError("private source text")),{"reason":"guard_or_local_failure","error_type":"ValueError"})
    def test_metadata_no_text(self):
        raw=b'<article id="post-97699"><div class="post-content"><p class="wp-block-paragraph">private body</p></div></article>'
        data=structural_metadata(raw,{"Content-Type":"text/html"})
        self.assertEqual(data["direct_paragraph_count"],1)
        self.assertFalse(data["body_hash_match"])
        self.assertNotIn("private body",json.dumps(data))
    def test_dispatch_guard(self):
        d=self.env();d["GITHUB_RUN_ATTEMPT"]="2"
        with self.assertRaises(ValueError):observe(lambda _:self.fail(),d)
