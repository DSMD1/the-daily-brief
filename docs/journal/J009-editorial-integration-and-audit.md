# J009 — Editorial integration and quality/efficiency audit

Status: engineering checkpoint complete (V57.5.5 success); editorial interpretation/adoption pending. Earlier entries retained as historical statements; dated continuation below supersedes stale operational status.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Determine whether all earlier editorial layers can work together on a fresh collection, then independently test coverage and efficiency before adopting any optimizations. Do not modify production or assume a larger edition is better.

## Implementation and results
V57.5 fresh 805 sources: 114 proposals (160 source IDs)→119 after mixed review→102 units→98 initially qualified→89 planned articles covering 93 events; home 21/category 68. 73 standalone,25 supplementary,4 hold; 24 orphan reviews yielded 19 standalone,5 hold. Four supplementary links need body confirmation. Eight audit nominations already qualified, zero new additions, three identity challenges unverified. Old 58 vs new 89; source IDs 98 vs151, shared79, old-only19, new-only72; 45 old articles shared source,13 did not. Overlap does not equal event coverage. 67 new +9 baseline calls; 11 validator rejects,2 503,1 timeout reported. Scout's 24 local priorities not independently shown beneficial.

## Discussion / proposed diagnostic
| Audit | Design and question |
|---|---|
| Event matching | All 58 old articles vs full 102-event catalog including held; same_event/partial_coverage/related_only/no_match/uncertain, cite original A/B source ownership. Planned vs held separate. |
| Scout | scan all 645 un-nominated sources with catalog; missing independent event or novel information, no requirement to find a number of misses. |
| Joint assessment | historical 16 newsworthiness +4 article-value requests; test joint batches (9 proposed) while retaining independent level/dimensions/reasons and standalone/supplement/hold/uncertain. Efficiency not adopted unless quality acceptable. |
| Targeted review | mechanical risk triggers (held, discrepancies, identity challenge, uncertainty, A/B doubt). Compare contribution against blind audit; may miss unseen risks, retrospective not controlled replacement. |
| Source validity | identify core claims needing verification, attribution, conflicting dates/numbers, major claims, syndicated evidence. Requirements not fact checking. |

## V57.5.1 actual artifact (checked in this session)
Frozen raw SHA and input SHA in CURRENT_STATE/TEST_REGISTRY. `editorial-efficiency-test(1).zip` reports complete=false, ResponseFormatError, 6 requests, 2 saved tasks, 645 unscouted. match_0 duplicate then valid; match_1 valid; match_2 Missing match evidence twice then Invalid reviews across models. No 503. 48 request ceiling is diagnostic parameter. No complete conclusion from five audits. Mock historical result 5/5 tests; 27 simulated calls, replay zero is not real Gemini output.

## V57.5.2 decision/proposal
Preserve two validated batches, existing frozen snapshot, full catalog and strict validators; split unfinished matching batch 12→6, clarify evidence instructions. Patch + workflow delivered during recovery conversation, not confirmed uploaded or run. Reinspect against actual original files and checkpoint format. Do not upload stale interim docs bundled with patch; owner approved checkpoint-level docs. Test runs need successful integration run ID and compatible failed audit resume run ID; verify retention; expired artifacts require explicitly labeled fresh test, not false resume. No actual IDs verified.

## Unresolved and next checkpoint
Complete all five audits and analyze quality before integration. Confirm actual test collector schedule/disable state; preserve V1. Then editorial feedback, source allocation/background, passive tracking, V58 writer, V59 fidelity, category/collection, images/frontend, end-to-end. This journal is interim; append future attempts and outcomes rather than creating file per fix.

## References
F:31126–32077, especially 31414–31775 and 31804–31915. [Current state](../CURRENT_STATE.md), [test registry](../TEST_REGISTRY.md), [ADR-009](../decisions/ADR-009.md), [roadmap](../ROADMAP.md).

## Dated continuation — 2026-12-13, actual artifact and GitHub verification
The owner approved using GitHub Branch + PR to save manual work, retaining final merge approval. Development branch dev/v57.5.2-editorial-audit and PR #1 created; original production unchanged. Direct retrieval of reports and logs verified. The collector was confirmed disabled_manually at checkpoint.

