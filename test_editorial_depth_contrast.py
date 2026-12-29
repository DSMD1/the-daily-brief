"""V59.7.6a: offline contrast of two distinct frozen original-reading events.
Same revised Writer; no case labels, reference answers, transport, live runner,
source acquisition, provider request or publication authority.
"""
import copy
import json
import unittest
from dataclasses import replace
import test_editorial_incremental_value as iv

current=iv.current
need,sha,canonical=iv.need,iv.sha,iv.canonical
VERSION="59.7.6a"
EVENTS=("H5","H6")
PROMPT_PIN="6bedc31931a5012971476d3a67748668a88a26f6de91658fdc9f3aea8f30760e"

def prepare(cases,view_pins):
    """Both views and independent digests precede either candidate response."""
    need(len(cases)==len(view_pins)==2,"Two prospectively frozen cases")
    need(tuple(v["id"] for v,_ in cases)==EVENTS,"Frozen event order")
    need(len(set(view_pins))==2 and sha(iv.REVISED_PROMPT.encode())==PROMPT_PIN,"Frozen source/prompt")
    need(all(len(v["sources"])==1 for v,_ in cases),"One source per isolated request")
    need(len({v["sources"][0]["url"] for v,_ in cases})==2,"Distinct source articles")
    bound=tuple(iv.prepare(v,ids,pin)[1] for (v,ids),pin in zip(cases,view_pins))
    verify(bound)
    return bound

def verify(bound):
    need(len(bound)==2 and tuple(b.event for b in bound)==EVENTS,"Event order")
    need(all(b.lane=="original_narrative" and len(b.payload)<=12000 for b in bound),"Lane or payload drift")
    need(sha(iv.REVISED_PROMPT.encode())==PROMPT_PIN,"Prompt drift")
    parts=[iv.payload_parts(b,iv.REVISED_PROMPT) for b in bound]
    need(parts[0][0]==parts[1][0] and parts[0][1]!=parts[1][1],"Settings or source isolation")
    need(parts[0][0]["model"]==current.MODEL,"Model drift")
    need(len({b.payload_sha256 for b in bound})==len({b.binding_id for b in bound})==2,"Binding collision")
    # Verify serialized event isolation; neither other article nor a contrast
    # classification is appended to the already validated original-reading view.
    data=[current.contract.strict_json(x[1]) for x in parts]
    need(all(set(d)=={"original_event","lane","sources","source_material","source_metadata","editorial_guidance"} for d in data),"Unexpected model input")
    for b,d in zip(bound,data):
        need(d["lane"]==b.lane and len(d["sources"])==1 and bool(d["source_material"]),"Source scope")
        sid=d["sources"][0]["source_id"]
        need(all(u["source_id"]==sid for u in d["source_material"]+d["source_metadata"]),"Foreign source unit")
    need(data[0]["sources"][0]["url"]!=data[1]["sources"][0]["url"],"Duplicate source")
    return {"version":VERSION,"events":list(EVENTS),"model":current.MODEL,
            "prompt_sha256":PROMPT_PIN,"payload_sha256":[b.payload_sha256 for b in bound],
            "payload_bytes":[len(b.payload) for b in bound],
            "semantic_evaluation_complete":False,"publication_authorized":False,
            "rank_authorized":False}

def assess(bound,expected_payload_pins,event,response,observed_binding_id):
    info=verify(bound)
    need(tuple(info["payload_sha256"])==tuple(expected_payload_pins),"Frozen payload drift")
    need(event in EVENTS,"Unexpected event")
    return current.evaluate(bound[EVENTS.index(event)],response,observed_binding_id)

def review_surfaces(results):
    """Expose actual reader fields without scoring length/empty sections."""
    need(set(results)==set(EVENTS),"Both observations required for contrast")
    rows=[]
    for event in EVENTS:
        r=results[event]
        need(r["outcome"] in ("structurally_accepted","writer_abstained"),"Incomplete observation")
        need(r["semantic_evaluation_complete"] is False and r["publication_authorized"] is False and r["rank_authorized"] is False,"Authority drift")
        d=r["decoded"]
        need(set(d)==current.FIELDS,"Reader field drift")
        checked=current.validate(d,event)
        need(checked["outcome"]==r["outcome"] and checked["draft"]==r["draft"],"Draft drift")
        rows.append({"event":event,"outcome":r["outcome"],"reader_fields":copy.deepcopy(d)})
    return {"cases":rows,"semantic_evaluation_complete":False,"publication_authorized":False,"rank_authorized":False}

