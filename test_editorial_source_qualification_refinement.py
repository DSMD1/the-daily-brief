"""V60.33c offline shadow qualification; no network, provider or production pathway."""
import copy
import re
import html
from urllib.parse import urlsplit
import test_editorial_alias_regression as previous

p,h,require=previous.p,previous.h,previous.require
VERSION="60.33c"
HOSTS={"defector":"defector.com","techcrunch":"techcrunch.com","thekmeal_hiphop":"thekmeal.com","hypebeast_fashion":"hypebeast.com"}
# Exact, observed branded descriptor, not a general rule for arbitrary taglines.
TAGLINE="thekmeal - the best of korean music, entertainment and lifestyle"
QUOTE_MAP=str.maketrans({"‘":"'","’":"'","“":'"',"”":'"'})
QUOTE_ENTITY=re.compile(r"&#(?:0*(?:8216|8217|8220|8221|39|34)|[xX]0*(?:2018|2019|201[cCdD]|27|22));|&(?:lsquo|rsquo|ldquo|rdquo|apos|quot);")

def typography(value,schema=False):
    if not h.safe(value):return value
    if schema:value=QUOTE_ENTITY.sub(lambda m:html.unescape(m.group()),value)
    return h.norm(value).translate(QUOTE_MAP)

def aliases(c,names,bound):
    # A descriptive OG name never establishes identity by itself, nor a suffix alias.
    # Require an independent exact OG publisher name on the same page.
    exact=any(h.safe(n) and h.norm(n).casefold()=="thekmeal" for n in names)
    tagged=(c["route"]=="thekmeal_hiphop" and urlsplit(c["url"]).netloc=="thekmeal.com" and exact)
    replaced=[n for n in names if not(tagged and h.safe(n) and h.norm(n).casefold()==TAGLINE)]
    brand,status,provenance=previous.resolve(c,replaced,bound)
    return brand,status,len(names)-len(replaced),provenance

def compare(chosen,declared,brand):
    # Never normalize away multiple/hidden/malformed H1s or change the desk title.
    strict=h.decide(chosen,declared,brand)
    if strict["headline_reason"]!="unresolved_declared_conflict":return strict
    if chosen.malformed or not chosen.rows or any(not h.safe(x[0]) for x in chosen.rows) or len({h.norm(x[0]) for x in chosen.rows})!=1:return strict
    proxy=copy.copy(chosen);proxy.rows=[(typography(t),scope) for t,scope in chosen.rows]
    normalized={key:[typography(x,key=="schema_headline") for x in vals] for key,vals in declared.items()}
    return h.decide(proxy,normalized,brand)

def qualify(c,raw):
    """Return bounded evidence fingerprint candidate; all prior access/date/body gates remain."""
    url=urlsplit(c["url"])
    require(url.scheme=="https" and HOSTS.get(c["route"])==url.netloc and url.path not in ("","/") and not url.query and not url.fragment,"route binding")
    prior=previous.candidate(c,raw)
    result=dict(status="held",reason=prior["candidate_reason"],prior_status=prior["candidate_status"],tagline_fields=0,typography_comparison=False)
    if prior["canonical_status"]!="matched" or prior["candidate_reason"]=="prior_guard_not_passed":return result
    page=p.old.Page(c["route"]);text=p.net.decode(raw);page.feed(text);page.close()
    bound=h.bound_articles(page,c["url"])
    if page.directive or page.access_marker or any(p.old.restricted(a) for a in bound):return result
    chosen=(previous.prev.ScopedHeading(c["route"]) if prior.get("candidate_header_scope_used") else h.Headings(c["route"]))
    chosen.feed(text);chosen.close()
    brand,state,tagline,_=aliases(c,chosen.site_names,bound)
    result["tagline_fields"]=tagline
    if state!="confirmed_same_page_alias":return dict(result,reason="publisher_alias_unconfirmed")
    if prior.get("desk_title_match") is not True:return dict(result,reason="desk_title_unconfirmed")
    declared={"og_title":page.meta["og:title"],"meta_headline":page.meta["headline"],"schema_headline":[a.get("headline") for a in bound if "headline" in a]}
    strict=h.decide(chosen,declared,brand);verdict=compare(chosen,declared,brand)
    result["typography_comparison"]=verdict!=strict
    if verdict["candidate_status"]!="headline_candidate":return dict(result,reason="title_unconfirmed")
    dates=page.meta["article:published_time"]+page.meta["datepublished"]+[a.get("datePublished") for a in bound if "datePublished" in a]
    if p.old.date_decision(dates,c) not in ("timestamp_declaration_agrees","calendar_label_agrees","calendar_only"):return dict(result,reason="date_unconfirmed")
    zones=[z for z,pars in page.pars.items() if pars]
    top=[z for z in zones if page.zones[z]==max(page.zones[k] for k in zones)]
    if len(top)!=1:return dict(result,reason="body_unconfirmed")
    pars=page.pars[top[0]];body="\n".join(pars)
    if not 2<=len(pars)<=100 or not 200<=len(body)<=12000:return dict(result,reason="body_size_unconfirmed")
    return dict(result,status="qualification_candidate",reason=None,body_sha256=p.digest(body.encode()),paragraph_fingerprints=[p.digest(t.encode()) for t in pars],body_paragraphs=len(pars),body_characters=len(body))

