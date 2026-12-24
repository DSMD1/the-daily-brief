"""V58.6.6 offline provenance diagnostics; no change to source acceptance.
All real evidence comes from the two previously archived, pinned permitted pages.
No HTTP, no model, no raw page/body/name in the public report.
"""
import argparse
import gzip
import json
import re
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import test_writer_integrated_provenance_acquisition as acq
import test_writer_source_provenance_capture as prov

VERSION="58.6.6"
INPUT_VERSION="58.6.5b"
MANIFEST_PIN="75e32876e8db942c120ef117be3bd377a286aa5cab417747a8e9af99bc55424f"
ex, need = acq.ex, acq.need
META_FIELDS={"author","article:author","sailthru.author","parsely-author"}


class PageMeta(HTMLParser):
    def __init__(self):
        super().__init__(); self.directives=set(); self.author_meta={}; self.canonical=set(); self.og_title=set(); self.og_url=set()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="meta":
            name=(a.get("name") or "").lower(); key=(a.get("property") or name).lower(); val=(a.get("content") or "").strip()
            if name in ("robots","googlebot","dailybriefreader"):
                for directive in ("noarchive","nosnippet"):
                    if re.search(r"\b"+directive+r"\b",val,re.I): self.directives.add("meta_"+directive)
            if key in META_FIELDS and val: self.author_meta.setdefault(key,set()).add(val)
            if key=="og:title" and val:self.og_title.add(val)
            if key=="og:url" and val:self.og_url.add(val)
        if tag=="link" and "canonical" in (a.get("rel") or "").lower().split() and a.get("href"):
            self.canonical.add(a["href"].strip())


def parse_meta(page):
    p=PageMeta(); p.feed(page); p.close(); return p


def directive_reasons(headers,page):
    """Reasons only; exactly the existing conservative archive gate semantics."""
    h={k.lower():v for k,v in headers.items()}
    reasons=set(parse_meta(page).directives)
    for directive in ("noarchive","nosnippet"):
        if re.search(r"\b"+directive+r"\b",h.get("x-robots-tag",""),re.I): reasons.add("header_"+directive)
    if re.search(r"\bno-store\b",h.get("cache-control",""),re.I): reasons.add("header_no_store")
    return sorted(reasons)


def norm(s): return ex.clean(s).casefold()
def graph_nodes(obj):
    if isinstance(obj,list):
        for x in obj: yield from graph_nodes(x)
    elif isinstance(obj,dict):
        yield obj
        if "@graph" in obj:yield from graph_nodes(obj["@graph"])


def individual(name,excluded):
    if not isinstance(name,str):return ""
    n=ex.clean(name)
    if not (2<=len(n.split())<=8 and 4<=len(n)<=100):return ""
    if prov.NAME_EXCLUDE.search(n) or norm(n) in excluded:return ""
    # No URL, comma/semicolon-separated lists or digits; conservative diagnostic.
    if any(ch in n for ch in ("@",":","/",",",";","&")) or any(ch.isdigit() for ch in n):return ""
    return n


