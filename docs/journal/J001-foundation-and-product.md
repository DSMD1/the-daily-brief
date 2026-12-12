# J001 — Foundation, V1 and early V2 product design

Status: Historical milestone; V1 historically live, V2 design baseline accepted; integration pending.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective and initial state
2026-11-27: the owner rarely read news and wanted an easy daily view of important international and local developments. Five to ten minutes should be enough to catch up; optional deeper reading should not make the homepage overwhelming. Early ideas included a scheduled ChatGPT brief, RSS reader, independent dashboard and an eventual intelligence hub.

## Discussion and exploration
- Initial assistant suggestion: 10–15 stories, Top 3, fixed category ranges, Taiwan tab; these were exploratory rather than enduring policy. Later owner chose US and Southeast Asia coverage rather than a Taiwan-specific tab, Trending including sport/entertainment, and multiple tags per story. Category diversity must not become a quota. Homepage importance-first was established more explicitly in V57.
- Next.js/Supabase/Vercel and paid APIs were considered; the owner explicitly wanted a HK$0 personal project. RSS + Python + Gemini free tier + GitHub Actions/Pages and static JSON reduced complexity and cost. This is a target, not a guarantee of perpetual free quotas.
- Original V2 ideas included history/search, saved/read status, interest weighting and event tracking; V3 ideas included weekly/monthly trends and monitoring. Later the V2 foundation/V3 understanding boundary replaced that early feature allocation. Do not treat all early suggestions as commitments, particularly personal/category weighting for Essentials.
- A site rather than chat-only delivery gives control of layout, edition history and catch-up. The owner does not necessarily open the site every day. While You Were Away must help recover important missed developments, not merely show today's news.

## Implementation and experiments
| Stage | Work and reported outcome | Evidence |
|---|---|---|
| V1 collector | 266 sources, no failed feeds, 12 seconds | historical report, see TEST_REGISTRY |
| V1 daily workflow | 49 seconds total, generation 29s, deploy 11s | historical report, not uptime proof |
| V2.1 | broaden RSS coverage and source categories; initial collection tests | F:01763–02154 |
| V2.2 | extraction and thumbnails; initial test passed | F:02155–02319 |
| V2.3–2.3.2 | multi-editor design, global Chief Editor; category pools overlap intentionally | F:02320–03577 |
| V2.4–2.5 | website redesign, previews, real data integration and early reliability fixes | F:03578–05089 |

## Findings and decisions
V1 demonstrated basic viability; V2 must be a dependable complete system before expanding capabilities. Eight section categories are discovery routes, not editorial rank weights. Prefer simple operating infrastructure and freely available sources. Preserve original source links. Do not equate collector success or a green workflow with reliable journalism.

## Deferred / unresolved
Historical search, saved status, personalization, trends, market/weather widgets and richer tracking were discussed at different times; exact scope is governed by current ROADMAP, not this old list. Actual current live deployment and V1–V44 individual commits have not been audited. Later design iterations and article/image work continue in J002.

## References
F:00000–05089 (notably 00276–00325, 01290–01410, 01655–02319, 03336, 03578, 04182, 04459). [Product design](../PRODUCT_DESIGN.md), [constitution](../PROJECT_CONSTITUTION.md), [ADR-001](../decisions/ADR-001.md), [ADR-002](../decisions/ADR-002.md).
