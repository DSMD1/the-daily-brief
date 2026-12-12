# J009 — Editorial integration and quality/efficiency audit

Status: OPEN / interim; V57.5 completed provisional plan; V57.5.1 interrupted; V57.5.2 unverified proposal.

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