def diagnostic(article,page,resolved_url):
    """Same-page strict author evidence only; never grants source authority."""
    result={"status":"held","methods":[],"individual_count":0,"baseline_status":"not_evaluated",
            "metadata_fields":0,"source_evidence_authorized":False,"publication_authorized":False,
            "independent_reporting_verified":False,"writer_authorized":False}
    if not ex.allowed(resolved_url) or acq.multi.outlet(article["url"])!=acq.multi.outlet(resolved_url):
        result["status"]="held_outlet";return result
    if len(page.encode())>prov.MAX_PAGE_BYTES:
        result["status"]="held_page_bound";return result
    body,_,status,_=ex.parse_page(page,article,resolved_url)
    if status!="article" or len(body)>=ex.MAX_ARTICLE_CHARS:
        result["status"]="held_body_or_identity";return result
    _,_,baseline=prov.author_evidence(page,article["title"]);result["baseline_status"]=baseline
    if baseline=="ambiguous_matching_nodes":
        result["status"]="held_conflicting_article_author";return result
    p=ex.ArticleParser();p.feed(page);p.close()
    m=parse_meta(page)
    if m.directives:
        result["status"]="held_archive_directive";return result
    expected=norm(article["title"])
    allowed_og={expected}
    # Exact site-name decoration is not a different headline when both URL
    # identifiers bind to the same article. No fuzzy trimming.
    if m.canonical==m.og_url=={resolved_url}:
        allowed_og.add(expected+" | "+norm(article["source"]))
    og_matches=bool(m.og_title) and {norm(x) for x in m.og_title}<=allowed_og
    if (m.canonical and m.canonical!={resolved_url}) or (m.og_url and m.og_url!={resolved_url}) or (m.og_title and not og_matches):
        result["status"]="held_page_identity_conflict";return result
    nodes=list(graph_nodes(p.jsonld))
    matching=[n for n in ex.article_nodes(p.jsonld) if ex.matches(article["title"],str(n.get("headline","")))]
    # Require exact normalized title, never merely approximate matching for this new method.
    if not matching or any(norm(n.get("headline",""))!=norm(article["title"]) for n in matching):
        result["status"]="held_article_identity";return result
    excludes={norm(article["source"]),norm(acq.multi.outlet(resolved_url))}
    for n in nodes:
        if n.get("@type") in ("Organization","NewsMediaOrganization","WebSite") and n.get("name"):
            excludes.add(norm(n["name"]))
    # Explicit author links only. No recursive traversal into RelatedArticle/author cards.
    resolved=[]; methods=set(); unresolved=False
    for n in matching:
        authors=n.get("author",[]);authors=authors if isinstance(authors,list) else [authors]
        names=set()
        for a in authors:
            if not isinstance(a,dict):unresolved=True;continue
            if a.get("@type")=="Person" and a.get("name"):
                name=individual(a["name"],excludes)
                refs=[x for x in nodes if a.get("@id") and x.get("@id")==a["@id"] and len(x)>1]
                if name and all(x.get("@type")=="Person" and norm(individual(x.get("name"),excludes))==norm(name) for x in refs):
                    names.add(norm(name));methods.add("inline_person")
                else:unresolved=True
                continue
            ref=a.get("@id")
            if ref and set(a)=={"@id"}:
                refs=[x for x in nodes if x.get("@id")==ref and len(x)>1]
                # Reject conflict, missing type/name, duplicate nodes with inconsistent identity.
                if refs and all(x.get("@type")=="Person" for x in refs):
                    valid={individual(x.get("name"),excludes) for x in refs}
                    if "" not in valid and len({norm(v) for v in valid})==1:
                        names.add(norm(next(iter(valid))));methods.add("same_page_graph_person");continue
            unresolved=True
        resolved.append(frozenset(names))
    if len(set(resolved))!=1:
        result["status"]="held_conflicting_article_author";return result
    names=set(resolved[0])
    # Article metadata is only considered if canonical and OG title explicitly match.
    meta_bound=m.canonical=={resolved_url} and og_matches
    result["metadata_fields"]=len(m.author_meta) if meta_bound else 0
    metadata=set();meta_bad=False
    if meta_bound:
        for values in m.author_meta.values():
            for v in values:
                n=individual(v,excludes)
                if n:metadata.add(norm(n))
                else:meta_bad=True
        if meta_bad or (metadata and names and metadata!=names) or len(metadata)>1:
            result["status"]="held_conflicting_or_nonindividual_metadata";return result
    if names and not unresolved:
        if metadata==names:methods.add("article_bound_metadata_corroboration")
        result.update(status="diagnostic_named_person",methods=sorted(methods),individual_count=len(names))
    elif not names and not unresolved and len(metadata)==1 and len(m.author_meta)>=2:
        # Metadata-only is an observation, NOT a confirmed Person or acceptance.
        result.update(status="diagnostic_metadata_only",methods=["consistent_article_bound_metadata"],individual_count=1)
    elif not names and len(metadata)==1 and len(m.author_meta)>=2:
        # Unresolved structured evidence must not be overridden.
        result.update(status="held_unresolved_structured_author",methods=["consistent_article_bound_metadata_observed"])
    else:result["status"]="held_missing_or_nonindividual_author"
    return result


