"""V60.9 offline REP candidate audit. No HTTP transport, permission grant, or adoption.

RFC 9309 §§2.2.1–2.2.4; stricter project admission remains fail-closed.
Use the unchanged V60.4 crawler identity. Only synthetic inputs in this stage.
"""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit
import test_specialist_discovery as legacy

VERSION="60.9"
TOKEN=legacy.AGENT.split("/")[0].lower()
UNRESERVED=set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
URI_LITERAL=UNRESERVED|set(":/?[]@!&'()+,;=")
HEX=set("0123456789abcdefABCDEF")
AGENT_RE=re.compile(r"[A-Za-z_-]+|\*")
MAX_ENDPOINT=2048
MAX_RULE=2048
MAX_APPLICABLE=512
MAX_TOTAL=32768
MAX_STARS=8

class Uncertain(ValueError):pass
def need(ok,reason):
    if not ok:raise Uncertain(reason)
@dataclass(frozen=True)
class Decision:
    status:str
    reason:str
    matches:int=0
    selected_groups:int=0
    # REP result only, not consent or source readiness.
    publication_authorized:bool=False
    source_ready:bool=False

def normalize(value,pattern=False):
    """Canonical tokens: unreserved percent escapes decode once, others stay encoded.
    Raw UTF-8 becomes percent-encoded bytes. Structural delimiters remain distinct
    from their escaped data counterparts. Patterns carry wildcard as None.
    """
    need(isinstance(value,str) and len(value)<=MAX_RULE,"pattern_or_target_limit")
    anchor=pattern and value.endswith("$")
    if anchor:value=value[:-1]
    out=[];i=0
    while i<len(value):
        c=value[i]
        if c=="%":
            need(i+2<len(value) and all(x in HEX for x in value[i+1:i+3]),"malformed_percent")
            b=int(value[i+1:i+3],16);ch=chr(b)
            need(b>=32 and b!=127,"encoded_control")
            out.append(ch if ch in UNRESERVED else f"%{b:02X}")
            i+=3;continue
        need(not c.isspace() and ord(c)>=32 and ord(c)!=127 and c not in "\\#","unsupported_character")
        if pattern and c=="*":
            if not out or out[-1] is not None:out.append(None)
        elif pattern and c=="$":raise Uncertain("nonterminal_anchor")
        elif c in "*$":out.append(f"%{ord(c):02X}")
        elif c in URI_LITERAL:out.append(c)
        elif ord(c)>127:
            try:out.extend(f"%{b:02X}" for b in c.encode("utf-8"))
            except UnicodeError:raise Uncertain("invalid_unicode")
        else:raise Uncertain("unsupported_character")
        i+=1
    need(sum(x is None for x in out)<=MAX_STARS and len(out)<=MAX_RULE,"pattern_or_target_limit")
    return tuple(out),anchor

def target_tokens(endpoint):
    need(isinstance(endpoint,str) and len(endpoint)<=MAX_ENDPOINT and not any(c.isspace() or ord(c)<32 for c in endpoint) and "\\" not in endpoint and "#" not in endpoint,"invalid_target")
    try:u=urlsplit(endpoint);port=u.port
    except (TypeError,ValueError):raise Uncertain("invalid_target")
    need(u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and port in (None,443),"invalid_target")
    path=u.path or "/"
    raw=path+("?" + u.query if "?" in endpoint else "")
    p,_=normalize(path)
    normalized="".join(p)
    need(not any(x in (".","..") for x in normalized.split("/")),"dot_segment_target")
    return normalize(raw)[0]

def parse(raw,endpoint,sitemap):
    try:text=legacy.decode(raw)
    except (legacy.Hold,UnicodeError):raise Uncertain("robots_format_or_encoding")
    need(not legacy.DIRECTIVE.search(text),"publisher_directive")
    need(not re.search(r"<(?:html|!doctype)",text,re.I),"robots_format")
    groups=[];agents=[];rules=[];seen_rule=False;sitemaps=[]
    for line in text.splitlines():
        data=line.partition("#")[0].strip()
        if not data:continue
        k,sep,v=data.partition(":")
        if not sep:
            # A misspelled/malformed relevant record is not silently authorization.
            if re.match(r"(?i)^(?:user-agent|allow|disallow)\b",data):raise Uncertain("robots_format")
            continue
        k=k.strip().lower();v=v.strip()
        if k=="sitemap":sitemaps.append(v);continue
        if k=="crawl-delay" and v:raise Uncertain("crawl_delay_unreviewed")
        if k=="user-agent":
            need(bool(v),"robots_format")
            if seen_rule:groups.append((agents,rules));agents=[];rules=[];seen_rule=False
            agents.append(v.lower())
        elif k in ("allow","disallow"):
            need(bool(agents),"robots_format")
            seen_rule=True
            if v:rules.append((k,v))
    if agents:groups.append((agents,rules))
    need(bool(groups),"robots_format")
    if sitemap:need(endpoint in sitemaps,"exact_sitemap_not_declared")
    exact=[];wild=[];partial=False
    for ag,rs in groups:
        # Treat invalid identification values as uncertain only if they can affect selection.
        if any((not AGENT_RE.fullmatch(a)) and ("*" in a or TOKEN in a or a in TOKEN) for a in ag):
            raise Uncertain("agent_group_unconfirmed")
        if TOKEN in ag:exact.append(rs)
        if "*" in ag:wild.append(rs)
        if any(a!="*" and a!=TOKEN and a in TOKEN for a in ag):partial=True
    selected=exact or wild
    # Partial-name behavior differs between implementations. No relaxed access.
    if partial and not exact:raise Uncertain("agent_group_unconfirmed")
    return [r for rs in selected for r in rs],len(selected)

