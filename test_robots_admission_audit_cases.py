"""Synthetic rules only; explicit expectation independent from the legacy parser."""
from collections import Counter
import itertools
import re
import unittest
import test_robots_admission_audit as a
HOST="https://example.test"
TOKEN=a.TOKEN
def raw(*rules,agent="*"):
    return ("User-agent: "+agent+"\n"+"\n".join(rules)+"\n").encode()

MATRIX=(
("unrelated_encoded_rule","Disallow: /f%C3%B6r","/news","allowed"),
("unrelated_unicode_rule","Disallow: /私密","/news","allowed"),
("encoded_unreserved_deny","Disallow: /n%65ws","/news","disallowed"),
("encoded_utf8_deny","Disallow: /caf%C3%A9","/caf%C3%A9","disallowed"),
("query_deny","Disallow: /news?private=1","/news?private=1","disallowed"),
("encoded_target_deny","Disallow: /news","/n%65ws","disallowed"),
("explicit_root_deny","Disallow: /","/news","disallowed"),
("equivalent_tie","Disallow: /news\nAllow: /news","/news","allowed"),
("malformed_escape","Disallow: /bad%Q0","/news","held"),
("query_conflict","Disallow: /news$","/news?x=1","held"),
("directive","Allow: /\nNoAI: true","/news","held"),
("non_equivalent_tie","Allow: /ab*\nDisallow: /a*b","/ab","held"),
("separate_encoded_slash","Disallow: /news%2Fprivate","/news/private","allowed"),
("matching_encoded_slash","Disallow: /news%2Fprivate","/news%2fprivate","disallowed"),
("literal_encoded_wildcard","Disallow: /a%2Ab","/a*b","disallowed"),
("crawl_delay","Allow: /\nCrawl-delay: 10","/news","held"),
)
def report():
    observations=[];changes=Counter()
    for name,rule,path,expected in MATRIX:
        old,new,shadow=a.audit(raw(rule),HOST+path)
        if shadow.status!=expected:raise AssertionError((name,expected,shadow))
        changes[old.status+" -> "+shadow.status]+=1
        observations.append(dict(case=name,legacy=old.status,legacy_reason=old.reason,
                                 candidate=new.status,shadow=shadow.status,shadow_reason=shadow.reason,expected=expected))
    return dict(version=a.VERSION,scope="selected synthetic differential cases, not actual publisher policy or representative estimate",
                cases=len(observations),transitions=dict(changes),observations=observations,source_requests=0,
                model_calls=0,source_ready=False,registry_adopted=False,publication_authorized=False)

