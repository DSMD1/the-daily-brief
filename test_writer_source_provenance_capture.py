"""V58.6.4 experimental same-response capture; offline fixtures only.

No production extractor change. The replay digest binds the decoded HTML (not
wire bytes), metadata and extraction to an immutable capture. It is integrity
evidence, not a cryptographic publisher signature or a truth/completeness check.
"""
import hashlib
import json
import re
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import extract_article as ex
import test_writer_multisource_fresh as multi
import test_writer_heldout_multisource as held
import test_writer_single_event_contract as contract

VERSION = "58.6.4"
METHOD = "same_decoded_page_strict_person"
MAX_PAGE_BYTES = 8_000_000  # decoded UTF-8 bound; read_page has 2MB wire limit.
NAME_EXCLUDE = re.compile(r"\b(bbc|guardian|news|staff|team|reuters|press|agency|afp|associated)\b", re.I)
need = held.need
sha = lambda b: hashlib.sha256(b).hexdigest()


def canonical_digest(value):
    return sha(contract.canonical(value))


def source_metadata(article):
    fields = ("source","title","url","published_at")
    need(all(isinstance(article.get(k),str) and article[k].strip() for k in fields), "Missing article metadata")
    result = {k: article[k] for k in fields}
    need(datetime.fromisoformat(result["published_at"]).tzinfo is not None, "Source publication timezone")
    need(ex.allowed(result["url"]), "Unsupported direct publisher")
    return result


def stamp(value):
    t = datetime.fromisoformat(value)
    need(t.tzinfo is not None, "Capture timezone missing")
    return t.astimezone(timezone.utc).isoformat()


def author_evidence(page, title):
    """Retain only named Person authors on matching structured Article nodes.
    No inference from site names, page text, quoted people or organization authors.
    """
    p = ex.ArticleParser();p.feed(page);p.close()
    matches=[]
    for node in ex.article_nodes(p.jsonld):
        headline = str(node.get("headline",""))
        if not ex.matches(title,headline):continue
        authors=node.get("author",[])
        authors=authors if isinstance(authors,list) else [authors]
        names=set()
        for a in authors:
            if not isinstance(a,dict) or a.get("@type")!="Person":continue
            name=ex.clean(a.get("name",""))
            if 2<=len(name.split())<=8 and 4<=len(name)<=100 and not NAME_EXCLUDE.search(name):
                names.add(name)
        matches.append({"headline":headline,"names":sorted(names)})
    # Multiple matching nodes with different author sets must not be silently unioned.
    sets={tuple(m["names"]) for m in matches}
    if not matches or sets=={()}: return matches,[],"no_matching_named_person"
    if len(sets)!=1:return matches,[],"ambiguous_matching_nodes"
    return matches,list(next(iter(sets))),"named_person"


def derive(article,page,resolved_url,captured_at):
    """Pure extraction from one decoded page. Repeated extraction is deterministic."""
    a=source_metadata(article)
    t=stamp(captured_at)
    need(ex.allowed(resolved_url) and multi.outlet(a["url"])==multi.outlet(resolved_url),"Outlet drift")
    need(isinstance(page,str) and 0<len(page.encode())<=MAX_PAGE_BYTES,"Decoded page bound")
    body,_,status,method=ex.parse_page(page,a,resolved_url)
    record={"version":VERSION,"capture_method":METHOD,"article":a,"resolved_url":resolved_url,
        "captured_at":t,"extract_status":status,"extraction_method":method,
        "page_sha256":sha(page.encode()),"page_bytes":len(page.encode()),
        "body_sha256":None,"body_characters":0,"at_extractor_cap":False,
        "named_bylines":[],"author_evidence":[],"author_status":"not_evaluated",
        "capture_status":"held_"+status,"publication_authorized":False,
        "source_evidence_authorized":False,"semantic_evaluation_complete":False}
    if status=="article":
        need(0<len(body)<=ex.MAX_ARTICLE_CHARS,"Body limit")
        evidence,names,author_status=author_evidence(page,a["title"])
        cap=len(body)>=ex.MAX_ARTICLE_CHARS
        record.update(body_sha256=sha(body.encode()),body_characters=len(body),at_extractor_cap=cap,
                      named_bylines=names,author_evidence=evidence,author_status=author_status,
                      capture_status="held_body_cap" if cap else "provenance_candidate" if names else "held_"+author_status)
    record["capture_sha256"]=canonical_digest(record)
    return record,body if status=="article" else ""


def capture(article,read=None,now=None):
    """Single permitted publisher page traversal using existing guarded reader.
    Return decoded page only for a visible article; blocked pages are not retained.
    Retrieval exceptions fail closed. No network/model call during offline replay.
    """
    a=source_metadata(article)
    read=read or ex.read_page
    now=now or (lambda:datetime.now(timezone.utc).isoformat())
    page,url=read(a["url"])
    record,body=derive(a,page,url,now())
    return record,body,page if record["extract_status"]=="article" else None


