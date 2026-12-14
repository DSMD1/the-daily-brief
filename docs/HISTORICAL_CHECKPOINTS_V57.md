# Historical recovery snapshots through V57.8
Preserved verbatim from main 8c39d39411d3f4d9944bfd91a4931a6dafe838a2. Historical status, NOT current next actions. For current state see [CURRENT_STATE](CURRENT_STATE.md) and [ACTIVE_RESEARCH](ACTIVE_RESEARCH.md).

---

# The Daily Brief — START HERE
Documentation V1.6 — V57.8 lightweight passive tracking checkpoint (owner review via PR #4)

## Recovery protocol
Read [CURRENT_STATE](CURRENT_STATE.md), [PROJECT_CONSTITUTION](PROJECT_CONSTITUTION.md) and [COLLABORATION_PROTOCOL](COLLABORATION_PROTOCOL.md) before changing code. Then consult the domain documents below, the relevant ADR and actual repository revision / test artifact. Do not assume a proposal has been implemented. Do not silently reverse accepted decisions. If source code or evidence is missing, state the gap.

Product: a Traditional Chinese personal daily news magazine, designed to catch up efficiently and understand the world. HK$0 operating target. Live product V1; V2 under development; engineering checkpoint V57.8 scoped passive tracking research concluded; V58 writing next, partial source validity/recovery and full V2 integration pending. Documentation version is independent of these.

## Reading map
| Topic | Document |
|---|---|
| Product and frontend | [PRODUCT_DESIGN](PRODUCT_DESIGN.md) |
| Editorial | [EDITORIAL_HANDBOOK](EDITORIAL_HANDBOOK.md) |
| Architecture | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) |
| Source research | [SOURCE_AND_EVIDENCE](SOURCE_AND_EVIDENCE.md) |
| Reliability | [RELIABILITY_AND_RECOVERY](RELIABILITY_AND_RECOVERY.md) |
| Future | [ROADMAP](ROADMAP.md) |
| Decisions | [ADR index](decisions/INDEX.md) |
| History | [VERSION_HISTORY](VERSION_HISTORY.md), [TEST_REGISTRY](TEST_REGISTRY.md), [Development Journal](journal/INDEX.md) |
| Public presentation | [PUBLIC_TRANSPARENCY](PUBLIC_TRANSPARENCY.md) |
| Documentation operations | [DOCUMENTATION_WORKFLOW](DOCUMENTATION_WORKFLOW.md) |

Status vocabulary: Accepted = design agreement; tested = evidence exists within stated scope; planned = not implemented/confirmed; superseded = not current. Historical test summaries are conversation-derived unless explicitly marked artifact-verified. This draft is not a full code audit. Public documents must pass owner review before upload. Private local archive (or optional private repository) contains searchable original discussion text and source traceability. See VERSION_HISTORY and TEST_REGISTRY for historical anchors. The current public docs are curated, not an exhaustive transcript; practical recovery accepted after later docs-only assessment and live GitHub connector verification; two earlier access/output attempts were incomplete. See [J010](journal/J010-knowledge-infrastructure.md).

For continuity, consult the current open journal alongside CURRENT_STATE. The journal preserves discussion, attempts and outcomes, not authoritative replacement policy. If GitHub access fails, use the latest reviewed full docs ZIP. Check the manifest and read in manageable rounds before assessing content completeness.

At the Dec 13 checkpoint, read J009's dated continuation and CURRENT_STATE before further work. Do not confuse a completed diagnostic with an accepted production change. Verify PR/commit state and available artifacts.