def preflight(slots,observations,sealed_plan_sha256):
    """Offline selection contract. Ordered alternatives declared BEFORE observations.
    Observation tuple (robots_allowed, response bytes) is supplied by caller; not network proof.
    No writer grant, no automatic reuse of this fixture as real evidence.
    """
    require(type(slots) is list and 0<len(slots)<=10,"slots")
    require(p.digest(p.encoded(slots))==sealed_plan_sha256,"predeclared plan binding")
    ids=set();urls=set();slot_ids=set();audit=[];chosen=[]
    for slot in slots:
        require(set(slot)=={"slot","category","region","cases"} and all(isinstance(slot[k],str) and slot[k] for k in ("slot","category","region")) and slot["slot"] not in slot_ids,"slot")
        slot_ids.add(slot["slot"])
        require(1<=len(slot["cases"])<=3,"alternatives")
        for c in slot["cases"]:
            require(c["id"] not in ids and c["url"] not in urls and (c["category"],c["region"])==(slot["category"],slot["region"]),"unique and scope")
            url=urlsplit(c["url"])
            require(url.scheme=="https" and HOSTS.get(c["route"])==url.netloc and url.path not in ("","/") and not url.query and not url.fragment,"url")
            ids.add(c["id"]);urls.add(c["url"])
    require(set(observations)==ids,"exact predeclared observation census")
    for slot in slots:
        selected=None
        for c in slot["cases"]:
            allowed,raw=observations[c["id"]]
            require(type(allowed) is bool and (raw is None or type(raw) is bytes) and (allowed or raw is None),"observation")
            if not allowed or raw is None:r=dict(status="held",reason="robots_or_response_unconfirmed")
            else:
                try:r=qualify(c,raw)
                except (p.net.Hold,ValueError,TypeError,KeyError,UnicodeError,AttributeError,IndexError,RecursionError):r=dict(status="held",reason="parse_or_guard_hold")
            row=dict(id=c["id"],slot=slot["slot"],source_ref=p.digest(c["url"].encode()),**r)
            audit.append(row)
            if selected is None and r["status"]=="qualification_candidate":selected=row
        if selected:chosen.append(selected)
    # An incomplete cohort is never frozen; preserve diagnostic ledger.
    complete=len(chosen)==len(slots)
    # Disallow shared publisher hosts in an experimental cohort, not a production quota.
    hosts={urlsplit(c["url"]).netloc for slot in slots for c in slot["cases"] if any(c["id"]==x["id"] for x in chosen)}
    diverse=len(hosts)==len(chosen)
    frozen=chosen if complete and diverse else []
    return dict(version=VERSION,scope="offline_shadow_only",plan_sha256=p.digest(p.encoded(slots)),audit=audit,cohort=frozen,cohort_sha256=p.digest(p.encoded(frozen)) if frozen else None,status="fixture_cohort_selected" if frozen else "cohort_held",model_calls=0,network_calls=0,writer_authorized=False,publication_authorized=False)