def run(folder,out):
    p=Path(folder)
    m=acq.read_manifest(p,MANIFEST_PIN)
    need(m["run_id"]=="51551185572" and m["version"]==INPUT_VERSION,"Unexpected archive")
    with patch.object(acq,"VERSION",INPUT_VERSION):
        need(acq.verify_archive(p),"Archive incomplete")
    obs=json.loads((p/"fresh-acquisition.json").read_text())
    rows=[r for r in obs["rows"] if r.get("archive")]
    need([r["candidate_id"] for r in rows]==["M03-S2","M04-S2"],"Archived source census")
    results=[]
    for r in rows:
        a=r["archive"]
        with gzip.open(p/a["filename"],"rb") as f:page=f.read(prov.MAX_PAGE_BYTES+1).decode()
        need(prov.verify(r["article"],r["capture"],r["text"],page,a["capture_pin"])["replay_verified"],"Capture replay")
        d=diagnostic(r["article"],page,r["resolved_url"])
        results.append({"candidate_id":r["candidate_id"],"outlet":acq.multi.outlet(r["resolved_url"]),**d})
    report={"version":VERSION,"pinned_archive_sha256":MANIFEST_PIN,"results":results,
            "archived_page_count":len(rows),"historical_archive_directive_holds":obs["metrics"]["status_counts"]["archive_directive_hold"],
            "historical_directive_reason_known":False,"gemini_api_requests":0,"publisher_requests":0,
            "production_modified":False,"policy_change_authorized":False,"independent_reporting_verified":False,
            "source_evidence_authorized":False,"publication_authorized":False,"writer_authorized":False}
    Path(out).write_text(json.dumps(report,indent=2)+"\n")
    print("Pinned archive replay and provenance diagnostics complete; no publisher/model requests")


