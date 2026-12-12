# J003 — Early fidelity, Evidence Gate and direct source discovery

Status: Historical experiments V44–V49; later V56 and V59 build on these lessons.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
More detailed AI articles can make unsupported claims more persuasive. Earlier verification became over-conservative, replacing specific stories with generic language or discarding meaningful details. Need source-grounded safety without suppressing important news.

## Discussion and exploration
- An independent fact-checking editor was initially proposed to verify names, dates, numbers, consistency and attribution. Testing showed a reviewer can introduce an error using its own stale knowledge. In the historical Wadephul case the original source described the German foreign minister, but the reviewer changed the role without adequate evidence. Conversation records a government-source check supporting the original title. No new factual verification is asserted here.
- Separate fidelity (article reflects evidence) from source validity (claim itself is credible). Require evidence for corrections; pass unchanged valid text; local repair rather than automatic rewrite. Avoid generic notes cluttering the reader experience.
- Lack of full text is not lack of newsworthiness. Keep selected event with appropriate limited content or hold unsupported claims, seek better evidence. Gate should prevent fictional detail without deleting the event automatically.
- Extraction diagnostics indicated Google News redirects rather than body-parser failure dominated failed links. Prefer direct publisher RSS/locator, keep aggregation for discovery breadth, no access bypass.

## Implementation and experiments
| Version | Historical outcome | Learning |
|---|---|---|
| V44 fidelity | 59 stories; median 177→283 chars; 21 corrections; 23 full/19 RSS/17 headline; 41 review notes | neither notes nor corrections prove accuracy |
| V46 extraction | body 22/58→35/58 (37.9→60.3%); Essential 10/10; 53/64 failed URLs Google News | fix source access, denominators differ |
| V47 evidence gate | 58/58 retained; no headline-only full articles; alternative sources 0 | safer output, no access improvement |
| V48 direct discovery | 17/25 direct vs 0/20 Google News; 5/7 feeds; 45s, no AI | publisher RSS promising |
| V49 test A | 21/25 direct, VnExpress 0/5→5/5; Google News 0/20; 40s | retain failed-feed exclusion and small-sample caveat |

## Decisions and lessons
Evidence levels: full article, RSS summary, headline only. Ground all statements in actual available evidence; preserve attribution and uncertainty. Use targeted retrieval, not universal regeneration or unsupported confidence. V49 gave a starting direct-source collection layer, not a guarantee of access. Evidence sufficiency, source validity and fidelity must remain distinct responsibilities.

## Deferred / unresolved
Broader source extraction, alternative discovery, enrichment and controlled content-quality comparison became V56; formal writer/reviewer improvements remain V58/V59. Do not infer actual correction quality from counts. Historical quality targets include body coverage 75%+, Essentials near 100%, headline-only below 10%, retention 100%; not hard gates or achieved SLA.

## References
F:06443–09765, especially 07164–07249, 07970–08034, 08540–08572, 08878–08915, 09146–09190. [Source & evidence](../SOURCE_AND_EVIDENCE.md), [ADR-003](../decisions/ADR-003.md), [test registry](../TEST_REGISTRY.md).