def verify(article,record,body,page,expected_capture_sha256):
    """Independent pin is required; record hashes are not authentication signatures."""
    try:
        need(record["capture_sha256"]==expected_capture_sha256,"Wrong capture pin")
        need(record["extract_status"]=="article" and isinstance(page,str),"No archived visible article")
        rebuilt,text=derive(article,page,record["resolved_url"],record["captured_at"])
        need(rebuilt==record and text==body,"Replay mismatch")
        return {"replay_verified":True,"provenance_candidate":rebuilt["capture_status"]=="provenance_candidate",
            "publication_authorized":False}
    except (ValueError,KeyError,TypeError,AttributeError,UnicodeError,RecursionError):
        return {"replay_verified":False,"provenance_candidate":False,"publication_authorized":False}


def pair_candidate(items):
    """Only a provenance screen, never same-event or independent-reporting authority."""
    if len(items)!=2:return False
    a,b=items
    try:
        results=[verify(i["article"],i["record"],i["body"],i["page"],i["pin"]) for i in items]
    except (KeyError,TypeError):return False
    if not all(v["replay_verified"] and v["provenance_candidate"] for v in results):return False
    x,y=a["record"],b["record"]
    return (multi.outlet(x["resolved_url"])!=multi.outlet(y["resolved_url"]) and
            x["body_sha256"]!=y["body_sha256"] and
            not ({s.casefold() for s in x["named_bylines"]}&{s.casefold() for s in y["named_bylines"]}))