## Current development recovery (Dec 14)
Main remains canonical for reviewed/merged work. Latest unmerged development is in [PR #1](https://github.com/DSMD1/the-daily-brief/pull/1) (dev/v57.5.2-editorial-audit) and stacked [PR #2](https://github.com/DSMD1/the-daily-brief/pull/2) (dev/v57.6-editorial-gap). Check both PR heads/status before concluding main is the latest development checkpoint. The latter holds V57.6.4 plus this documentation draft. Read [J011](journal/J011-editorial-gap-and-relationship.md) and [ADR-013](decisions/ADR-013.md). Private evidence repository: https://github.com/DSMD1/the-daily-brief-archive (owner-authorized access; verify in each recovery). [HANDOVER_PROTOCOL](HANDOVER_PROTOCOL.md) explains how to use both. Do not infer access or unpacking from a file listing.

## Latest recovery — V57.7 (supersedes older status above)
Read CURRENT_STATE, [J012](journal/J012-source-integration.md), [ADR-014](decisions/ADR-014.md), PR #3 and actual artifacts. Latest tested code 8be22aaffc726bdda82eeba1b85a325a3b7962a2; current documentation-only revision not a new test. Original plan unchanged, shadow not adopted. Next discuss passive storyline tracking. Check main and open PR state before coding. Local private evidence bundle prepared; remote archive upload pending.

## Latest recovery — V57.8 (supersedes older status above)
Read CURRENT_STATE, [J013](journal/J013-passive-tracking.md), [ADR-015](decisions/ADR-015.md), [PR #4](https://github.com/DSMD1/the-daily-brief/pull/4) and TEST_REGISTRY. Latest tested code 611988d640aeb8e197a6c5bdce88e5e61c792594. Main remains canonical for merged work; this docs checkpoint is not a new test. Next discuss V58 Writer design. V57.7 archive status amendment (Dec 15 SGT): PR #3 merged to main d5673f5bf36146e718eacfc9dd6f28525ce03d1a after owner upload; private repository listing rechecked, the-daily-brief-v57.7-evidence-private.zip, 5,497,314 bytes, Git blob bdeea4f5deacad67426204bfae5794ab8703d9e2. Supersedes older pending-upload statements; encrypted contents not independently decrypted.


---

# Current State — development checkpoint
2026-12-15 SGT. PKCI V1.6 draft, [PR #4](https://github.com/DSMD1/the-daily-brief/pull/4), dev/v57.8-passive-tracking. Main d5673f5bf36146e718eacfc9dd6f28525ce03d1a (PR #3 merged), latest tested code 611988d640aeb8e197a6c5bdce88e5e61c792594. V57.8 scoped component research concluded; not production adoption.

## Verified V57.8 checkpoint
[J013](journal/J013-passive-tracking.md), [ADR-015](decisions/ADR-015.md), TEST_REGISTRY. V57.8.1: 18 days/237 V1 proxies, 9 tests, 12/12 selected pairs top5 both modes; title/URL 262 vs expanded 1030 candidates. V57.8.2 final 49329985308: 19/19 historical pairs + 6/6 controlled expectations, 19 tests, cumulative 13 attempts, residual scope and novelty errors. V57.8.3 final 49332186351: 28/28 tests, 14/14 pair reviews across seven of eight sampled events, 5 attempts. 188 prior records, 14 days, 49 excluded. All 102 ledger hashes/source lists match frozen original; 89 primary, four supplements, nine held; 89 articles. 71 title candidates, 80 reserve candidates, 54 events with any candidate (13 reserve-only), 48 none. All hints unverified; no editor/source action or writer evidence. Five same/three related/six different hints; known false-merge risk, reserve mostly unrelated. No adopted shadow or final ranking; no fresh integrated daily output. Simulated optional model failure preserved plan; live total outage/end-to-end untested.

## Next recommended action
Consolidate evidence privately and owner review/merge PR #4. Then discuss V58 Writer: reuse V56 writer, event-scoped evidence, source restrictions, attributed context, appropriate reader depth, evidence-supported narrative, retain partial recovery/identity flags; no historical proxy as factual evidence. V59 fidelity and fresh integrated multi-day tests remain. Lightweight passive tracking design accepted, test sidecar non-consumable; actual adaptive scheduling, true historical V2 ledger including unpublished events, durable IDs and reader-facing history remain integration work. No automatic suppression or active tracking. Final User Handbook at V2 acceptance.

V57.7 archive status amendment (Dec 15 SGT): PR #3 merged to main d5673f5bf36146e718eacfc9dd6f28525ce03d1a after owner upload; private repository listing rechecked, the-daily-brief-v57.7-evidence-private.zip, 5,497,314 bytes, Git blob bdeea4f5deacad67426204bfae5794ab8703d9e2. Supersedes older pending-upload statements; encrypted contents not independently decrypted.
V57.8 evidence downloads verified, private bundle to be preserved outside expiring Actions; remote upload not yet confirmed. See registry and J013.

## Historical checkpoint text below (superseded status/next steps)
# Current State — development checkpoint
2026-12-14 (SGT). PKCI V1.5 checkpoint draft on [PR #3](https://github.com/DSMD1/the-daily-brief/pull/3). V57.7 scoped source integration research concluded; not production adoption. Main observed c497b82be59ab6e4051d7f4823108e2db19a84e3; tested branch commit 8be22aaffc726bdda82eeba1b85a325a3b7962a2. This documentation-only commit is not a new test result. Main remains canonical for reviewed work.

## Latest verified checkpoint
See [J012](journal/J012-source-integration.md), [ADR-014](decisions/ADR-014.md), [TEST_REGISTRY](TEST_REGISTRY.md). Final V57.7.3 run [49317479198](https://github.com/DSMD1/the-daily-brief/actions/runs/49317479198), 14/14 tests, 4/4 context tasks, 9 cumulative requests, 10 spans (8 background/2 analysis), previous three rows identical; no new search or extraction. All available, no live no-context or research-needed decision, E063 supplement not selected. Handoff 12 events/35 probes, 19 bodies; validity 11/12 partial, three recovery events 0/3, scope 6/6, shadow one article→two candidates; 88 unchanged. Original 89 articles/93 planned events/9 held unchanged, shadow 90 not adopted. 41 AI attempts across separate pilots. No actual body truth verification, no final ranking, no writer consumption, no fresh daily integrated validation.

## Agreed next action
Conclude historical V57.7 tests, preserve limitations and evidence. Recommend discuss V2 passive cross-day Storyline tracking before implementation, then V58 Writer and V59 Fidelity. Preserve V56 research architecture; defer direct-source coverage/ranking and fresh external background research tests to useful new data, not repetitive wrapper retries. Keep three unresolved no-body cases and all review flags; no background/analysis as core evidence. No production change or merge without owner approval. Final User Handbook should explain all accepted policies and implementation limits, not just successes. Full system acceptance, multi-day end-to-end, source/website/category/image/About, API capacity, V2 launch remain pending.

## Evidence recovery
Local consolidated private V57.7 bundle prepared (see TEST_REGISTRY). Original encrypted V57.5 raw checkpoint downloaded. Private repo upload not yet done; preserve outside expiring Actions. Encrypted bodies not independently decrypted. Public docs are curated, no raw copyrighted bodies/secrets.

## Historical checkpoint text below (superseded status and next actions)
# Current State — development checkpoint
2026-12-14 (HKT/SGT). PKCI V1.4 checkpoint draft, stacked PR #2. V57.6 scoped identity research complete; no production adoption. Main verified fff484aedbd8cf5f8ecb90a6a76b50c721743fc8; PR #1 head c15fd82db34edaebda254ecef4ff819de8ecadbb and PR #2 tested head ab9be9d6fae40ce4995ff7a1ba94ac6b4fc98047, both open/unmerged at verification. Read the newest PR head for this documentation-only revision; never mistake it for a tested code SHA. Main remains canonical after explicit owner review/merge.

## 2026-12-14 checkpoint — V57.6.4 complete (SGT)
Engineering research checkpoint complete; not a release or automatic adoption decision. The owner approved lightweight identity handling and final scoped integration verification rather than a new graph, extra daily auditor, or endless tuning. The candidate is opt-in (relationship_mode=True) in test_editorial_integration.py; legacy remains default. Do not treat shadow merges as accepted article decisions. V57.6.4 [run 49146588512](https://github.com/DSMD1/the-daily-brief/actions/runs/49146588512), code head ab9be9d6fae40ce4995ff7a1ba94ac6b4fc98047, 21/21 fixture tests, 9/9 real title-pair reviews, 2/8 cumulative Gemini requests, zero new requests on resume, all 160 unique nominated source IDs preserved. Exact replay of old 89 articles, 93 planned events, 9 held, 4 supplements, 2 source-ownership conflicts. Shadow 102→100 units, two tentative merges and two articles needing reassessment. Residual multi-event contamination (Nvidia pay vs testimony/chip policy; political succession vs reactions/phone call) means both tentative merges are NOT accepted as semantic improvements. Existing mixed units cannot be decomposed from this shadow run. No new full edition or real downstream A/B, and no proven daily API savings. See [J011](journal/J011-editorial-gap-and-relationship.md) and [ADR-013](decisions/ADR-013.md).
Next: close this bounded identity study; discuss Source Department integration, evidence/identity validity, resource allocation and background research, using the provisional plan and previously completed V56 tests. Source/body evidence can nominate a bounded identity correction and trigger reassessment of affected decisions; do not silently rewrite the event or auto-attach related events. No new blanket audit. Broader coverage gap, joint assessment adoption, cross-day passive tracking, V58 writing, V59 fidelity, fresh multi-day and actual production V2 launch remain open. Reopen identity specifically if material failures appear, not for 14/14 tuning.

## Prior V57.5 checkpoint (historical; superseded next action below)

## Verified state
- Live product V1; V2 under development. Main observed at `fff484aedbd8cf5f8ecb90a6a76b50c721743fc8` (daily news data update). No production source/workflow changed by the audit branch. Current deployment output has not been independently fact-checked.
- V57.5 frozen integration: 805 sources, 114 proposals, 119 after mixed review, 102 event units, 89 planned articles covering 93 events, 21 homepage / 68 category only; old baseline 58 articles. 67 new + 9 baseline requests. Provisional headline-level plan.
- V57.5.5 final engineering test: [run 49114162363](https://github.com/DSMD1/the-daily-brief/actions/runs/49114162363), success, 17/17 self-tests; 53/64 cumulative audit requests, 33 saved tasks. Final run used 5 requests, no errors. All six audit JSON reports and frozen integration report inspected; previously accepted rows are unchanged.
- Test code commit `a61d85db403a2c056c9912463ee7546a4e4782a3` on `dev/v57.5.2-editorial-audit`; [PR #1](https://github.com/DSMD1/the-daily-brief/pull/1). Test-only patch `patch_editorial_efficiency.py` and `.github/workflows/test-editorial-efficiency.yml`; original `test_editorial_efficiency.py` patched at runtime. Test-only changes are not production integration. PR unmerged at time of checkpoint preparation; verify latest state before subsequent changes.
- Test News Collector (`.github/workflows/test-collector.yml`, ID 432541604) independently confirmed `disabled_manually` on Dec 13. Do not disable V1 daily workflow.

## Five completed diagnostics (not final editorial quality acceptance)
1. Event matching: 58/58 old articles reviewed against all 102 units, 48 same-event (46 planned, 2 held), 1 partial, 9 no-match. No-match is a review candidate, not a confirmed omission.
2. Scout: 645/645 un-nominated source IDs scanned, 81 nominations (70 possible missing event, 11 possible new information). Not 81 distinct or important events.
3. Joint assessment: 102/102 two-decision pairs. Newsworthiness agreement 66/102, article value 77/102, both 53/102. Level shifts 18 up/18 down, all one level. Standalone 73→84, supplement 25→16, hold 4→2. 20 historical requests vs 12 diagnostic requests including failures; not a controlled proof of quality or integration savings. Do not adopt yet.
4. Targeted review: 45/45, all no_change. Potential anchoring bias; not proof original decisions correct or targeted review useless. Do not replace independent audit.
5. Source validity: 24/24 requirements, 11 urgent/12 normal/1 routine. Some claims exceed selected title evidence; these are verification requirements, not fact checks or permission to publish.

## Previous next action (historical, before V57.6; superseded above)
Review nine unmatched old articles and 81 scout nominations together, reconcile event identity, novelty and actual importance, retain accepted editorial policies and avoid adding duplicates or quotas. Compare concrete joint disagreements and investigate targeted review independence. Design bounded Editorial Feedback Loop with evidence before changing architecture; then source allocation/background, passive tracking, V58 writing, V59 fidelity and downstream milestones. Do not rerun the completed audit or raise budgets without a specific reason. Fresh multi-day validation remains required.
 
## Reproducibility and private archive
Frozen integration run 48851388574; input collection 2026-12-11 18:48:53 UTC. Raw SHA256 `eb6d6d21ef58046f7ad970c8842bfbe5b7f78c89233c5d6b4dcde3a666299508`; canonical integration JSON SHA256 `beb1f325d17cbaeb8d0fc2950a48ad390eddd2063101c998dd5179610746743d`. Final report artifact ID 16676206552 and encrypted checkpoint 16676331214; original expiry Dec 20 21:16 HKT/SGT. Verified private backup ZIP `the-daily-brief-v57.5-evidence-private.zip` prepared with integration report, six audit reports, final encrypted checkpoint and hashes. Owner should retain locally; no public raw artifact upload. Restore needs compatible code and original secret; never expose credentials. No assumption owner downloaded archive.
 
## Knowledge continuity
PKCI V1.2 uploaded and practical recovery accepted; actual connector access to latest docs confirmed, no further recovery exams required unless material gap appears. Continue same conversation at checkpoints when practical, switch only for context risk or owner preference. See [J009](journal/J009-editorial-integration-and-audit.md), [J010](journal/J010-knowledge-infrastructure.md), [TEST_REGISTRY](TEST_REGISTRY.md), [ROADMAP](ROADMAP.md). GitHub remains canonical; original private archive is searchable, not exhaustively read.

## Dual-repository recovery state
Private archive DSMD1/the-daily-brief-archive confirmed private and owner-authorized; original full conversation DOCX, searchable history ZIP V1.1 and V57.5 evidence ZIP uploaded and listed. Both ZIPs retrieved as full-length Base64 with matching Git blob identifiers; full extraction directly from remote and remote DOCX reading remain unverified. Do not request repeat uploads of existing files by default. V57.6 report and checkpoint artifact IDs/hashes in TEST_REGISTRY; preserve a private evidence backup before Actions expiry. Archive upload is separate from this public documentation commit. No secrets, raw conversations or unreviewed report contents in public docs.
