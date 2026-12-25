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

## Verified V57.6 continuation — Dec 13 UTC / Dec 14 SGT
Frozen V57.5 integration run 48851388574, canonical hash beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d. All five successful JSON reports inspected locally. Each test is a selected headline-level diagnostic, not verified facts.
| Version / final run | Requests | Result |
|---|---:|---|
| V57.6 / [49118186903](https://github.com/DSMD1/the-daily-brief/actions/runs/49118186903) | 20/36 | 110 sampled sources incl 90 nominations; 100 groups (83 candidate groups); 33 high/exceptional standalone no-match candidates |
| V57.6.1 / [49136747481](https://github.com/DSMD1/the-daily-brief/actions/runs/49136747481) | 27/36 | 116 unique pairs, 22/41 groups split provisionally, 62 parts reviewed, 25 priority candidates |
| V57.6.2 / [49141735791](https://github.com/DSMD1/the-daily-brief/actions/runs/49141735791) | 23/24 | 52 paired reviews; 42 agree; 4 contextual groups; no controlled superiority claim; 8 fixtures pass |
| V57.6.3 / [49143452246](https://github.com/DSMD1/the-daily-brief/actions/runs/49143452246) | 2/8 | 13/14 preselected cases, 10/10 fixtures, sources retained |
| V57.6.4 / [49146588512](https://github.com/DSMD1/the-daily-brief/actions/runs/49146588512) | 2/8 (0 new on resume) | 21/21 fixtures; 89 articles exact original replay; 9 shadow pairs; 102→100 tentative units, 160 sources retained; 2 proposed merges require reassessment |
Failed/intermediate runs: 49139732497 (16 attempts, 50 paired reviews, 429/503/format), 49141028890 (19, no new accepted rows), 49143228256 (fixture KeyError, 0 model calls), 49145698463 (9 accepted pairs, 2 calls, final exact() parameter TypeError). Retain these lessons; no new model calls needed on final .4 recovery.
| Version | Report artifact ID | ZIP SHA256 | Canonical JSON SHA256 |
|---|---:|---|---|
| .6 | 16677737581 | 5d14d4fde2ea243b54ebcc4b682a20d87ee395433769f009d5285206fe4c0834 | 605b940914947fb71b5dbcf3c47f7719afb18afaec942fa7f34cf1ab8389b4c7 |
| .6.1 | 16686500489 | 8f8252d55afdc128f0b6006c9e81f2297076ebe188ed97897938c445b6348625 | dbc760e93ee1de58335996bbf5de6cd5e4cc8cff7489b741c5d60632754cc804 |
| .6.2 | 16687359266 | 785b7efbcb99c75975d763cda0a6b888d31ab6c422d8f6e13480acf360226591 | 669c94cc65bdd05b456df50874a0f7f0f6eb4c5bada8b0a28d90af53fbb8a31a |
| .6.3 | 16687524590 | 1edbcf67ab7f8980939952b0bc43d8fb1b96f89a230e101486f506f83fef49ec | 61fc2f063441acbf6c3e0c755613eec2e9cb2d6d2e49fa68c91f393f61fa7ba0 |
| .6.4 | 16689324076 | ba348dcd4a619fe6d495f10bf3f89fbb93eb0ba6cb4b9b9159bfc534b39480d1 | 6019e6b241b71fe3a88ccc5b197be2722f0f97319eb96065fc0041976c613ab2 |
Final .4 tested commit ab9be9d6fae40ce4995ff7a1ba94ac6b4fc98047; checkpoint artifact 16689643817, ZIP SHA256 8a458379ef1147d28e29d6aedba0b750cb9235d91c9e956208d6d9920c18851a, expires 2026-12-21 02:24:37 SGT. Other V57.6 artifacts expire Dec 20/21 local; original integration report earlier. Workflow .github/workflows/test-editorial-efficiency.yml on dev/v57.6-editorial-gap; last input integration_run_id 48851388574, resume_run_id 49145698463. No re-run required absent specific problem. See J011 for residual editorial limitations.

## V57.7 Source integration (artifact-verified, Dec 14 SGT)
All runs manual, isolated dev/v57.7-source-integration, workflow .github/workflows/test-editorial-efficiency.yml. Frozen original 48851388574. Scope and limits in [J012](journal/J012-source-integration.md). Do not infer end-to-end quality from fixtures or successful Actions.
| Stage | Run(s) | Result |
|---|---|---|
| Handoff | 49284194864 | 22/22, 35 unique probes, 19 bodies, 12 sampled events, 0 AI |
| Validity | 49286563586, 49288220164, 49289948751 | final partial, 19/19 fixtures, 11/12, 21 attempts; E015 pending |
| Allocation | 49295714604 | 3/3, 12 routed, 4 queries, 22 occurrences, 0 probes |
| Recovery | 49305961635 | 9/9, 12 probes all Google unresolved, 4 feed HTTPError, 0/3 recovered |
| Scope | 49308551523 | 27/27, 6/6, 10 attempts, 4 nominations |
| Feedback | 49311146072 | 16/16, 1 attempt, 88 unchanged, 89→90 shadow only |
| Context | 49314375380, 49317479198 | 14/14, 3/4→4/4, cumulative 9 attempts, 10 spans, all available |
Final context tested commit 8be22aaffc726bdda82eeba1b85a325a3b7962a2. Resume input 49314375380; no further run needed for this historical sample. All current plan counts/flags retained. 41 AI attempts over separate pilots, not a daily budget.

| Stage | Public report artifact | Encrypted checkpoint artifact |
|---|---:|---:|
| Frozen V57.5 | 16559824006 | 16560018751 |
| Handoff | 16750346164 | 16750271243 |
| Validity final partial | 16751792410 | 16751652547 |
| Allocation | 16754163925 | 16753999398 |
| Recovery | 16761092422 | 16761881936 |
| Scope | 16763380543 | 16763420552 |
| Feedback | 16763517627 | 16763512549 |
| Context first | 16765192461 | 16764039541 |
| Context final | 16768747204 | 16768211988 |
Final context report ZIP SHA256 ca22f916ba053cbeb0497b3b1b6ac522c228620298e66dfe1386f8e4b9d7d6c3; canonical JSON 40e9587dee8ec958ecee9595d3d3244c746e40dec36852d24475c5da54a926e0; checkpoint ZIP b90d649ccadbe538f14fcca33ba0440a9fa03adb161bb02073bfe53a43d5b95f; expires Dec 21 23:08 SGT. Original frozen checkpoint ZIP 9e95d26426adbefe4876bce811289d372488134493d0b138452409000ad45120 downloaded before expiry. Local private bundle the-daily-brief-v57.7-evidence-private.zip contains 21 ZIPs plus manifest (5,497,314 bytes; SHA256 e2b3a0a663c5ae840b395bd68b9da0740e8fa06d79ad0a445c1a21ab35b154c8), CRC checked; private repo upload not verified/performed. See PR #3 for per-run hashes. Encrypted contents not independently decrypted. Preserve backup outside Actions.

## V57.8 Passive tracking (artifact-verified, Dec 15 SGT)
| Stage | Run | Actual result | Report / encrypted checkpoint artifacts |
|---|---|---|---|
| Index | 49325365892 | 9/9 tests, 237 proxies, 12/12 top5 both, zero calls | 16773279454 / none |
| Semantic first | 49327514131 | 18/18, 15/25, 7 attempts | 16776830632 / 16776995526 |
| Semantic resume | 49328962289 | 18/18, 20/25, 11 cumulative | 16776846538 / 16775642878 |
| Semantic final | 49329985308 | 19/19, 25/25, 13 cumulative | 16775373869 / 16776722214 |
| Passive integration | 49332186351 | 28/28, 14/14, 5 attempts, original plan preserved | 16778670234 / 16778026144 |
Final tested SHA 611988d640aeb8e197a6c5bdce88e5e61c792594; final report ZIP SHA256 9cccd023bd6723280d59dd812806e906784c552d445a8799637e8ab52bf9ea7e (12539 bytes), canonical 1bf4762a287dc2bc7fe005a672cadcb8fba8d774e76deca97df43499c6979bdb; encrypted ZIP SHA256 6af984872536a50fe0cd9aa8daffeb6f7f375fd0f13cfcc351f310528a9c859c (23651 bytes). Both CRC and SHA verified, expire Dec22 00:16 SGT. Semantic final canonical ef83577ce8cf7b51361c40a5e78a3b3974abaac52f6b9c8998c5c2fa67490c5f; index canonical e144af86f1f8049eeb27cb8e862b1e3a44eb15ca5a357324a0fc54644f980ef9. Per-run hashes and findings in PR #4. 18 AI attempts across semantic and integration pilots, not daily budget. Historical source bodies not verified; no factual accuracy claim, no real production fallback run. V57.7 archive status amendment (Dec 15 SGT): PR #3 merged to main d5673f5bf36146e718eacfc9dd6f28525ce03d1a after owner upload; private repository listing rechecked, the-daily-brief-v57.7-evidence-private.zip, 5,497,314 bytes, Git blob bdeea4f5deacad67426204bfae5794ab8703d9e2. Supersedes older pending-upload statements; encrypted contents not independently decrypted.

## V58.1 Writer handoff (actual artifact verified, 2026-12-15 SGT)
PR #5 dev/v58-writer tested SHA 90ee9888d3d0926e342a3f3036bee006834da141, manual workflow test-editorial-efficiency.yml, run [49339088786](https://github.com/DSMD1/the-daily-brief/actions/runs/49339088786). integration_run_id 49317479198, resume blank. Logs 8+6+12=26/26 checks, 0 AI/search/extraction. 89 articles, 93 planned events, 9 held, 12 sampled: 6 core supported, 2 deferred scope, 2 limited recovery, 1 pending validity, 1 analysis not selected; 81 not assessed. 6 draft candidates (E032,E038,E064,E023,E033,E069), 14 core materials, 8 background, 2 analysis, 15 detail references. E038/E064 have unready supplements E063/E015 respectively. Report artifact 16781019361 ZIP 11292 bytes SHA256 b01262040a5a98b09f3655e2c98e8da70e4f91ff45c885631537d9b80ae429c9, downloaded CRC and SHA matched; package SHA256 9478988746c8df2b2b0a04ff3bd5d9d6ee9f6d476cfd49649110372fdf3865c6 recorded in report, not independently decrypted. Encrypted checkpoint 16781169245 ZIP 108854 bytes GitHub metadata SHA256 5cd221110f07067638296a926356532f77920b2e98076bf7591986c84019aace; not independently downloaded/decrypted at time of audit. Expiry Dec 22 00:46 SGT. Preserve private evidence before expiry. No writing, fresh data, semantic truth/fidelity or publication. See J014.

## PKCI V1.7 continuity evaluation (separate from engineering)
Second actual handover recovered code/run but missed full V58 working research plan; original transcript supplement needed. Conversation 002 full body extraction CRC verified; corpus scan and focused comparison identified gaps (J015); candidate docs under review. Independent docs-only recovery acceptance NOT yet run; no claim of equivalent understanding. See RECOVERY_ACCEPTANCE.

## PKCI V1.7 fourth-conversation amendment (2026-12-15)
Live main and both open PRs verified; Writer run 49339088786 confirmed completed success at 90ee9888d3d0926e342a3f3036bee006834da141; artifact metadata confirmed unexpired, no repeat ZIP verification/decryption or new run. Conversation 003 body CRC verified, focused recovery (J015), disqualifying this session as independent docs-only evaluation. Candidate collaboration-first Knowledge Unit/commands and task 11 added; independent acceptance remains pending. No new AI news requests or production changes.


## V58 development-branch test history (retained dated records; superseded statuses remain historical)


## V58 interim checkpoint (2026-12-18)
See [J014 interim evidence index](journal/J014-V58.3-interim-handover.md) and PR #5 detailed per-run anchors. Last tested .5i run50222335740, SHA deb6b58a40eb3832d9918180d555c0a3abd7c538, 45/45 fixtures, eight calls, seven valid; no semantic acceptance. .6 engineering SHA dbabb6b29b67926d41e13342a84dd4b25908c8a0, 15 fixtures defined, max2 calls proposed, no run found. No production change. Earlier main registry must be reconciled, not overwritten.


## V58.3.6 actual result (2026-12-18)
Run [50272961616](https://github.com/DSMD1/the-daily-brief/actions/runs/50272961616) job155059696961, head18904ad5f8df3fb1eb42975e26594c9f9640d522, 15/15 fixtures, two accepted draft structures, two Gemini 3.1 Flash-Lite calls, no search/fallback/retry. T04 same 48 core units vs +2 background spans/metadata/cautions; 4696 vs5163 tokens, total9859. No explicit use of both background spans, no clear incremental reader value, non-use may be warranted; both drafts contain material arithmetic/scope/qualifier or depth limitations. One familiar event only, no generalization or publication. Private manifest/evidence paths, hashes and semantic review in [J014 KU10](journal/J014-V58.3-interim-handover.md#ku10--v5836-actual-writer-background-comparison-and-phase-closure-2026-12-18). Public metadata artifact17214848422, 581 bytes, expires Dec25 18:08 HKT (ZIP not separately downloaded). Previous .6 pending pointer superseded. No new production behavior.


## V58.4.1–2 actual results (2026-12-18)
- .1 run50279638059 #86, 18/18 fixtures, four offline scope projections, A28/D*144, zero Gemini; private evidence and limits [J014 KU13](journal/J014-V58.3-interim-handover.md#ku13--v5841-actual-remote-result-2026-12-18).
- .2 [50294449039 #87](https://github.com/DSMD1/the-daily-brief/actions/runs/50294449039), tested 3cfd62947d476eb74e4c4aa78e3d73191c548aab, job155132499040, 21/21 fixtures, 788 new entries/34 of35 feeds, 12 groups/28 candidates/15 retrieved bodies, 26 extraction fetch_once, zero Gemini; public artifact17224473135 (expires Dec25 20:23 HKT), private manifest and details [J014 KU15](journal/J014-V58.3-interim-handover.md#ku15--v5842-actual-fresh-acquisition-and-proposed-paired-plan-2026-12-18). No actual writing, no source authority, no production approval. Next paired plan is proposed only.


## V58.4.3 actual result (2026-12-18)
[Run50306149306 #88](https://github.com/DSMD1/the-daily-brief/actions/runs/50306149306), tested25637dfbf7dcf68e6306da7d7fee900120b6bb42, job155172302326, 52/52 fixtures; five Gemini 3.1 Flash-Lite attempts/15406 tokens, 4 accepted research structures, 1 invalid A Writer, zero D* calls and zero matched pairs. No retries or quota failure; stop complete not quality acceptance. Artifact17231595815 918 bytes, expiry Dec25 21:36 HKT, original evidence and offline diagnosis [J014 KU17](journal/J014-V58.3-interim-handover.md#ku17--v5843-observed-zero-matched-pairs-diagnostic-recovery-proposed-2026-12-18). Proposed seven-call continuation not approved or implemented. No publication authority.


## V58.4.3 Recovery actual result (2026-12-18)
[50324758676 #89](https://github.com/DSMD1/the-daily-brief/actions/runs/50324758676), tested994bba7853638b8502bc913c547abe4fa681e5de, job155236613475, 60/60, 6 new/11 cumulative attempts, 18959/34365 tokens, 4 structural valid Writer outputs, 2 matched blind-eligible pairs, N01/N05 D ID1 rejected, N05 A skipped; original run unchanged. Artifact17238727392 (expires Dec25 23:19 HKT), private manifest and replay/reader review [J014 KU19](journal/J014-V58.3-interim-handover.md#ku19--v5843-recovery-actual-result-and-blinded-reader-assessment-2026-12-18). Exploratory only, no publication/architecture adoption.


## V58.4.4 actual result (2026-12-19 HKT)
[50334172241 #90](https://github.com/DSMD1/the-daily-brief/actions/runs/50334172241), tested307258a462ef3b09bc188a16252b18a95161544e, job155269440915, 48/48 offline, 8 pinned historical views bind; 792 articles/34 of35 feeds/222 direct/208 eligible/2 lexical groups/4 attempts/3 bodies/6 extraction calls/0 Gemini. No genuinely fresh independent multisource pair after review; no writing. Artifact17243781034 expiry Dec26 00:07 HKT; evidence [J014 KU21](journal/J014-V58.3-interim-handover.md#ku21--v5844-actual-remote-result-and-fresh-multisource-coverage-limitation-2026-12-19-hkt). No source/publication authority or architecture adoption.


- V58.4.5 source expansion, local 56/56 including 8 new offline fixtures; YAML parsed. Manual diagnostic pending; no live feed/source validity/novelty/writing claim. See J014 KU22.

- V58.4.5 remote #91 run50442304207: 56/56, 214→326 direct metadata, 2→10 hints, 7/8 supplemental RSS, 12/21 bodies, 3 dual-body groups (not 3 eligible), zero Gemini; held-out cases pending review/owner approval, no baseline body comparison or production adoption; KU23.

- V58.4.6 local25/25 (17 existing contract+8 new), actual frozen-case preflight, synthetic projection both, no live requests; conditional provenance/Writer workflow pending, KU24.

- V58.4.6 actual run50457088484: 25/25 remote, 1/2 provenance eligible, 3/6 model calls, 1 matched structural pair; D* reader preference with fidelity issues both; A7920 vs D5807 tokens, 9 vs35 units, archive SHA verified/replay exact. One case, not production or cost proof. KU25.

- V58.4.7 local45/45, actual two-draft human reference replay11 edits (A5/D6) including one omission, unchanged spans/expected hashes verified. No Gemini, not AI correctness, remote pending. KU26.

- V58.4.7 actual remote #94 run50651655488: 45/45, human reference replay A5/D6, one omission, unchanged spans, 0 calls, three manifest hashes verified and two files match local exactly. No AI semantic detection. KU27.


## V58.4.8 bounded live Fidelity diagnostic (implementation verified locally; live pending)
57/57 local contract fixtures (17+8+20+12); frozen actual M07 original A/D preflight passed, same 35 scoped units, no AI requests. Workflow a75df8656b29617785a505c1247a87378a8e058e. One request per draft max2 Gemini3.1 Flash-Lite, no retry, free-tier confirmation required, private research/v58.4.8, public writer-fidelity-live-test aggregate. No model correctness/entailment/reader-quality result yet; known development case only. See KU28.


## V58.4.8 actual live result (KU29)
Run50659041829 #95, 57/57 fixtures, two Gemini3.1 Flash-Lite requests, archive6/6 SHA256 and exact frozen-payload/response replay. A1/D3 local proposals, untouched spans verified; one clear benefit, one harmful date deletion, one mixed watch correction, one ambiguous title correction; reference A0/5 D1/6 addressed (nonexhaustive, not accuracy rate). Total A+F13022/3, D+F11486/2; D+F +45.0% vs A alone. Neither publication-ready, one familiar development case; no further API authorized. See KU29.


## V58.4.9 offline authority implementation (KU30)
77/77 fixtures local; actual frozen .48 four proposals replayed with pinned retrospective analyst decisions: A0/D1 candidate edits, 2 held, 1 rejected; untouched spans verified, zero Gemini, no publication/semantic authority. Synthetic tests verify decision-policy contract, not semantic extraction. Remote replay pending, workflow460e420ec6e6a2938f7ada92584c5759e3a69fab. See KU30.


## V58.4.9 actual remote result (KU31)
Run50660000137 #96 77/77, zero Gemini, archive3/3 SHA256+bytes verified; review and summary byte-identical local. 1 permit/2 hold/1 reject, A0/D1 candidate edits, supported timing preserved. Analyst-adjudicated regression; no model capability/accuracy/publication claim. Next fresh diagnostic proposed, no new API authorization.


## V58.5.1 fresh Fidelity acquisition implementation (KU32)
73/73 local regression fixtures, real 62-record historical index preflight, zero Gemini/network collection locally. Fixed multisource rank, S1/S2 screen, semantic novelty/provenance/reference pending; workflow f90cf0ddba034d49c733cd2e88a7b1aeb08bfca6. Actual fresh collection pending; no semantic or publication authority.


## V58.5.1 actual fresh acquisition (KU33)
Run51058723821 #97, 73/73, zero Gemini, archive8/8 rehashed, candidate rank/screen exact replay. 738 ordinary rows/33 of35 feeds,338 direct,10 pairs/20 observations,15 bodies/5 paywalls,5 pending screens. M04/M06 provisional scoped30/27 units and pre-generation reference; original-page provenance pending. No final eligibility or model authorization.


## V58.5.2 fresh D Writer implementation (KU34)
55/55 local fixtures, pinned original 30/27-unit views, no gold, exact binding. Both provenance cases required before any call, max2 distinct D-only requests, no retry/fallback or Fidelity. Workflow a996e3c5a439b19c4aa4df4e90777bee5786cef1; remote pending, no actual model quality/semantic/publication authority.


## V58.5.2 actual fresh D baseline (KU35)
Run51063015798 #98,55/55, archive7/7 rehashed, four named bylines/body hashes pass,6 HTTP,2 D Writer calls, exact binding/response replay. M04 4666/M06 4508 tokens, 9174 total, both core and substantial quality but residual source/fidelity issues. Baseline frozen pre-Fidelity with 5/6 nonexhaustive opportunities, varying severity; no accuracy or publication claim. Fidelity max2 proposed separately, no budget authorized.


## V58.5.3 fresh Fidelity implementation (KU36)
95/95 local fixtures, actual .52 Writer originals/baseline pinned and replayed, same 30/27 original units; unchanged .48 Fidelity and structural patch guard, 2 requests max, no retry/Writer/reacquisition. Random original/candidate labels, no matching candidate when held/invalid, no semantic authority. Workflow d7458fb82cb5a3004b6023dcea84a010443a09a8; live pending, 0 API locally. See KU36.


## V58.5.3 partial live result (KU37)
Run51066220287 #99 failure M06 transport;95/95 fixtures,2 attempts, archive6/6 rehashed, M04 response/patch and all bindings/summary replay. M04 one supported context addition,0/5 known material/mixed issue opportunities resolved, offline authority held; 4666+4290=8956 (+91.9%); M06 no response/usage unknown, not semantic failure. Incomplete study, no pooled accuracy or additional budget. See KU37.

## V58.6–13 later research evidence index (2026-12-25)
For actual run/head/job/manifest data, earlier V58.6–13 tests and failures see [J014 KU38–93](journal/J014-V58.3-interim-handover.md) and [exact historical working-state records](V58-WORKING-STATE-HISTORY.md). Key latest milestones: V58.7.2 run 51588062158, 266 tests and four accepted responses/two fictional pairs, no clear best prompt (KU61); V58.10.4 run 51631084488, 143 tests, one new Fosse Writer response, aggregate three attempted/two structural accepted (KU75); V58.11.2 run 51654949867, 176 tests, shadow/catch-up contract only (KU79); V58.12.2 run 51732217653, 201 tests, empty Accuracy findings/0 of 4 known opportunities, not clearance (KU83); V58.13.5 run [51750288278](https://github.com/DSMD1/the-daily-brief/actions/runs/51750288278), 261 logged tests, four private output hashes/lengths and exact offline replay, one limited shadow brief, no new source/model or publication, actual browser not tested (KU93). Not release validation.
