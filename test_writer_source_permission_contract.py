"""V58.6.8 offline research prototype. Synthetic fixtures only.
No network, model, archive access, production authorization or content file I/O.
The policy records are test assumptions, not publisher permissions.
"""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import unittest

VERSION = "58.6.8"
OPS = ("retrieve", "transient", "full_retention", "minimal_retention",
       "model_transfer", "provider_data_use", "derived_publication")
STATES = ("permitted", "blocked", "unknown")
# Conservative technical holds remain independent of rights.
RETENTION_FLAGS = {"header_noarchive", "meta_noarchive", "header_no_store"}
ACCESS_FLAGS = {"header_nosnippet", "meta_nosnippet", "access_denied", "paywall"}
KNOWN_FLAGS = RETENTION_FLAGS | ACCESS_FLAGS
PROVIDER = "synthetic-provider/test-terms-v1"

@dataclass(frozen=True)
class Policy:
    source: str
    channel: str
    evidence_ref: str
    valid_from: int
    valid_until: int
    permissions: tuple
    retention_seconds: int = 0
    provider: str = ""
    synthetic: bool = True

    def allows(self, op, source, channel, now):
        # No caller-supplied blanket permission, inherited host, or implicit grant.
        return (
            self.synthetic is True and self.source == source and self.channel == channel
            and bool(self.evidence_ref) and type(now) is int
            and type(self.valid_from) is int and type(self.valid_until) is int
            and self.valid_from <= now < self.valid_until
            and len(self.permissions) == len(OPS)
            and all(s in STATES for s in self.permissions)
            and self.permissions[OPS.index(op)] == "permitted"
        )

def decision(policy, source, channel, now, flags=(), provider=""):
    allows = lambda op: policy.allows(op, source, channel, now)
    flags = set(flags)
    accessible = not (flags & ACCESS_FLAGS or flags - KNOWN_FLAGS)
    retrieval = allows("retrieve") and accessible
    transient = retrieval and allows("transient")
    retention = (
        transient and not flags & RETENTION_FLAGS
        and type(policy.retention_seconds) is int and policy.retention_seconds > 0
    )
    # Both lanes require their own affirmative storage scope. Full replay also
    # requires the metadata scope, used to bind source/channel/session and expiry.
    minimal = retention and allows("minimal_retention")
    full = minimal and allows("full_retention")
    lane = "full_replay" if full else "minimal_audit" if minimal else "held"
    transfer = (
        transient and bool(provider) and provider == policy.provider
        and allows("model_transfer") and allows("provider_data_use")
    )
    return {"retrieval": retrieval, "transient": transient, "lane": lane,
            "model_transfer_scope": transfer,
            "derived_publication_scope": transient and allows("derived_publication"),
            "production_authorized": False}

@dataclass(frozen=True)
class Session:
    source: str
    channel: str
    session_id: str
    started: int
    body: str
    flags: tuple = ()

def validate(session, policy, quote, now, session_id, provider=""):
    """Same-session exact excerpt check, NOT semantic/factual verification."""
    d = decision(policy, session.source, session.channel, now, session.flags, provider)
    matched = bool(d["transient"] and session.session_id and session.session_id == session_id
                   and type(session.started) is int and policy.valid_from <= session.started <= now
                   and isinstance(quote, str) and quote.strip()
                   and isinstance(session.body, str) and quote in session.body)
    retention_live = d["lane"] != "held" and now < min(session.started + policy.retention_seconds, policy.valid_until) if matched else False
    return {**d, "exact_excerpt_match": matched,
            "writer_candidate": matched and d["model_transfer_scope"] and retention_live,
            "publication_authorized": False, "semantic_verified": False}

def evidence(session, policy, quote, now, session_id):
    result = validate(session, policy, quote, now, session_id)
    if not result["exact_excerpt_match"] or result["lane"] == "held":
        return None
    expires = min(session.started + policy.retention_seconds, policy.valid_until)
    if now >= expires:
        return None
    # Audit record intentionally contains no excerpt, raw source or body digest.
    record = {"lane": result["lane"], "source": session.source, "channel": session.channel,
              "session_id": session.session_id, "expires": expires,
              "evidence_ref": policy.evidence_ref, "started": session.started,
              "excerpt_check": "matched_in_session", "semantic_verified": False}
    if result["lane"] == "full_replay":
        record.update(body=session.body, body_sha256=sha256(session.body.encode()).hexdigest())
    return record