class Tests(unittest.TestCase):
    TITLE="Harbor council approves public ferry service"
    AT="2026-12-23T13:00:00+00:00"
    def article(self,url="https://www.bbc.co.uk/news/example"):
        return {"title":self.TITLE,"source":"Example source","url":url,"published_at":"2026-12-23T12:00:00+00:00"}
    def node(self,authors=None,title=None,**extra):
        return {"@type":"NewsArticle","headline":title or self.TITLE,
                "author":authors if authors is not None else {"@type":"Person","name":"Alex Morgan"},**extra}
    def page(self,nodes=None,meta="",body=None):
        paras=body or ["The council approved a public ferry service following a consultation with residents. Officials said the initial service is limited to weekdays.",
            "The proposal includes plans for a later evaluation of passenger use and operating costs before any expansion is considered."]
        return "<html><head>"+meta+"<script type='application/ld+json'>"+json.dumps(nodes if nodes is not None else self.node())+"</script></head><body><article><h1>"+self.TITLE+"</h1>"+"".join("<p>"+s+"</p>" for s in paras)+"</article></body></html>"
    def captured(self,article=None,page=None):
        a=article or self.article();p=page or self.page()
        return capture(a,lambda u:(p,u),lambda:self.AT)
    def verified(self,a,r,b,p):
        return verify(a,r,b,p,r["capture_sha256"])
    def test_one_publisher_read(self):
        a=self.article();p=self.page()
        with patch.object(ex,"read_page",return_value=(p,a["url"])) as read:
            r,b,s=capture(a,now=lambda:self.AT)
        read.assert_called_once_with(a["url"]);self.assertEqual(r["capture_status"],"provenance_candidate")
        self.assertEqual(r["named_bylines"],["Alex Morgan"]);self.assertEqual(s,p)
        self.assertEqual(r["body_sha256"],sha(b.encode()))
    def test_replay_not_network(self):
        a=self.article();r,b,p=self.captured()
        with patch.object(ex,"read_page",side_effect=AssertionError("No refetch")):
            self.assertTrue(self.verified(a,r,b,p)["provenance_candidate"])
    def test_later_changed_page_not_needed(self):
        a=self.article();r,b,p=self.captured()
        self.assertTrue(self.verified(a,r,b,p)["replay_verified"])
        self.assertFalse(self.verified(a,r,b,p.replace("weekdays","weekends"))["replay_verified"])
    def test_body_tamper(self):
        a=self.article();r,b,p=self.captured()
        self.assertFalse(self.verified(a,r,b+" invented",p)["replay_verified"])
    def test_byline_tamper(self):
        a=self.article();r,b,p=self.captured();r["named_bylines"]=["Other Person"]
        self.assertFalse(self.verified(a,r,b,p)["replay_verified"])
    def test_metadata_tamper(self):
        a=self.article();r,b,p=self.captured();a["url"]="https://www.bbc.co.uk/news/other"
        self.assertFalse(self.verified(a,r,b,p)["replay_verified"])
    def test_wrong_pin(self):
        a=self.article();r,b,p=self.captured()
        self.assertFalse(verify(a,r,b,p,"wrong")["replay_verified"])
    def test_no_author_holds(self):
        a=self.article();r,b,p=self.captured(page=self.page(self.node([])))
        self.assertEqual(r["capture_status"],"held_no_matching_named_person")
        self.assertTrue(self.verified(a,r,b,p)["replay_verified"])
        self.assertFalse(self.verified(a,r,b,p)["provenance_candidate"])
    def test_organization_not_person(self):
        r,_,_=self.captured(page=self.page(self.node({"@type":"Organization","name":"Example News"})))
        self.assertEqual(r["named_bylines"],[])
    def test_wrong_article_author(self):
        r,_,_=self.captured(page=self.page(self.node(title="Unrelated stadium event")))
        self.assertEqual(r["named_bylines"],[])
    def test_conflicting_matching_nodes_hold(self):
        r,_,_=self.captured(page=self.page([self.node(),self.node({"@type":"Person","name":"Jamie Lee"})]))
        self.assertEqual(r["capture_status"],"held_ambiguous_matching_nodes")
    def test_duplicate_matching_nodes(self):
        r,_,_=self.captured(page=self.page([self.node(),self.node()]))
        self.assertEqual(r["capture_status"],"provenance_candidate")
    def test_paywall_no_page(self):
        r,b,p=self.captured(page=self.page(self.node(isAccessibleForFree=False)))
        self.assertEqual(r["capture_status"],"held_paywall_declared");self.assertEqual(b,"");self.assertIsNone(p)
    def test_nosnippet_no_page(self):
        r,b,p=self.captured(page=self.page(meta="<meta name='robots' content='nosnippet'>"))
        self.assertEqual(r["capture_status"],"held_nosnippet");self.assertIsNone(p)
    def test_short_body_no_page(self):
        r,b,p=self.captured(page=self.page(body=["Too short."]))
        self.assertEqual(r["capture_status"],"held_insufficient_visible_body");self.assertIsNone(p)
    def test_body_cap_hold(self):
        r,b,p=self.captured(page=self.page(body=["Long paragraph "+"word "*3000,"Another paragraph with relevant detail."]))
        self.assertTrue(r["at_extractor_cap"]);self.assertEqual(r["capture_status"],"held_body_cap")
    def test_outlet_drift(self):
        with self.assertRaises(ValueError):capture(self.article(),lambda u:(self.page(),"https://www.theguardian.com/example"),lambda:self.AT)
    def test_unsupported_url_no_read(self):
        with self.assertRaises(ValueError):capture(self.article("https://example.invalid/"),lambda u: self.fail("read unsupported"),lambda:self.AT)
    def test_reader_failure_fail_closed(self):
        with patch.object(ex,"read_page",side_effect=ValueError("robots_disallowed")):
            with self.assertRaises(ValueError):capture(self.article(),now=lambda:self.AT)
    def item(self,a,r,b,p):
        return {"article":a,"record":r,"body":b,"page":p,"pin":r["capture_sha256"]}
    def test_pair_requires_distinct(self):
        a=self.article();r,b,p=self.captured()
        c=self.article("https://www.theguardian.com/example")
        s,d,q=self.captured(c,self.page(self.node({"@type":"Person","name":"Jamie Lee"}),body=["The council approved the service this week following public debate. It will start on weekdays only.","The officials said they would review passenger demand and costs before adding more routes."]))
        x=self.item(a,r,b,p);y=self.item(c,s,d,q)
        self.assertTrue(pair_candidate([x,y]));self.assertFalse(pair_candidate([x,x]))
        y["pin"]="tampered"
        self.assertFalse(pair_candidate([x,y]))
    def test_same_author_hold(self):
        a=self.article();r,b,p=self.captured()
        c=self.article("https://www.theguardian.com/example");s,d,q=self.captured(c,self.page(body=["The local committee approved the ferry service following discussions with community residents.","Officials say the service will be reviewed after the first phase, with expansion contingent on demand."]))
        self.assertFalse(pair_candidate([self.item(a,r,b,p),self.item(c,s,d,q)]))
    def test_same_body_distinct_authors_hold(self):
        a=self.article();r,b,p=self.captured()
        c=self.article("https://www.theguardian.com/example");s,d,q=self.captured(c,self.page(self.node({"@type":"Person","name":"Jamie Lee"})))
        self.assertEqual(b,d);self.assertFalse(pair_candidate([self.item(a,r,b,p),self.item(c,s,d,q)]))
    def test_unstructured_author_not_authorized(self):
        r,_,_=self.captured(page=self.page(self.node("Alex Morgan")))
        self.assertEqual(r["capture_status"],"held_no_matching_named_person")
    def test_missing_snapshot_hold(self):
        a=self.article();r,b,p=self.captured()
        self.assertFalse(self.verified(a,r,b,None)["replay_verified"])
    def test_no_publication_authority(self):
        r,b,p=self.captured()
        self.assertFalse(r["publication_authorized"]);self.assertFalse(r["source_evidence_authorized"])
        self.assertFalse(self.verified(self.article(),r,b,p)["publication_authorized"])


if __name__=="__main__":
    unittest.main()
