"""V59.7.6e: synthetic short completed-event vs frozen real H9.
Research only. No source discovery, production, provider call or publication.
"""
import json
import unittest
from pathlib import Path
import test_editorial_incremental_value as iv
import test_editorial_depth_h9_source as h9

need,sha,canonical=iv.need,iv.sha,iv.canonical
VERSION="59.7.6e"
EVENT="F1"
SID=EVENT+"-S1"
TITLE="Fictional Brindlewick Library returns kiosk restored"
BODY=("Brindlewick Library said its outdoor book-return kiosk resumed service at 10 a.m. on 17 November 2026 after scheduled maintenance. "
      "The library's indoor return counter remained open throughout.")
URL="https://brindlewick.example.invalid/library/returns"
PROMPT_PIN="6bedc31931a5012971476d3a67748668a88a26f6de91658fdc9f3aea8f30760e"
VIEW_PIN="94eacd52434b5861b879183ea960d4d9bf8057dea614799a063330a8806f03d7"
PAYLOAD_PIN="470232c3a099084f705c4fdd2476f638eee691bf4722ad5ea42825f8603adcd0"
CONFIG_PIN="63cdd4d8ab72de080444d9735bb406a57a3e731848c4f1b9dd4924e0c81e2e93"

def fixture():
    return {"id":EVENT,"original_event":TITLE,"sources":[{"source_id":SID,"publisher":"Brindlewick Library (fictional test source)","title":TITLE,"published_at":"2026-11-17","url":URL}],
      "evidence":[{"unit_id":SID+"-P1","source_id":SID,"text":BODY,"candidate_roles":["source_candidate"],"qualifications":[]}],
      "editorial_cautions":["這是虛構的研究測試原文，不是真實新聞，不可刊登；固定時間以樣本所述為準。"]}
def prepare_fixture():
    need(sha(iv.REVISED_PROMPT.encode())==PROMPT_PIN,"Prompt drift")
    v=fixture()
    need(sha(canonical(v))==VIEW_PIN,"Fixture drift")
    b=iv.prepare(v,[],VIEW_PIN)[1]
    verify(b,EVENT)
    return b

def verify(b,event):
    need(event in (EVENT,h9.EVENT) and b.event==event and b.lane=="original_narrative","Wrong research case")
    need(b.payload_sha256=={EVENT:PAYLOAD_PIN,h9.EVENT:h9.PAYLOAD_PIN}[event] and len(b.payload)<=12000,"Payload drift")
    need(sha(iv.REVISED_PROMPT.encode())==PROMPT_PIN,"Prompt drift")
    cfg,raw=iv.payload_parts(b,iv.REVISED_PROMPT)
    need(sha(canonical(cfg))==CONFIG_PIN and cfg["model"]==iv.current.MODEL,"Provider config drift")
    data=iv.current.contract.strict_json(raw)
    need(set(data)=={"original_event","lane","sources","source_material","source_metadata","editorial_guidance"},"Model shape drift")
    need(len(data["sources"])==1 and data["sources"][0]["url"]=={EVENT:URL,h9.EVENT:h9.URL}[event],"Source isolation")
    sid=data["sources"][0]["source_id"]
    need(all(u["source_id"]==sid for u in data["source_material"]+data["source_metadata"]),"Foreign source unit")
    return b

def offline_replay(h9_rows):
    a=prepare_fixture()
    b=verify(h9.prepare(h9_rows,h9.TITLE,h9.DATE,h9.ISSUER,"Press release"),h9.EVENT)
    return {"events":[EVENT,h9.EVENT],"payload_sha256":[x.payload_sha256 for x in (a,b)],
            "payload_bytes":[len(x.payload) for x in (a,b)],"config_sha256":CONFIG_PIN,"prompt_sha256":PROMPT_PIN,
            "semantic_evaluation_complete":False,"publication_authorized":False}
class Tests(unittest.TestCase):
    def test_fixture(self):
        b=prepare_fixture()
        _,raw=iv.payload_parts(b,iv.REVISED_PROMPT);d=json.loads(raw)
        self.assertEqual(d["source_material"][0]["text"],BODY)
        self.assertEqual(d["source_metadata"],[])
        self.assertNotIn(h9.URL,raw)
        self.assertNotIn("importance",raw)
        self.assertIn("虛構",raw)
    def test_frozen_source(self):
        from unittest.mock import patch
        v=fixture();v["evidence"][0]["text"]+=" change"
        with patch(__name__+".fixture",return_value=v),self.assertRaises(ValueError):prepare_fixture()
    def test_no_case_substitution(self):
        with self.assertRaises(ValueError):verify(prepare_fixture(),h9.EVENT)
    def test_optional_fields_not_scored(self):
        b=prepare_fixture()
        for draft in (iv.current.Tests().draft(),iv.current.Tests().draft(importance="重複內容",watch=["後續"])):
            r=iv.current.evaluate(b,iv.current.Tests().response(draft),b.binding_id)
            self.assertEqual(r["outcome"],"structurally_accepted")
            self.assertFalse(r["semantic_evaluation_complete"])
            self.assertFalse(r["publication_authorized"])
if __name__=="__main__":unittest.main()
