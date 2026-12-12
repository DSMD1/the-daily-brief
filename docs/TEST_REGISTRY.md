# Test Registry
Historical results below transcribed from prior conversation, not independently replayed. Actual V57.5.1 JSON verified in this session. Historical IDs/commit hashes not recovered; do not invent.

| Test | Result | Limitation |
|---|---|---|
| V1 first collector | 266 sources, no failed feeds, 12s | historical initial run only |
| V1 initial daily workflow | 49s total, 29s generation, 11s deploy | not current uptime evidence |
| V55 recovery | simulated all models unavailable, checkpoint resume | configuration and current production unverified |
| V56.5.3 identity | 10/10 cases | 4 reconstructed, 6 synthetic, only 5 writer runs; not accuracy rate |
| V56.6 enrichment | 20/20 pairs; body 65→95%; full 10→17; 36 calls source dept | small sample, 92 total calls, no production guarantee |
| V57.2 coverage | same 799 sources: proposals 56→197; 5/5 flagged omissions returned | proposal count not quality |
| V57.3 | 197→158; 105 relationships; 9 calls | title-level, 19 blocked pairs |
| V57.3.1 | 158→158 (3 merges/3 separations), 48 mixed reviews, 6 mixed; 11 extra calls | identity improved, residual duplication |
| V57.4.3.2 | completed 115 article plan / 120 events | headline-level, source facts not verified |
| V57.4.3.3 | 114 articles: 22 home / 92 category | placement only, not published |
| V57.4.3.4 | 14 supplement reviews, 7 removed links | no external verification; no global rerank |
| V57.5 | 805 new sources, 89 vs 58 planned articles; 76 calls total | source overlap not event coverage; 11 validator rejections, 2 HTTP503, 1 timeout |
| V57.5.1 local mock | 5/5 unit tests; 27 simulated calls, replay 0 | historical mock, not Gemini quality |
| V57.5.1 real artifact | interrupted, 6 calls, 2 tasks saved | no completed coverage/scout/joint/target/validity conclusions |

## Current V57.5.1 diagnostic (artifact-verified)
File `editorial-efficiency-test(1).zip` → `editorial-efficiency-report.json`. Input SHA256 `beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d`. Matching batch 0 duplicate rejection then success; batch 1 success; batch 2 missing match evidence twice then invalid reviews. 3 / 2 / 1 calls across Gemini 3.1 Flash Lite / 3.5 Flash Lite / 3.8 Flash. 645 unscouted is source count, not missed event count. 48-call audit ceiling is historical test parameter. Raw report private; publish only sanitized counts. Recovery test for documentation pending.
