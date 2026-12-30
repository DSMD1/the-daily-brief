"""V60.2 Source Registry candidate and metadata membership shadow.
No source request, model, classification, ranking or publication authority.
Registry route hints NEVER imply story-level facts or source independence.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit, parse_qs
import collect_news_v2 as legacy

VERSION="60.2"
COLLECTOR_BLOB="572be00f0e55004c73c7ebb7f548098a74271e47"
PILOT_BLOB="02998180d947f266157522a2dddb16be97c59864"
FLAGS=dict(source_requests=0,model_calls=0,rank_authorized=False,
           publication_authorized=False,writer_authorized=False)
def need(ok, message):
    if not ok: raise ValueError(message)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def exact_url(url):
    need(isinstance(url,str) and bool(url) and not any(c.isspace() for c in url),"URL")
    p=urlsplit(url)
    need(p.scheme in ("http","https") and p.hostname and not p.username and not p.password,"URL")
    return url
def legacy_id(url):
    return "legacy:"+hashlib.sha256(exact_url(url).encode()).hexdigest()
# Candidate display views, not source routing rules and not final UI names.
# Each clause is AND across dimensions; listed values are OR within dimension.
VIEWS=[
    dict(id="international",label="國際",group="region",rules=[{"geography":["international"]}]),
    dict(id="hong_kong",label="香港",group="region",rules=[{"geography":["hong_kong"]}]),
    dict(id="china",label="中國",group="region",rules=[{"geography":["china"]}]),
    dict(id="united_states",label="美國",group="region",rules=[{"geography":["united_states"]}]),
    dict(id="southeast_asia",label="東南亞",group="region",rules=[{"geography":["southeast_asia"]}]),
    dict(id="taiwan",label="台灣",group="region",rules=[{"geography":["taiwan"]}]),
    dict(id="japan_korea",label="日本及韓國",group="region",rules=[{"geography":["japan","south_korea"]}]),
    dict(id="europe",label="歐洲",group="region",rules=[{"geography":["europe"]}]),
    dict(id="middle_east",label="中東",group="region",rules=[{"geography":["middle_east"]}]),
    dict(id="business_economy",label="商業經濟",group="topic",rules=[{"subject":["business","economics"]}]),
    dict(id="technology_ai",label="科技與 AI",group="topic",rules=[{"subject":["technology","ai"]}]),
    dict(id="science_space",label="科學與太空",group="topic",rules=[{"subject":["science","space"]}]),
    dict(id="environment_climate",label="環境與氣候",group="topic",rules=[{"subject":["environment","climate"]}]),
    dict(id="sports",label="體育",group="topic",rules=[{"subject":["sports"]}]),
    dict(id="culture_entertainment",label="文化與娛樂",group="topic",rules=[{"subject":["culture","entertainment","music"]}]),
    dict(id="society",label="社會民生",group="topic",rules=[{"subject":["society","health","medicine"]}]),
    dict(id="us_music",label="美國音樂",group="interest",rules=[{"subject":["music"],"music_market":["united_states"]}]),
    dict(id="korean_music",label="韓國音樂",group="interest",rules=[{"subject":["music"],"music_market":["south_korea"]}]),
    dict(id="fashion",label="時尚",group="interest",rules=[{"subject":["fashion"]}]),
]
def validate_views(views):
    ids=[v["id"] for v in views];need(len(ids)==len(set(ids)),"duplicate view ID")
    for v in views:
        need(v["group"] in ("region","topic","interest") and bool(v["rules"]),"view")
        for rule in v["rules"]:
            need(bool(rule) and all(isinstance(k,str) and isinstance(a,list) and a
                and all(isinstance(x,str) and x for x in a) for k,a in rule.items()),"view rule")
def project_views(reviewed_tags, views=VIEWS):
    """Caller supplies already reviewed story tags, not source/route hints.
    No implicit market from geography, publisher, or genre. Not a classifier.
    """
    validate_views(views)
    need(isinstance(reviewed_tags,dict) and all(isinstance(k,str)
         and isinstance(v,list) and all(isinstance(x,str) for x in v)
         for k,v in reviewed_tags.items()),"reviewed tags")
    return [v["id"] for v in views if any(all(set(values)&set(reviewed_tags.get(key,[]))
            for key,values in clause.items()) for clause in v["rules"])]

def build_registry(root):
    root=Path(root)
    need(blob((root/"collect_news_v2.py").read_bytes())==COLLECTOR_BLOB,"collector drift")
    raw=(root/".v5979a-input/discovery-private.json").read_bytes()
    need(blob(raw)==PILOT_BLOB,"cohort drift")
    pilot=json.loads(raw)
    routes=[]
    for label,source,endpoint in legacy.FEEDS:
        google=source=="Google News"
        routes.append(dict(id=legacy_id(endpoint),status="legacy_configured",endpoint=endpoint,
            discovery_method="google_news_rss" if google else "publisher_rss",
            publisher_hint=None if google else source,reporting_family_verified=False,
            role_hint="aggregator" if google else "publisher_feed",
            language_hint=parse_qs(urlsplit(endpoint).query).get("hl",[None])[0] if google else None,
            coverage_hints=[label],hint_basis="legacy_collection_label_not_story_classification",
            source_ready=False,enabled_by_registry=False))
    need(len(routes)==35 and len({r["id"] for r in routes})==35,"legacy census")
    need(sum(r["discovery_method"]=="google_news_rss" for r in routes)==19,"Google census")
    for ch in pilot["channels"]:
        routes.append(dict(id="pilot:"+ch["channel"],status="historical_metadata_observed",
            endpoint=None,discovery_method=ch["discovery_method"],publisher_hint=ch["family_hint"],
            reporting_family_verified=False,role_hint=ch["role"],language_hint=ch["language_hint"],
            coverage_hints=ch["coverage_dimensions"],hint_basis="prior_pilot_declared_capability_not_story_classification",
            source_ready=False,enabled_by_registry=False,
            prior_observation=dict(run_id=pilot["run_id"],status=ch["status"],retained=ch["retained"])))
    need(len(routes)==43 and len({r["id"] for r in routes})==43,"route census")
    validate_views(VIEWS)
    return dict(version=VERSION,collector_blob=COLLECTOR_BLOB,pilot_blob=PILOT_BLOB,
        routes=routes,views=copy.deepcopy(VIEWS),
        unresolved_portfolios=["us_music","korean_music","fashion"],
        **FLAGS),pilot

def memberships(observations, registry):
    """Exact URL only. Preserve distinct route observations; no title merges,
    no guessed canonical identity, no independent-source credit.
    """
    known={r["id"] for r in registry["routes"]}
    groups={}; seen=set()
    for x in observations:
        need(set(x)=={"observation_id","route_id","url"},"observation fields")
        i,r,u=x["observation_id"],x["route_id"],exact_url(x["url"])
        need(isinstance(i,str) and i and i not in seen and r in known,"observation binding")
        seen.add(i)
        groups.setdefault(u,[]).append(dict(observation_id=i,route_id=r))
    return [dict(url=u,observations=xs,route_ids=list(dict.fromkeys(x["route_id"] for x in xs)),
        independent_origins_verified=False,event_identity_verified=False,
        source_ready=False,**FLAGS) for u,xs in groups.items()]

def replay(registry,pilot):
    obs=[dict(observation_id=x["candidate_id"],route_id="pilot:"+x["channel"],url=x["link"]) for x in pilot["leads"]]
    m=memberships(obs,registry)
    expected={x["link"]:x["candidate_ids"] for x in pilot["url_memberships"]}
    actual={x["url"]:[o["observation_id"] for o in x["observations"]] for x in m}
    need(actual==expected and len(obs)==len(m)==91,"pilot replay")
    # Aggregate only; no raw lead links or article text in result.
    return dict(version=VERSION,legacy_routes=35,legacy_google_routes=19,historical_pilot_routes=8,
        candidate_views=len(registry["views"]),observations=len(obs),exact_url_groups=len(m),
        multi_route_groups=sum(len(x["route_ids"])>1 for x in m),
        source_ready=0,independent_origins_verified=False,**FLAGS)

class Tests(unittest.TestCase):
    def setUp(self):self.reg,self.pilot=build_registry(Path(__file__).resolve().parent)
    def test_census(self):
        self.assertEqual(len(self.reg["routes"]),43);self.assertEqual(len(VIEWS),19)
        self.assertFalse(any(x["enabled_by_registry"] or x["source_ready"] for x in self.reg["routes"]))
    def test_pilot(self):self.assertEqual(replay(self.reg,self.pilot)["exact_url_groups"],91)
    def test_health(self):self.assertEqual(project_views({"subject":["health","medicine"]}),["society"])
    def test_non_idol(self):
        for genre in ("rnb","hip_hop","indie","rock","singer_songwriter","idol_pop","unknown"):
            v=project_views({"subject":["music"],"music_market":["south_korea"],"genre":[genre]})
            self.assertIn("korean_music",v);self.assertNotIn("us_music",v)
    def test_market_not_geography(self):
        self.assertEqual(project_views({"subject":["music"],"geography":["south_korea"]}),["japan_korea","culture_entertainment"])
    def test_us_music(self):
        self.assertIn("us_music",project_views({"subject":["music"],"music_market":["united_states"],"genre":["jazz"]}))
    def test_music_market_requires_subject(self):
        self.assertEqual(project_views({"music_market":["south_korea"],"subject":["fashion"]}),["fashion"])
    def test_multi_tag(self):
        self.assertEqual(project_views({"geography":["japan","europe"],"subject":["fashion","business"]}),
            ["japan_korea","europe","business_economy","fashion"])
    def test_no_hint_mapping(self):self.assertEqual(project_views({"coverage_hints":["韓國音樂"],"publisher_hint":["Korea"]}),[])
    def test_extensible_view(self):
        v=copy.deepcopy(VIEWS);v.append(dict(id="literature",label="文學",group="topic",rules=[{"subject":["literature"]}]))
        self.assertEqual(project_views({"subject":["literature"]},v),["literature"])
        self.assertEqual(len(VIEWS),19)
    def test_same_url_two_routes(self):
        a,b=[r["id"] for r in self.reg["routes"][:2]]
        rows=memberships([dict(observation_id="A",route_id=a,url="https://example.invalid/a"),
                          dict(observation_id="B",route_id=b,url="https://example.invalid/a")],self.reg)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["route_ids"],[a,b])
        self.assertFalse(rows[0]["independent_origins_verified"])
    def test_distinct_url_not_merge(self):
        r=self.reg["routes"][0]["id"]
        rows=memberships([dict(observation_id="A",route_id=r,url="https://example.invalid/a?q=1"),
                          dict(observation_id="B",route_id=r,url="https://example.invalid/a?q=2")],self.reg)
        self.assertEqual(len(rows),2)
    def test_duplicate_observation_rejected(self):
        x=dict(observation_id="A",route_id=self.reg["routes"][0]["id"],url="https://example.invalid/a")
        with self.assertRaises(ValueError):memberships([x,x],self.reg)
    def test_unknown_route_rejected(self):
        with self.assertRaises(ValueError):memberships([dict(observation_id="A",route_id="missing",url="https://example.invalid/a")],self.reg)
    def test_registry_order_independent_ids(self):
        self.assertEqual({legacy_id(x[2]) for x in legacy.FEEDS},{legacy_id(x[2]) for x in reversed(legacy.FEEDS)})

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("."))
    p.add_argument("--output",type=Path,required=True);x=p.parse_args()
    r,c=build_registry(x.root);s=replay(r,c)
    x.output.mkdir(mode=0o700,exist_ok=False)
    (x.output/"registry.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
    (x.output/"summary.json").write_text(json.dumps(s,ensure_ascii=False,indent=2)+"\n")