def replay(record, policy, now, quote, source, channel, session_id):
    """Exact synthetic body replay, not proof of external origin or factual truth."""
    if not isinstance(record, dict) or record.get("lane") != "full_replay":
        return False
    if (not decision(policy, source, channel, now)["lane"] == "full_replay"
        or (record.get("source"), record.get("channel"), record.get("session_id")) !=
           (source, channel, session_id) or not session_id
        or record.get("evidence_ref") != policy.evidence_ref
        or type(record.get("started")) is not int or type(record.get("expires")) is not int
        or not policy.valid_from <= record["started"] <= now < record["expires"]
        or record["expires"] != min(record["started"] + policy.retention_seconds, policy.valid_until)):
        return False
    body = record.get("body")
    return (isinstance(body, str) and isinstance(quote, str) and bool(quote.strip())
            and record.get("body_sha256") == sha256(body.encode()).hexdigest() and quote in body)

def fixture(**kwargs):
    p = Policy("fixture-owner", "owned-text", "synthetic-grant-v1", 0, 200,
               ("permitted",) * len(OPS), 30, PROVIDER)
    return replace(p, **kwargs)

def scope(policy, op, value):
    perms = list(policy.permissions)
    perms[OPS.index(op)] = value
    return replace(policy, permissions=tuple(perms))