class Tests(unittest.TestCase):
    def fixture(self):
        cases=[]
        for i,event in enumerate(EVENTS):
            v=current.Tests().fixture()
            v["id"]=event
            v["original_event"]=f"Synthetic event {i}"
            sid=event+"-S1"
            v["sources"][0].update(source_id=sid,title=v["original_event"],url=f"https://example.invalid/{event}")
            for j,u in enumerate(v["evidence"],1):
                u.update(source_id=sid,unit_id=f"{sid}-P{j}")
            v["evidence"][0]["text"]=f"Synthetic isolated factual material {i}"
            cases.append((v,[sid+"-P2"]))
        return cases,tuple(sha(canonical(v)) for v,_ in cases)
    def bound(self):return prepare(*self.fixture())
    def remake(self,b,change):
        d=json.loads(b.payload);change(d)
        p=canonical(d);digest=sha(p)
        return replace(b,payload=p,payload_sha256=digest,binding_id=current.identity(b.event,b.lane,digest))
    def test_same_revised_exact(self):
        cases,pins=self.fixture();bound=prepare(cases,pins)
        self.assertEqual(bound,tuple(iv.prepare(v,ids,p)[1] for (v,ids),p in zip(cases,pins)))
        self.assertEqual(verify(bound)["prompt_sha256"],PROMPT_PIN)
    def test_no_mutation(self):
        cases,pins=self.fixture();before=copy.deepcopy(cases);prepare(cases,pins);self.assertEqual(cases,before)
    def test_distinct_sources_and_no_case_label(self):
        for i,b in enumerate(self.bound()):
            _,raw=iv.payload_parts(b,iv.REVISED_PROMPT)
            d=json.loads(raw)
            self.assertEqual(d["source_material"][0]["text"],f"Synthetic isolated factual material {i}")
            self.assertNotIn("contrast",d)
            self.assertNotIn(EVENTS[1-i],raw)
    def test_source_drift(self):
        cases,pins=self.fixture();cases[1][0]["evidence"][0]["text"]+=" changed"
        with self.assertRaises(ValueError):prepare(cases,pins)
    def test_duplicate_article(self):
        cases,_=self.fixture();cases[1][0]["sources"][0]["url"]=cases[0][0]["sources"][0]["url"]
        with self.assertRaises(ValueError):prepare(cases,tuple(sha(canonical(v)) for v,_ in cases))
    def test_order_and_missing(self):
        a,b=self.bound()
        for x in ((b,a),(a,a),(a,)):
            with self.assertRaises(ValueError):verify(x)
    def test_config_drift(self):
        a,b=self.bound()
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d.update(temperature=0.95))))
    def test_prompt_drift(self):
        a,b=self.bound()
        with self.assertRaises(ValueError):verify((a,self.remake(b,lambda d:d["messages"][0].update(content="Other prompt"+d["messages"][0]["content"]))))
    def test_foreign_material(self):
        a,b=self.bound()
        def change(d):
            cfg,raw=iv.payload_parts(b,iv.REVISED_PROMPT)
            data=json.loads(raw);data["source_material"][0]["source_id"]="H5-S1"
            d["messages"][0]["content"]=iv.REVISED_PROMPT+iv.DELIMITER+json.dumps(data)
        with self.assertRaises(ValueError):verify((a,self.remake(b,change)))
    def test_pin_and_event(self):
        b=self.bound();r=current.Tests().response();pins=[x.payload_sha256 for x in b]
        with self.assertRaises(ValueError):assess(b,["0"*64,pins[1]],"H5",r,b[0].binding_id)
        with self.assertRaises(ValueError):assess(b,pins,"H4",r,b[0].binding_id)
        self.assertEqual(assess(b,pins,"H6",r,b[0].binding_id)["outcome"],"invalid_response")
    def test_empty_vs_rich_not_automatic_pass(self):
        b=self.bound();pins=[x.payload_sha256 for x in b]
        d=[current.Tests().draft(),current.Tests().draft(full_story="有用細節",importance="額外意義",watch=["可觀察的後續"])]
        r={e:assess(b,pins,e,current.Tests().response(x),binding.binding_id) for e,x,binding in zip(EVENTS,d,b)}
        surface=review_surfaces(r)
        self.assertEqual([x["reader_fields"] for x in surface["cases"]],d)
        self.assertFalse(surface["semantic_evaluation_complete"])
        self.assertFalse(surface["publication_authorized"])
    def test_both_filled_not_automatic_failure(self):
        b=self.bound();pins=[x.payload_sha256 for x in b]
        d=current.Tests().draft(importance="同一句重複")
        r={e:assess(b,pins,e,current.Tests().response(d),x.binding_id) for e,x in zip(EVENTS,b)}
        self.assertFalse(review_surfaces(r)["semantic_evaluation_complete"])
    def test_missing_invalid_abstention(self):
        b=self.bound();pins=[x.payload_sha256 for x in b];r=current.Tests().response()
        d={e:assess(b,pins,e,r,x.binding_id) for e,x in zip(EVENTS,b)}
        with self.assertRaises(ValueError):review_surfaces({"H5":d["H5"]})
        bad=copy.deepcopy(d);bad["H6"]["outcome"]="invalid_response"
        with self.assertRaises(ValueError):review_surfaces(bad)
        blank=current.Tests().draft(title="",summary="")
        d["H6"]=assess(b,pins,"H6",current.Tests().response(blank),b[1].binding_id)
        out=review_surfaces(d);self.assertEqual(out["cases"][1]["outcome"],"writer_abstained")
        self.assertFalse(out["semantic_evaluation_complete"])

if __name__=="__main__":unittest.main()
