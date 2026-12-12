# J007 — Newsworthiness, composition and storyline

Status: V57.4.1–V57.4.2.2 component development; cross-day tracking deferred.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Once distinct events are identified, determine why each merits attention, whether it should be standalone or supplementary, and how events relate without mixing facts. Article Blueprint is an editorial handoff, not an article.

## Discussion and exploration
- Owner explicitly said importance should not depend on category, even if all ten important events are one category (F:23849). Category Diversity ≠ Category Bias. Seven dimensions (impact, significance, relevance, novelty, knowledge, public interest, practical) are lenses, no fixed weights or mandatory combination. Five qualitative levels; confidence and uncertainty not calibrated probabilities. Independently assess event before competition for placement. Newsworthiness ≠ Importance ≠ standalone value.
- Composition is about reader understanding, not fewest articles. Separate identity, event relations, standalone value, and headline focus. Same-event evidence differs from independent supplementary event and historical background. A distinct supplement retains sources, ID, time, facts; may be a primary later. Never infer causality from shared topic.
- Semantic Discovery can find candidate relations beyond Python similarity; group-level review is necessary for unclear ownership and over-merging. Basic storyline is additive relation layer; V2 passive tracking through normal collection, V3 richer active monitoring. Do not overwrite identity layer.

## Implementation and experiments
| Version | Historical result | Learning |
|---|---|---|
| V57.4.1 | 164/164, 37/50 calls, 7/51/71/28/7 levels | model confidence and cross-batch consistency need work; ratings not automatic exclusions |
| V57.4.2 | 164 units→153 groups→150 blueprints, 114 relations, 27 calls | 11 same-event merges and 3 multi-event compositions must not be conflated |
| V57.4.2.1 | 9/9 groups, 18/24 cumulative calls, 150→153 blueprints; G001/2 reused; G004 ownership/G007 supplementary validation repaired | Huang/ICC groups risk over-splitting; Route 6 relation still needs verification |
| V57.4.2.2 first | 3/5 batches, 84/164 focus, 4 storylines, 14/24 calls, 1 timeout, 9 validation rejections | catalog can surface non-focus but legitimate relations; isolate invalid items instead of discarding good work |
| later storyline state | 7 storylines, 156 event groups, 153 refined blueprints and 164 units carried into Chief test | identity base retained; not proof of cross-day tracking |

## Decisions and examples
Papua crisis and local leadership dialogue may complement; artist comeback and charity activity require actual story-specific link. ICC historical investigation was considered context then revisited; no automatic rule. Separate two Duterte storylines; overlapping transport infrastructure storylines can be resolved at relationship layer, not by combining unrelated facts. Validate source ownership and quoted evidence. Primary headline and removal tests were clarified in later J008. Blueprint must state primary, supplementary identities, source IDs, why composition improves understanding, and attribution boundaries.

## Deferred / unresolved
Review uncertain relationships when body evidence appears; implement editorial feedback and cross-day tracking later. Full catalog beyond focus is useful but output validity must not be sacrificed. No exact model confidence calibration or independent facts established. Chief selection and homepage hierarchy next.

## References
F:23227–26545 (23464–23515, 23800–23875, 24224–24325, 24831–24945, 25928–26025). [Editorial Handbook](../EDITORIAL_HANDBOOK.md), [ADR-002](../decisions/ADR-002.md), [ADR-005](../decisions/ADR-005.md), [ADR-007](../decisions/ADR-007.md), [ADR-008](../decisions/ADR-008.md).