class Tests(unittest.TestCase):
    def setUp(self):
        self.p = fixture()
        self.s = Session("fixture-owner", "owned-text", "session-1", 10,
                         "The fictional harbor opened at noon. Three blue boats arrived.")
        self.q = "Three blue boats arrived."

    def d(self, p=None, **kw):
        return decision(p or self.p, kw.pop("source", self.s.source),
                        kw.pop("channel", self.s.channel), kw.pop("now", 11), **kw)
    def e(self, p=None, s=None, **kw):
        return evidence(s or self.s, p or self.p, kw.pop("quote", self.q),
                        kw.pop("now", 11), kw.pop("session_id", self.s.session_id))
    def r(self, record, p=None, **kw):
        return replay(record, p or self.p, kw.pop("now", 12), kw.pop("quote", self.q),
                      kw.pop("source", self.s.source), kw.pop("channel", self.s.channel),
                      kw.pop("session_id", self.s.session_id))

    def test_full(self):
        self.assertEqual(self.d()["lane"], "full_replay")
        self.assertTrue(self.r(self.e()))
    def test_unknown_all(self):
        d = self.d(fixture(permissions=("unknown",)*len(OPS)))
        self.assertFalse(d["retrieval"]); self.assertEqual(d["lane"], "held")
    def test_blocked_retrieve(self):
        self.assertFalse(self.d(scope(self.p,"retrieve","blocked"))["transient"])
    def test_transient_not_inferred(self):
        self.assertEqual(self.d(scope(self.p,"transient","unknown"))["lane"],"held")
    def test_missing_evidence(self):
        self.assertFalse(self.d(fixture(evidence_ref=""))["retrieval"])
    def test_real_source_not_approved(self):
        self.assertFalse(self.d(fixture(synthetic=False))["retrieval"])
    def test_source_mismatch(self):
        self.assertFalse(self.d(source="other-owner")["retrieval"])
    def test_channel_mismatch(self):
        self.assertFalse(self.d(channel="rss")["retrieval"])
    def test_expired_policy(self):
        self.assertFalse(self.d(now=200)["retrieval"])
    def test_future_policy(self):
        self.assertFalse(self.d(now=-1)["retrieval"])
    def test_malformed_status(self):
        self.assertFalse(self.d(fixture(permissions=("yes",)*len(OPS)))["retrieval"])
    def test_minimal_only(self):
        p=scope(self.p,"full_retention","blocked"); record=self.e(p)
        self.assertEqual(record["lane"],"minimal_audit")
        self.assertEqual(set(record), {"lane","source","channel","session_id","expires",
                                      "evidence_ref","started","excerpt_check","semantic_verified"})
        self.assertNotIn(self.q,json.dumps(record)); self.assertFalse(self.r(record,p))
    def test_minimal_permission_not_inferred(self):
        self.assertIsNone(self.e(scope(self.p,"minimal_retention","unknown")))
    def test_zero_retention(self):
        self.assertIsNone(self.e(fixture(retention_seconds=0)))
    def test_directives(self):
        for flag in RETENTION_FLAGS:
            with self.subTest(flag=flag):
                self.assertEqual(self.d(flags=(flag,))["lane"],"held")
                self.assertIsNone(self.e(s=replace(self.s,flags=(flag,))))
    def test_access_flags(self):
        for flag in ACCESS_FLAGS | {"unrecognized_directive"}:
            with self.subTest(flag=flag):
                self.assertFalse(self.d(flags=(flag,))["transient"])
    def test_no_flags_not_permission(self):
        self.assertEqual(self.d(scope(self.p,"full_retention","unknown"))["lane"],"minimal_audit")
    def test_model_scope_independent(self):
        for op in ("model_transfer","provider_data_use"):
            with self.subTest(op=op):
                self.assertFalse(self.d(scope(self.p,op,"unknown"),provider=PROVIDER)["model_transfer_scope"])
    def test_provider_mismatch(self):
        self.assertFalse(self.d(provider="other-provider")["model_transfer_scope"])
        self.assertFalse(self.d()["model_transfer_scope"])
    def test_publication_independent(self):
        d=self.d(scope(self.p,"derived_publication","blocked"),provider=PROVIDER)
        self.assertTrue(d["model_transfer_scope"]); self.assertFalse(d["derived_publication_scope"])
    def test_wrong_quote(self):
        self.assertIsNone(self.e(quote="Three red boats arrived."))
        self.assertIsNone(self.e(quote=" "))
    def test_wrong_session(self):
        self.assertIsNone(self.e(session_id="session-2"))
    def test_future_session(self):
        self.assertIsNone(self.e(s=replace(self.s,started=12)))
    def test_expiry(self):
        record=self.e()
        self.assertEqual(record["expires"],40)
        self.assertFalse(self.r(record,now=40))
        self.assertIsNone(self.e(now=40))
    def test_expired_never_writer_candidate(self):
        d=validate(self.s,self.p,self.q,40,self.s.session_id,PROVIDER)
        self.assertFalse(d["writer_candidate"])
    def test_expiry_capped_by_policy(self):
        p=fixture(valid_until=20)
        self.assertEqual(self.e(p)["expires"],20)
        self.assertFalse(self.r(self.e(p),p,now=20))
    def test_hash_only_not_replay(self):
        record=self.e(); del record["body"]
        self.assertFalse(self.r(record))
    def test_tamper(self):
        record=self.e(); record["body"]+=" Altered."
        self.assertFalse(self.r(record))
    def test_replay_context(self):
        record=self.e()
        self.assertFalse(self.r(record,source="other"))
        self.assertFalse(self.r(record,channel="rss"))
        self.assertFalse(self.r(record,session_id="other"))
        self.assertFalse(self.r(record,fixture(evidence_ref="other")))
    def test_replay_expiry_tamper(self):
        record=self.e(); record["expires"]=99
        self.assertFalse(self.r(record,now=41))
    def test_replay_revoked(self):
        self.assertFalse(self.r(self.e(),scope(self.p,"full_retention","blocked")))
    def test_not_semantic_or_production_authority(self):
        d=validate(self.s,self.p,self.q,11,self.s.session_id,PROVIDER)
        self.assertTrue(d["writer_candidate"])
        self.assertFalse(d["semantic_verified"]); self.assertFalse(d["publication_authorized"])
        self.assertFalse(d["production_authorized"])
    def test_held_never_writer_candidate(self):
        s=replace(self.s,flags=("meta_noarchive",))
        d=validate(s,self.p,self.q,11,s.session_id,PROVIDER)
        self.assertTrue(d["exact_excerpt_match"])
        self.assertFalse(d["writer_candidate"])

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path);args=p.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    summary={"version":VERSION,"scope":"synthetic_offline_only","tests":result.testsRun,
             "failures":len(result.failures),"errors":len(result.errors),
             "publisher_requests":0,"model_requests":0,"archive_reads":0,
             "body_files_written":0,"production_authorized":False,
             "actual_source_permissions_verified":False,"semantic_quality_verified":False}
    if args.output:
        with args.output.open("x",encoding="utf-8") as f: json.dump(summary,f,indent=2); f.write("\n")

if __name__=="__main__":main()