def match(pattern,target,anchor):
    """Bounded token glob; a wildcard never splits a percent-encoded octet."""
    i=j=0;star=-1;mark=0
    while j<len(target):
        if i==len(pattern):
            if not anchor:return True
        elif pattern[i] is None:
            star=i;mark=j;i+=1;continue
        elif pattern[i]==target[j]:
            i+=1;j+=1;continue
        if star<0:return False
        mark+=1;j=mark;i=star+1
    while i<len(pattern) and pattern[i] is None:i+=1
    return i==len(pattern)

def evaluate_rules(raw,endpoint,sitemap=False):
    """Separate REP interpretation from transport and legacy conflict review."""
    try:
        target=target_tokens(endpoint)
        rules,ng=parse(raw,endpoint,sitemap)
        need(len(rules)<=MAX_APPLICABLE,"rule_budget")
        hits=[];total=0
        for kind,rawpat in rules:
            need(rawpat.startswith("/"),"unsupported_pattern")
            pat,anchor=normalize(rawpat,True)
            total+=len(pat);need(total<=MAX_TOTAL,"rule_budget")
            if match(pat,target,anchor):
                literals=[x for x in pat if x is not None]
                # Check both normalized octet count and escaped representation count.
                # Also check specificity including wildcard/anchor syntax; uncertainty
                # where these interpretations disagree is not permission.
                syntax=sum(x is None for x in pat)+int(anchor)
                hits.append((kind=="allow",len(literals),sum(len(x) for x in literals),len(literals)+syntax,sum(len(x) for x in literals)+syntax,pat,anchor))
        if not hits:return Decision("allowed","no_matching_rule",0,ng)
        results=[]
        for metric in (1,2,3,4):
            high=max(x[metric] for x in hits)
            strongest=[x for x in hits if x[metric]==high]
            # Equivalent allow/disallow ties prefer allow per standard; non-equivalent
            # equal-score conflicting patterns are conservative uncertainty, not grant.
            kinds={x[0] for x in strongest}
            if len(kinds)>1 and len({(x[5],x[6]) for x in strongest})>1:
                return Decision("held","specificity_tie_unconfirmed",len(hits),ng)
            results.append(any(kinds))
        if len(set(results))>1:return Decision("held","specificity_unconfirmed",len(hits),ng)
        return Decision("allowed" if results[0] else "disallowed","matched_allow" if results[0] else "matched_disallow",len(hits),ng)
    except Uncertain as e:return Decision("held",str(e))

def legacy_result(raw,endpoint,sitemap=False):
    """Offline comparison only; bound historical regex path before invoking."""
    try:
        text=legacy.decode(raw)
        if len(endpoint)>512 or any(len(line)>512 or line.count("*")>2 for line in text.splitlines()) or len(text)>65536:
            return Decision("held","legacy_comparison_budget")
        return Decision("allowed" if legacy.robot_policy(raw,endpoint,sitemap) else "disallowed","legacy_rule")
    except (legacy.Hold,UnicodeError,ValueError) as e:return Decision("held",str(e) if isinstance(e,legacy.Hold) else "legacy_parse_error")

def audit(raw,endpoint,sitemap=False):
    """Return old, candidate, and conservative shadow dispositions.
    A standard candidate can recognize a previously unparseable pattern, but
    never silently override a definite legacy denial or unrelated legacy hold.
    """
    old=legacy_result(raw,endpoint,sitemap)
    new=evaluate_rules(raw,endpoint,sitemap)
    shadow=new
    if new.status=="allowed" and old.status=="disallowed":
        shadow=Decision("held","legacy_disallow_conflict",new.matches,new.selected_groups)
    elif new.status=="allowed" and old.status=="held" and old.reason!="robots_pattern_unconfirmed":
        shadow=Decision("held","legacy_hold_not_resolved",new.matches,new.selected_groups)
    return old,new,shadow

def transport_disposition(endpoint,raw=None,status=None,sitemap=False,header_directive=False,network_failure=False,redirected=False):
    """Synthetic preflight only; preserve project's stricter transport boundary."""
    if network_failure:return Decision("held","network_failure")
    if redirected:return Decision("held","redirect_unconfirmed")
    if header_directive:return Decision("held","header_directive")
    try:target_tokens(endpoint)
    except Uncertain as e:return Decision("held",str(e))
    if status==404 and not sitemap:return Decision("allowed","robots_not_found_404_existing_policy")
    if status!=200 or raw is None:return Decision("held","robots_http_or_response_unconfirmed")
    return audit(raw,endpoint,sitemap)[2]
