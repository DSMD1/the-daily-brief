# J005 — Source & Evidence Department

Status: V56.1–V56.6 historical stage acceptance; downstream issues pending.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Previous 59-story sample: 47/59 body text, 8/10 Essential body, 49/59 single media, 10/59 multi-media. Prior enrichment mostly happened only if no body existed and title similarity threshold (~80%) could miss different headlines for same event. Move beyond single-source summarization.

## Discussion and exploration
Initial layers recovery/accessibility, enrichment/diversity, validation/relevance. Assistant initially suggested varying source counts by placement (2–4 for Essentials, etc.), but not eligibility thresholds; later discussion settled on sufficiency and value, not a fixed count. Owner and assistant refined the mission to 補足不足，適度錦上添花. Broad discovery, selective adoption, not source quantity or acceptance rate as KPI. Different publishers may syndicate same wire copy. Background cannot replace present event evidence. Main research follows provisional selection; broad pre-selection research deferred. Python discovers/extracts/filters, hybrid AI judges difficult relevance, gaps, background, and quality. V2 reliable foundation; V3 deeper cumulative understanding and dossiers.

## Implementation history
| Version | Work |
|---|---|
| V56.1 | internal discovery in collected pool |
| V56.2/.2.1 | external discovery and direct publisher locator |
| V56.3/.3.1 | hybrid Source Researcher and refinement |
| V56.4/.4.1–.4.3 | Evidence Selection → sufficiency, adaptive and targeted recovery |
| V56.5 | integrate pipeline and checkpoint |
| V56.5.1 | improve recovery allocation and headline fidelity |
| V56.5.2 | event identity integrity and regression |
| V56.5.3 | allow valid updated details without identity drift |
| V56.6 | controlled paired quality evaluation |

## Experiments, findings and decisions
- V56.5: 50 articles, 72→78% body; only 3/14 insufficient recovered, 36 calls/9m33s, 109 pairings adopted four, four targeted searches; 36 already sufficient events no enhancement. Low adoption is not inherently failure but low-value candidates consumed resources. YouTube AI music and Lagarde candidates did not receive targeted search.
- V56.5.1: 47 articles; 4/16 recovery, 63 pairs, 22 targeted searches, seven new sources and three sufficient events enhanced, body 66→74.5%; orangutan example added details. Different snapshot, not controlled comparison.
- V56.5.2: wrong tempeh/Papua and AI crypto/AI governance matches blocked; same city different activity/history also inappropriate. Ferry service date update wrongly blocked (6/7 selection, 6/6 fidelity, 8 calls). Event identity not identical detail values. V56.5.3 10/10 selection and review, 11 calls, zero validation errors; four reconstructed, six synthetic, only five writer runs. Not real news accuracy rate.
- V56.6 sample fixed in advance: 10 Essentials, 5 limited, 5 full text from 51 selected (fill shortages by original rank). Same writer/reviewer and frozen materials. 20/20 pairs, 9 changed packages, 11 reused identical articles. Body 13→19 (65→95%); full articles 10→17, Essential full 6→8, 6/7 insufficient recovered; source budget 36/36 calls, 11m17s, total 92. OECD example improved contextual detail; sports controversy article included irrelevant statement, indicating writer relevance issue. 85.7% recovery not directly comparable with full-edition 25%, due to budget density. Raw text/quotes absent in report, so not independent factual validation.

## Final decisions
Retain enrichment for reading value, not fixed source quotas; independent evidence, event/background/analysis classification, source anchors, scoped research for understanding. Preserve valid updates/corrections and route truly separate events to future editorial feedback loop. V56 stage accepted as foundation, not finished production system. Owner requested later full architecture/handbook review at V2 launch.

## Deferred / unresolved
Source validity, allocation, feedback loop, background and deeper writer/fidelity work. Chief Editor selection next (V57), not further micro-optimizing extraction on one sample. Formal production-level quality and multi-day tests still needed.

## References
F:13991–20498 (15000–15223, 18714–18795, 19122–19215, 19588–19645, 19846–19920, 20179–20350), F:20501–20537. [Source & evidence](../SOURCE_AND_EVIDENCE.md), [roadmap](../ROADMAP.md), [test registry](../TEST_REGISTRY.md).