| Version/run | Actual results | Reasoning and next change |
|---|---|---|
| V57.5.1 / 48945177753 | 6 requests, 24/58, 2 tasks, format failure, no 503 | Preserve accepted work; split only unresolved batch |
| V57.5.2 / 49010501581 | 3 new / 9 cumulative, 24/58, 7 self-tests pass | 12→6 focus items reduced payload only about 4.8% (full catalog still present); no progress. Avoid blind repeated splitting |
| V57.5.3 / 49110215531 | 10 new / 19 cumulative; 36 full-batch + 5 partial reviews = 41/58, 11 self-tests pass, 2 HTTP 503 | Individual validation, source overlap hints, exact dedup, targeted retry; exact duplicate removal count zero; A39 repeated event-key issue remained |
| V57.5.4 / 49111217894 | 21 new / 40 cumulative; 58/58 matching, 645/645 scout, 48/102 joint; 13 self-tests pass, 2 HTTP 503 | Same event can have multiple valid evidence pairs; retain all validated pairs, count distinct keys. A39→E077 two pairs accepted; five such rows overall. Prior rejected raw responses unavailable, so diagnosis plausible, not proven for old failures |
| V57.5.5 / 49113027057 | 8 new / 48 cumulative; 102/102 joint; 17 self-tests pass, 2 HTTP 503; target_0 interrupted | Keep both independently validated judgments per unit, replay only unresolved units. Diagnostic-only ceiling raised 48→64, preserve cumulative usage and original per-model budgets |
| V57.5.5 recovery / 49114162363 | 5 new / 53 cumulative, 33 saved tasks, 17 self-tests pass, no new errors; complete | Do not prematurely change code after one target failure; retry compatible checkpoint. All five diagnostics complete |

Actual final report: matching 23 requests, scout 11, joint 12, target 5, validity 2; 6 HTTP 503 cumulative, 14 validator rejections logged. Model cumulative requests 16/22/15. All old accepted rows checked unchanged in final report. Frozen input and raw hashes verified; final encrypted checkpoint ZIP integrity checked without decrypting. Full raw corpus not independently collected again.

### Research conclusions and limits
- 58 old articles: 48 same-event (46 planned/2 held), one partial, nine no-match. Case IDs A11, A19, A20, A23, A27, A30, A31, A56, A57. Some look valuable (local public health, technology, labor market, international policy), but no-match is not a proven loss. Reconcile with scout candidates and full event catalog; source overlap is not event identity.
- 645 un-nominated source IDs scanned; 81 candidates (70 possible missed event, 11 possible new information). Need deduplication, independent importance and novelty assessment, and event identity resolution. Do not add 81 articles automatically or impose category quotas.
- Joint assessment: newsworthiness 66/102 same, article value 77/102 same, both 53/102. Level changes 18 up/18 down, all one level. Decision transitions: 68 standalone unchanged, 16 supplement→standalone, 8 supplement unchanged, 5 standalone→supplement, 3 hold→supplement, 1 supplement→hold, 1 hold unchanged. Totals 73/25/4→84/16/2. Historical two-task 20 requests vs joint 12 including failures (40% fewer), different models/context and historical judgments; not a controlled production result. Examine disagreement cases; preserve two independent decisions, no adoption yet.
- Targeted review: all 45 no_change; prior plan had three identity challenges. Knowing prior decisions may anchor the reviewer; possible explanation only. Test blind vs contextual review on same units before replacing independent audit. Zero changes does not show no problems.
- Source validity: 24 requirements (11 urgent,12 normal,1 routine); some claims introduce information not supported by the specified title (e.g. E006 adds award claim; E014 adds salary claim). These are test outputs, not facts. Preserve fidelity, claim-to-evidence links, source validity/sufficiency distinction. Research requirements can guide Source Department; do not treat them as completed verification.
 
### Accepted engineering choices vs proposals
Isolate test changes; keep strict ownership/ID/status checks, granular compatible checkpoint recovery, full comparison catalog, audit-only bounded request ceiling. V57.5.5 verifies operational feasibility on one frozen snapshot. Exact dedup logic tested by fixtures; no actual exact duplicates removed in these runs. No automatic promotion of joint assessment, targeted review, multi-evidence schema or retry strategy into production. Editorial Feedback Loop, blind-review experiment and source-check integration are proposals to discuss. No mandatory new version to chase arbitrary counts.
 
### Evidence
Integration run 48851388574; final run 49114162363 at tested commit a61d85db403a2c056c9912463ee7546a4e4782a3. Final report 16676206552, checkpoint 16676331214; expiry Dec 20 21:16 local. Private archive prepared containing eight original ZIPs and manifest. Owner retention not assumed. See CURRENT_STATE for hashes and TEST_REGISTRY for run links. PR #1 is not merged at preparation. No raw reports/credentials uploaded to public docs.
