# J006 — Editorial discovery, Scout coverage and consolidation

Status: V57.1–V57.3.1 historical component tests complete; residual identity/coverage audit pending.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Move from better evidence to better editorial decisions: important news may never reach the Chief Editor. Historical architecture eight Section Editors → one Chief call handling global ranking, dedup, tags and selection; 10 Essentials and safety cap 60. Do not assume the cap is current editorial policy.

## Discussion and exploration
V57.1 audit before changing prompts. Different category input sizes are not equal quality; avoid enforcing equal selection ratios. Broad Section Scouts nominate rather than make final rejection; reserve is not a discard bin. Cross-category overlaps have value, while independent global decision protects against category bias. Consolidation should resolve identity, not maximize compression. Python candidate discovery narrows comparisons; AI handles semantic identity. Complete-link prevents transitive wrong merges; unknown pairs need targeted review rather than automatic pass or permanent conflict.

## Implementation and experiments
- V57.1: frozen 799-source pool, 8/8 editors, 56 proposals (109 sources), 49 final events (101 sources), 9 calls. Chief retained 101/109 source IDs (92.7%); 690 un-nominated sources not necessarily 690 missed events. Southeast Asia 263 candidates→5 proposals vs HK 50→11; 835 category-source associations, 29 sources seen across sections. Missing candidate examples included HK accounting-body data breach and Philippine vice-president impeachment distinct from former president ICC case.
- V57.2 same input: 14/14 batches, 172 recommended +25 reserve=197 proposals, 246 distinct sources vs109. All five known flagged cases recovered (accounting breach and orangutan conservation reserve; impeachment, Instarem pause, StarHub/M1 promises recommended). 5/5 flagged cases not whole-pool recall. No compulsory quota; reserve still subject to global assessment.
- V57.3: 197 proposals→158, 105 relationship judgments (51 same,20 update,22 related,11 different,1 different angle), nine calls; all 197 proposals and 246 source IDs traceable; 19 blocked pairs. Examples: Huang hearing, Route 6, sports governance and OECD potential same-event groups; two Duterte legal/political events distinct.
- V57.3.1: reuse all 105 judgments; 48 mixed reviews, six mixed proposals, 11 additional calls. Three legitimate merges and three separations, still 158. Nonfarm payroll proposals with added gold/oil material demonstrate mixed-source groups; MI6 candidates needed extra unknown-relation review.

## Decisions and lessons
No reduction target for event count. A number unchanged can reflect real quality improvement. Preserve every source/proposal owner, distinguish same event/update/correction from related/different angle/uncertain. Do not assume same source proves identity. A source can cover multiple events without authorizing merge. Store relations and provenance so later review can correct them. Continue to independent newsworthiness and composition, not rank based on available evidence.

## Deferred / unresolved
Scout omitted-source audit on fresh edition and full-body identity feedback remain needed; these are title-level experiments, not measured factual accuracy or recall. Consider efficiency after evidence of contribution; no immediate replacement of review.

## References
F:20484–23226, especially 20538–20565, 20989–21080, 21437–21497, 22218–22290, 22611–22680. [Editorial Handbook](../EDITORIAL_HANDBOOK.md), [ADR-005](../decisions/ADR-005.md), [test registry](../TEST_REGISTRY.md).
