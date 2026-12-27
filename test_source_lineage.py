"""V59.6.10 offline lineage contract; observed metadata, not a live extractor.

Exact publisher-declared direct relationships only. No claim of independent
reporting, event equivalence, source readiness, or Writer authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

VERSION = "59.6.10"
PARENT_SHA256 = "d7f613aec509f4a484a84f51107716e66f1f508b04459ecce59680e6faefe2fa"
RELATIONS = {"translation_of", "republication_of"}
LOCATOR = "reviewed_same_page_explicit_original_link"


def article_url(value):
    # Strict exact identity; no heuristic normalization, redirects or URL fetch.
    if not isinstance(value, str) or not value or len(value) > 2048:
        return False
    if re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return False
    try:
        p = urlsplit(value)
        return (p.scheme == "https" and p.hostname is not None
                and p.netloc == p.hostname and "." in p.hostname
                and p.path not in ("", "/") and not p.query and not p.fragment)
    except ValueError:
        return False


def observations(page, rows):
    """Accept only an already reviewed assertion, never infer from article text.
    Caller must establish same-page observation provenance; this is not authentication.
    """
    if not article_url(page) or not isinstance(rows, list) or len(rows) > 8:
        raise ValueError("invalid observation scope")
    links = set()
    unconfirmed = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid observation")
        target = row.get("original_url")
        relation = row.get("relation")
        if (row.get("page_url") != page or row.get("locator") != LOCATOR
                or row.get("publisher_declared") is not True
                or not isinstance(relation, str) or relation not in RELATIONS or not article_url(target)
                or target == page):
            unconfirmed += 1
            continue
        links.add((relation, target))
    targets = {target for _, target in links}
    # Multiple conflicting original references: hold rather than choose.
    return {"page_url": page,
            "state": "conflicting" if len(targets) > 1 else "declared" if links else "unknown",
            "links": sorted(links), "unconfirmed_observations": unconfirmed}


def compare(a, b):
    """Pair-level provenance only. Unknown earns no independence credit."""
    if a["page_url"] == b["page_url"]:
        status = "same_exact_url"
    elif a["state"] == "conflicting" or b["state"] == "conflicting":
        status = "conflicting_lineage"
    else:
        ab = any(t == b["page_url"] for _, t in a["links"])
        ba = any(t == a["page_url"] for _, t in b["links"])
        shared = {t for _, t in a["links"]} & {t for _, t in b["links"]}
        status = ("conflicting_lineage" if ab and ba else
                  "publisher_declared_same_reporting_family" if ab or ba or shared else "unknown")
    return {"status": status,
            "additional_independent_source_credit": 0 if status in (
                "same_exact_url", "publisher_declared_same_reporting_family") else None,
            "independence_verified": False,
            "event_identity_verified": False,
            "preserve_both_candidates": True,
            "writer_authorized": False, "publication_authorized": False}


def reviewed_link(page, target, relation="translation_of"):
    return dict(page_url=page, original_url=target, relation=relation,
                locator=LOCATOR, publisher_declared=True)


def replay(raw):
    if hashlib.sha256(raw).hexdigest() != PARENT_SHA256:
        raise ValueError("frozen KU145 review hash mismatch")
    d = json.loads(raw)
    if not (d["version"] == "V59.6.9" and d["body_match"] is True
            and d["lineage"]["same_reporting_family"] is True
            and d["lineage"]["disclosure_outside_body"] is True):
        raise ValueError("frozen review identity mismatch")
    a = observations(d["url"], [reviewed_link(d["url"], d["original_url"])])
    b = observations(d["original_url"], [])
    pair = compare(a, b)
    if pair["status"] != "publisher_declared_same_reporting_family":
        raise ValueError("review replay failed")
    return dict(version=VERSION, parent_review_sha256=PARENT_SHA256,
                case="KU145 S1 reviewed English/Spanish pair",
                input_type="frozen human-reviewed publisher declaration, not automatic HTML extraction",
                pair=pair, prior_body_sha256=d["body_sha256"],
                body_validation_preserved=True, live_fetches=0, model_calls=0)


class LineageCases(unittest.TestCase):
    A = "https://a.example/story"
    B = "https://b.example/story"
    C = "https://c.example/story"

    def obs(self, page, *rows):
        return observations(page, list(rows))

    def pair(self, a_rows=(), b_rows=()):
        return compare(self.obs(self.A, *a_rows), self.obs(self.B, *b_rows))

    def test_translation(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.B)])["status"],
                         "publisher_declared_same_reporting_family")

    def test_reverse_direction(self):
        self.assertEqual(self.pair([], [reviewed_link(self.B,self.A)])["status"],
                         "publisher_declared_same_reporting_family")

    def test_explicit_republication(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.B,"republication_of")])[
                         "additional_independent_source_credit"], 0)

    def test_same_url(self):
        a = self.obs(self.A)
        self.assertEqual(compare(a,a)["status"],"same_exact_url")

    def test_unknown_is_not_independent(self):
        p = self.pair()
        self.assertEqual(p["status"],"unknown")
        self.assertIsNone(p["additional_independent_source_credit"])
        self.assertFalse(p["independence_verified"])

    def test_generic_wire_credit_not_exact_relation(self):
        row = reviewed_link(self.A,self.B,"wire_credit")
        self.assertEqual(self.pair([row])["status"],"unknown")

    def test_link_without_declaration(self):
        row = dict(reviewed_link(self.A,self.B),publisher_declared=False)
        self.assertEqual(self.pair([row])["status"],"unknown")

    def test_wrong_scope(self):
        self.assertEqual(self.pair([reviewed_link(self.C,self.B)])["status"],"unknown")

    def test_generic_hreflang_not_proof(self):
        row = dict(reviewed_link(self.A,self.B),locator="hreflang")
        self.assertEqual(self.pair([row])["status"],"unknown")

    def test_conflicting_links(self):
        p = self.pair([reviewed_link(self.A,self.B),reviewed_link(self.A,self.C)])
        self.assertEqual(p["status"],"conflicting_lineage")
        self.assertIsNone(p["additional_independent_source_credit"])

    def test_cyclic_declarations(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.B)],
                                    [reviewed_link(self.B,self.A)])["status"],"conflicting_lineage")

    def test_shared_exact_declared_original(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.C)],
                                    [reviewed_link(self.B,self.C,"republication_of")])["status"],
                         "publisher_declared_same_reporting_family")

    def test_unrelated_originals(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.C)],
                                    [reviewed_link(self.B,self.C+"-different")])["status"],"unknown")

    def test_different_article_url(self):
        self.assertEqual(self.pair([reviewed_link(self.A,self.B+"-2")])["status"],"unknown")

    def test_duplicate_declaration(self):
        r = reviewed_link(self.A,self.B)
        self.assertEqual(len(self.obs(self.A,r,r)["links"]),1)

    def test_invalid_urls(self):
        for target in ("http://b.example/story","https://b.example/",
                       "https://b.example/story?x=1","https://b.example/story#x",
                       "https://user@b.example/story","https://b.example/story path", self.A):
            with self.subTest(target=target):
                self.assertEqual(self.pair([reviewed_link(self.A,target)])["status"],"unknown")

    def test_no_authorization_or_event_merge(self):
        p = self.pair([reviewed_link(self.A,self.B)])
        self.assertTrue(p["preserve_both_candidates"])
        for key in ("writer_authorized","publication_authorized","event_identity_verified","independence_verified"):
            self.assertFalse(p[key])

    def test_parent_drift(self):
        with self.assertRaises(ValueError):
            replay(b"{}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay(args.review.read_bytes()), indent=2))
