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
File `editorial-efficiency-test(1).zip` → `editorial-efficiency-report.json`. Input SHA256 `beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d`. Matching batch 0 duplicate rejection then success; batch 1 success; batch 2 missing match evidence twice then invalid reviews. 3 / 2 / 1 calls across Gemini 3.1 Flash Lite / 3.5 Flash Lite / 3.8 Flash. 645 unscouted is source count, not missed event count. 48-call audit ceiling is historical test parameter. Raw report private; publish only sanitized counts. Documentation recovery acceptance pending; attempts below.

## Expanded historical test evidence
All rows below are reconstructed from conversation reports, not independently replayed. F references are XML paragraph IDs in full history; preserve exact denominators. Named examples and reasoning are in domain docs. Do not interpret candidate headlines as verified facts.

| Test | Historical observation | Interpretation / limitation | F anchor |
|---|---|---|---|
| Early article depth | 20 articles; median254 chars; 8/20 body | source/writer limitation, not desired length | 05104–05170 |
| V44 source fidelity | 59 articles; median283 vs177; 21 corrections; 23 body/19 RSS/17 headline | reviewer can introduce error; 41 notes not 41 errors | 07164–07249 |
| V46 extraction | 35/58 body vs22/58; essential10/10; 53 redirect failures of64 | URL-level vs article-level denominators differ | 07970–08034 |
| V47 evidence gate | 58/58 retained; 0 headline-only full; body60.3%; alternative0 | gate improved safety not discovery | 08540–08572 |
| V48 direct discovery | 17/25 body; 0/20 Google News; 5/7 feeds;45s,0 AI | small source samples | 08878–08915 |
| V49 test A | 21/25 body; VnExpress5/5 vs0/5; redirect0/20;40s | failed feeds excluded | 09146–09190 |
| V52 | all8 scouts recovered;57s; chief503 after health check | capacity not guaranteed by ping | 10215–10265 |
| V53 | original/output cap/compact input all503; two health200; OpenRouter404 | no evidence downsizing solves; no paid fallback | 10637–10685 |
| V54 | 4/4 HTTP success; original60 events; new prompt schema failed | same payload later works, not proof sole cause | 11260–11335 |
| V55.4 | mock6 strikes; 2 full+8 brief→10 full; cycle2 four calls,0 extraction repeat | simulated data | 13673–13745 |
| V56.5 | 50 articles; body72→78%;3/14 recovery;36 calls;9m33s | resource allocation bottleneck | 18714–18795 |
| V56.5.1 | 47 articles;4/16 recovery;63 pairs;22 searches;7 sources;3 enhancements | different edition | 19122–19215 |
| V56.5.2 | 6/7 evidence;6/6 fidelity;8 calls | failed valid ferry update | 19588–19645 |
| V56.5.3 | 10/10 evidence and review;11 calls;0 validation errors | mixed synthetic/reconstructed cases | 19846–19920 |
| V56.6 paired | 20/20; 9 changed packages;11 reused; body13→19; full10→17; essential6→8;36 source calls | small sample, budget density differs | 20179–20350 |
| V57.2 | 799 sources;14/14;172 recommend+25 reserve;5/5 known cases found | not whole pool recall | 21437–21497 |
| V57.3 | 197→158;105 relationships;9 calls;246 source IDs preserved | title-level | 22218–22290 |
| V57.3.1 | 158→158;3 merges+3 separations;48 reviews;6 mixed;11 calls | quality not count | 22611–22680 |
| V57.4.1 | 164/164;37 calls;7/51/71/28/7 levels | confidence not calibrated | 23464–23515 |
| V57.4.2 | 164→153→150;114 relationships;27 calls | distinction identity/composition | 24224–24290 |
| V57.4.2.1 | 9/9 groups;18/24 cumulative;150→153 blueprints | over-splitting remained | 24831–24945 |
| V57.4.2.2 first | 3/5;84/164;4 storylines;14 calls;9 rejections | additive, base data preserved | 25928–26025 |
| V57.4.3.1 third | 24/24;128/144 held;17 challenges;10 articles | homepage bias; incomplete | 28778–28875 |
| V57.4.3.2 second | 120 events/115 articles;21/32 cumulative;10/40/65 | ranking completed, homepage overload | 29728–29820 |
| V57.4.3.3 | 114 articles/128 events;22 home/92 category;12/40 calls | placement not published | 30298–30440 |
| V57.4.3.4 | 14 reviews;7 detach;121 articles/128 events;9/20 | no global rerank | 30848–30970 |
| V57.5 | fresh805;89 vs58;67+9 calls;21 home/68 category | compare events not just source IDs; provisional | 31414–31775 |
| V57.5.1 | latest JSON: 6 attempts,2 tasks,645 unscouted;format failure | remaining five audits incomplete | current artifact |