class Tests(unittest.TestCase):
    def setUp(self):
        self.f=prov.Tests(); self.a=self.f.article()
        self.ref="https://www.bbc.co.uk/#/person/example"
    def meta(self,author="Alex Morgan",title=None,canonical=None):
        url=canonical or self.a["url"]; title=title or self.a["title"]
        return (f'<link rel="canonical" href="{url}"><meta property="og:url" content="{url}">'
                f'<meta property="og:title" content="{title}"><meta name="author" content="{author}">'
                f'<meta name="parsely-author" content="{author}">')
    def graph(self,items=None):
        return {"@graph":[self.f.node({"@id":self.ref}),*(items if items is not None else [{"@id":self.ref,"@type":"Person","name":"Alex Morgan"}])]}
    def result(self,nodes=None,meta="",body=None):
        d=diagnostic(self.a,self.f.page(nodes,meta,body),self.a["url"])
        for k in ("source_evidence_authorized","publication_authorized","independent_reporting_verified","writer_authorized"):self.assertFalse(d[k])
        return d
    def test_inline(self):self.assertEqual(self.result()["methods"],["inline_person"])
    def test_graph(self):self.assertEqual(self.result(self.graph())["methods"],["same_page_graph_person"])
    def test_corroboration(self):
        d=self.result(self.graph(),self.meta());self.assertEqual(d["status"],"diagnostic_named_person")
        self.assertIn("article_bound_metadata_corroboration",d["methods"])
    def test_exact_publisher_suffix(self):
        self.assertEqual(self.result(self.graph(),self.meta(title=self.a["title"]+" | "+self.a["source"]))["status"],"diagnostic_named_person")
    def test_arbitrary_suffix_rejected(self):
        self.assertEqual(self.result(self.graph(),self.meta(title=self.a["title"]+" | other story"))["status"],"held_page_identity_conflict")
    def test_generic_publisher(self):
        self.assertEqual(self.result(self.f.node({"@type":"Person","name":self.a["source"]}))["individual_count"],0)
    def test_unrelated_graph_person(self):
        self.assertEqual(self.result(self.graph([{"@id":"other","@type":"Person","name":"Alex Morgan"}]))["individual_count"],0)
    def test_graph_id_conflict(self):
        d=self.result(self.graph([{"@id":self.ref,"@type":"Person","name":"Alex Morgan"},{"@id":self.ref,"@type":"Person","name":"Jordan Smith"}]))
        self.assertEqual(d["individual_count"],0)
    def test_graph_organization(self):
        self.assertEqual(self.result(self.graph([{"@id":self.ref,"@type":"Organization","name":"Alex Morgan"}]))["individual_count"],0)
    def test_inline_ref_conflict(self):
        d=self.result({"@graph":[self.f.node({"@id":self.ref,"@type":"Person","name":"Alex Morgan"}),{"@id":self.ref,"@type":"Person","name":"Jordan Smith"}]})
        self.assertEqual(d["individual_count"],0)
    def test_graph_unresolved_meta_does_not_override(self):
        self.assertEqual(self.result(self.graph([]),self.meta())["status"],"held_unresolved_structured_author")
    def test_metadata_only(self):
        d=self.result(self.f.node([]),self.meta());self.assertEqual(d["status"],"diagnostic_metadata_only")
    def test_metadata_without_binding(self):
        self.assertEqual(self.result(self.f.node([]),'<meta name="author" content="Alex Morgan"><meta name="parsely-author" content="Alex Morgan">')["individual_count"],0)
    def test_metadata_conflict(self):
        self.assertEqual(self.result(self.graph(),self.meta("Jordan Smith"))["status"],"held_conflicting_or_nonindividual_metadata")
    def test_unrelated_card_ignored(self):
        page=self.f.page(self.f.node([])).replace("</article>",'</article><div class="author-card">Alex Morgan</div>')
        self.assertEqual(diagnostic(self.a,page,self.a["url"])["individual_count"],0)
    def test_wrong_canonical(self):
        self.assertEqual(self.result(self.graph(),self.meta(canonical="https://www.bbc.co.uk/news/other"))["status"],"held_page_identity_conflict")
    def test_headline_mismatch(self):
        self.assertEqual(self.result(self.f.node(title="Unrelated stadium opens today"))["individual_count"],0)
    def test_fuzzy_article_not_exact(self):
        d=self.result(self.f.node(title=self.a["title"]+" today"));self.assertEqual(d["status"],"held_article_identity")
    def test_paywall(self):
        self.assertEqual(self.result(self.f.node(isAccessibleForFree=False))["status"],"held_body_or_identity")
    def test_archive_disallow(self):
        self.assertEqual(self.result(self.graph(),'<meta name="robots" content="noarchive">')["status"],"held_archive_directive")
    def test_directive_distinctions(self):
        self.assertEqual(directive_reasons({"X-Robots-Tag":"noarchive, nosnippet","Cache-Control":"no-store"},'<meta name="robots" content="noarchive">'),
                         ["header_no_store","header_noarchive","header_nosnippet","meta_noarchive"])
    def test_gate_equivalence(self):
        b=acq.Budget()
        for h in ({},{"x-robots-tag":"noarchive"},{"x-robots-tag":"nosnippet"},{"cache-control":"no-store"},{"cache-control":"max-age=60"}):
            for meta in ("",'<meta name="robots" content="nosnippet">','<meta name="googlebot" content="noarchive">','<meta name="unrelated" content="noarchive">'):
                page=self.f.page(meta=meta);b.last_headers[self.a["url"]]=h
                self.assertEqual(not directive_reasons(h,page),b.permits_archive(self.a["url"],page))
    def test_no_network(self):
        with patch.object(ex,"read_page",side_effect=AssertionError("network")),patch.object(ex,"fetch_once",side_effect=AssertionError("network")):
            self.assertEqual(self.result(self.graph())["status"],"diagnostic_named_person")
    def test_no_names_in_output(self):
        self.assertNotIn("Alex Morgan",json.dumps(self.result(self.graph(),self.meta())))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--archive");p.add_argument("--output")
    args=p.parse_args()
    if args.self_test:unittest.main(argv=[__file__])
    else:
        need(bool(args.archive and args.output),"Pinned archive and output required")
        run(args.archive,args.output)