class Cases(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(report()["cases"],16)
    def check(self,r,path,status,reason=None,sitemap=False):
        result=a.audit(r,HOST+path,sitemap)
        shadow=result[2];self.assertEqual(shadow.status,status,result)
        if reason:self.assertEqual(shadow.reason,reason,result)
        self.assertFalse(shadow.source_ready);self.assertFalse(shadow.publication_authorized)
        return result
    def test_empty_rule(self):self.check(raw("Disallow:"),"/news","allowed")
    def test_root_denial(self):self.check(raw("Disallow: /"),"/news","disallowed")
    def test_prefix(self):self.check(raw("Disallow: /news"),"/newsletter","disallowed")
    def test_case(self):self.check(raw("Disallow: /News"),"/news","allowed")
    def test_longest_allow(self):self.check(raw("Disallow: /news","Allow: /news/public"),"/news/public/post","allowed")
    def test_longest_deny(self):self.check(raw("Allow: /news","Disallow: /news/private"),"/news/private","disallowed")
    def test_equivalent_tie(self):self.check(raw("Disallow: /news","Allow: /news"),"/news","allowed")
    def test_wildcard_zero(self):self.check(raw("Disallow: /news/*end"),"/news/end","disallowed")
    def test_wildcard_many(self):self.check(raw("Disallow: /news/*end"),"/news/a/b/end","disallowed")
    def test_anchor(self):self.check(raw("Disallow: /news$"),"/news/other","allowed")
    def test_anchor_exact(self):self.check(raw("Disallow: /news$"),"/news","disallowed")
    def test_query_deny(self):
        old,new,shadow=self.check(raw("Disallow: /news?private=1"),"/news?private=1","disallowed")
        self.assertEqual(old.status,"allowed")
    def test_query_anchor_conflict(self):
        old,new,shadow=self.check(raw("Disallow: /news$"),"/news?public=1","held","legacy_disallow_conflict")
        self.assertEqual(new.status,"allowed")
    def test_empty_query_anchor_conflict(self):self.check(raw("Disallow: /news$"),"/news?","held","legacy_disallow_conflict")
    def test_utf8_rule(self):self.check(raw("Disallow: /韓國"),"/%E9%9F%93%E5%9C%8B","disallowed")
    def test_encoded_utf8_rule(self):self.check(raw("Disallow: /caf%C3%A9"),"/café","disallowed")
    def test_lowercase_hex(self):self.check(raw("Disallow: /caf%c3%a9"),"/caf%C3%A9","disallowed")
    def test_encoded_unreserved(self):self.check(raw("Disallow: /n%65ws"),"/news","disallowed")
    def test_unencoded_unreserved_target(self):self.check(raw("Disallow: /news"),"/n%65ws","disallowed")
    def test_encoded_slash_distinction(self):self.check(raw("Disallow: /news%2Fprivate"),"/news/private","allowed")
    def test_encoded_slash_exact(self):self.check(raw("Disallow: /news%2Fprivate"),"/news%2fprivate","disallowed")
    def test_encoded_star_literal(self):
        self.check(raw("Disallow: /a%2Ab"),"/a*b","disallowed")
        self.check(raw("Disallow: /a%2Ab"),"/axxb","allowed")
    def test_encoded_dollar_literal(self):self.check(raw("Disallow: /a%24"),"/a$","disallowed")
    def test_unrelated_encoded_rule(self):
        old,new,shadow=self.check(raw("Disallow: /f%C3%B6r","Disallow: /private"),"/news","allowed")
        self.assertEqual(old.reason,"robots_pattern_unconfirmed")
        self.assertEqual(new.reason,"no_matching_rule")
    def test_unrelated_unicode_rule(self):
        self.check(raw("Disallow: /私密"),"/news","allowed")
    def test_unsupported_malformed_percent(self):self.check(raw("Disallow: /bad%Q0"),"/news","held","malformed_percent")
    def test_malformed_target(self):self.check(raw("Disallow:"),"/news%","held","malformed_percent")
    def test_invalid_rule_no_slash(self):self.check(raw("Disallow: news"),"/news","held","unsupported_pattern")
    def test_mid_anchor(self):self.check(raw("Disallow: /a$b"),"/news","held","nonterminal_anchor")
    def test_exact_agent(self):
        r=raw("Disallow: /")+"\nUser-agent: ".encode()+TOKEN.upper().encode()+b"\nAllow: /news\n"
        self.check(r,"/news","allowed")
    def test_repeat_exact_group(self):
        r=raw("Disallow: /one",agent=TOKEN)+raw("Disallow: /two",agent=TOKEN)
        self.check(r,"/two","disallowed")
    def test_repeat_wildcard(self):
        self.check(raw("Disallow: /one")+raw("Disallow: /two"),"/two","disallowed")
    def test_group_other_record(self):
        r=raw("Disallow: /one","Sitemap: https://example.test/feed.xml","Disallow: /two")
        self.check(r,"/two","disallowed")
    def test_unrelated_group(self):
        self.check(raw("Disallow: /bad%XX",agent="OtherBot")+raw("Disallow:"),"/news","allowed")
    def test_partial_group(self):
        self.check(raw("Disallow: /",agent="TheDailyBrief")+raw("Allow: /"),"/news","held","agent_group_unconfirmed")
    def test_directive_preserved(self):self.check(raw("Allow: /","NoAI: true"),"/news","held","publisher_directive")
    def test_html_response(self):self.check(b"<html>not robots</html>","/news","held","robots_format")
    def test_malformed_or_missing_group(self):self.check(b"Disallow: /","/news","held","robots_format")
    def test_crawl_delay(self):self.check(raw("Allow: /","Crawl-delay: 10"),"/news","held","crawl_delay_unreviewed")
    def test_sitemap_exact_declaration(self):
        self.check(raw("Allow: /","Sitemap: "+HOST+"/feed.xml"),"/feed.xml","allowed",sitemap=True)
        self.check(raw("Allow: /"),"/feed.xml","held","exact_sitemap_not_declared",sitemap=True)
    def test_encoded_control(self):self.check(raw("Disallow: /%00"),"/news","held","encoded_control")
    def test_dot_segment(self):self.check(raw("Allow: /"),"/a/%2E%2E/news","held","dot_segment_target")
    def test_non_equivalent_tie(self):self.check(raw("Allow: /ab*","Disallow: /a*b"),"/ab","held","specificity_tie_unconfirmed")
    def test_legacy_definite_denial_never_overridden(self):
        self.check(raw("Disallow: /news$"),"/news?x=1","held","legacy_disallow_conflict")
    def test_transport(self):
        r=raw("Allow: /")
        for args in (dict(status=403),dict(status=429),dict(status=503),dict(status=200,raw=r,header_directive=True),dict(status=200,raw=r,redirected=True),dict(network_failure=True),dict(status=200)):
            self.assertEqual(a.transport_disposition(HOST+"/news",**args).status,"held")
        self.assertEqual(a.transport_disposition(HOST+"/news",status=404).status,"allowed")
        self.assertEqual(a.transport_disposition(HOST+"/feed.xml",status=404,sitemap=True).status,"held")
        self.assertEqual(a.transport_disposition(HOST+"/news",status=200,raw=r).status,"allowed")
    def test_invalid_target(self):
        for u in ("http://example.test/news","https://user@example.test/news","https://example.test:444/news","https://example.test/news#x","https://example.test/a\\b"):
            self.assertEqual(a.transport_disposition(u,status=200,raw=raw("Allow: /")).status,"held")
    def test_match_exhaustive_tiny_oracle(self):
        checked=0
        for n in range(5):
            for pat in itertools.product(("a","b",None),repeat=n):
                regex="^"+"".join(".*" if p is None else re.escape(p) for p in pat)
                for m in range(5):
                    for target in itertools.product(("a","b"),repeat=m):
                        for anchor in (True,False):
                            self.assertEqual(a.match(pat,target,anchor),bool(re.match(regex+("$" if anchor else ""),"".join(target))), (pat,target,anchor))
                            checked+=1
        self.assertEqual(checked,7502)
if __name__=="__main__":unittest.main()