## Test discipline and unresolved hypotheses
- Controlled paired test: same frozen inputs, source hashes, same writer/reviewer/settings except treatment; preselect samples, reuse unchanged evidence/output. Never select only successful cases.
- Distinguish local syntax, mock/fixture unit tests, GitHub real calls and independent factual verification. A green workflow or validated JSON does not prove quality.
- V57.5.1 five tasks: A→B event matching (not complete bidirectional equivalence), unscouted coverage (not omitted details inside selected sources), joint two decisions (historical/non-blind comparison), targeted retrospective audit (not controlled replacement), validity requirements (not fact check). No claim of request savings until actually integrated and tested.
- Preserve failed cases and checkpoints; update registry only at meaningful checkpoint, unless needed for handoff. Record actual run ID/commit SHA if available, never infer. Latest V57.5.2 delivery not yet uploaded/tested as of this review.

## PKCI recovery tests (separate from engineering)
| Attempt | Observed | Interpretation |
|---|---|---|
| #01 GitHub-only | independent response saw 129 commits, could not access docs/ADR; some code visible | owner screenshot after V1.0 showed 130; possible stale listing, exact cause unknown. No content acceptance score. |
| #02 direct V1.1 ZIP | owner reported interrupted output and temporary chat lost after reload | no final answer to evaluate; not evidence of knowledge gaps. |
| Next staged recovery | proposed four rounds, verify access, then reasoning and application | pending; see [J010](journal/J010-knowledge-infrastructure.md). |

## Verified V57.5 continuation — 2026-12-13
Earlier historical statements above retained as of their original date; the following actual results supersede pending status. Frozen input SHA256 beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d; raw SHA256 eb6d6d21ef58046f7ad970c8842bfbe5b7f78c89233c5d6b4dcde3a666299508. Integration [48851388574](https://github.com/DSMD1/the-daily-brief/actions/runs/48851388574), source commit 0cbcb271b923fa72b94f3131ea8a2a1dee48d420. Real GitHub/Gemini runs, not mocks.

| Version/run | New / cumulative calls | Results / limits |
|---|---:|---|
| [.1 / 48945177753](https://github.com/DSMD1/the-daily-brief/actions/runs/48945177753) | 6/6 | 24 matches; 2 tasks; format failure, 5 self-tests pass |
| [.2 / 49010501581](https://github.com/DSMD1/the-daily-brief/actions/runs/49010501581) | 3/9 | 24 matches; 2 tasks; 7 self-tests; format failure |
| [.3 / 49110215531](https://github.com/DSMD1/the-daily-brief/actions/runs/49110215531) | 10/19 | 41 matches including partial; 6 tasks; 11 self-tests; 2 HTTP 503 |
| [.4 / 49111217894](https://github.com/DSMD1/the-daily-brief/actions/runs/49111217894) | 21/40 | all 58 matches, all 645 scout IDs, 48 joint; 23 tasks; 13 self-tests; 2 HTTP 503 |
| [.5 / 49113027057](https://github.com/DSMD1/the-daily-brief/actions/runs/49113027057) | 8/48 | all 102 joint; 28 tasks; 17 self-tests; 2 HTTP 503; targeted interrupted |
| [.5 recovery / 49114162363](https://github.com/DSMD1/the-daily-brief/actions/runs/49114162363) | 5/53 | complete, 33 tasks, 45 target/24 validity; 17 self-tests; zero new errors |

Final model requests 16/22/15; ceiling 64, no resets. 47 responses, 6 HTTP 503, 14 logged validator rejections. Final report artifact 16676206552 SHA256 4944a5f83de122353b3f94454abe6a312d05b9c58c4728116ddaf8d0e8b6b35c; encrypted checkpoint 16676331214 SHA256 30401412dd6e5b87f1ce0c44ff556bc38c8869ccdc99d7e28344d4024b23b182; expiry Dec 20 21:16 local. Tested head a61d85db403a2c056c9912463ee7546a4e4782a3, branch dev/v57.5.2-editorial-audit. Original ZIPs retained privately in prepared evidence archive; final accepted rows identical to previous accepted rows. Results are headline-level, not factual accuracy or general recall. See J009 for full counts and reasoning. Engineering tests complete; adoption pending.

PKCI recovery amendment: representative docs-only content assessment followed by actual latest GitHub access; practical acceptance agreed. Initial access/output failures were not content failures. No exhaustive comprehension or deployment claim.
