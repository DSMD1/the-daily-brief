# J008 — Chief Editor, edition-first and supplement complementarity

Status: V57.4.3–V57.4.3.4 historical component tests; rules accepted, not production.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Chief Editor needs to produce a useful whole edition and a concise homepage from independently assessed events and blueprints. Earlier all-in-one request combined ranking, composition, selection, rejected-event rationale and exhaustive ID ledger; fragile even when editorial decisions might be reasonable.

## Implementation, failures and exploration
1. V57.4.3: 5/24 requests, four validator rejections (invalid covered_by, missing Event Key 2, invalid selected article), one timeout, no 503; no valid selection. Input preserved 164 units, 156 groups, 153 blueprints, 246 sources, seven storylines. Missing key concerned Billie Holiday candidate; unknown whether model intended selection. Python should handle deterministic ledger, AI semantic decisions; do not relax ownership or exhaustive accounting to obtain output.
2. V57.4.3.1 first: 6/6 HTTP503, three models twice; stopped despite unused budget. No model output therefore no evidence new format works. Second: 14/24 cumulative calls (13 503); selection valid, ledger saved, only 10 Essentials, Auditor unfinished, 144 held awaiting review. Demonstrates independent checkpoint value. Third: 24/24 calls, 128/144 held reviewed, 17 challenges and one identity issue; Auditor no changes, still ten articles. Even seven exceptional units covered does not prove whole edition. Candidate omissions included India rates, Singapore/Malaysia leaders, insider trading rules and SpaceX/Vietnam. Home-first anchoring caused structural omission, not just reviewer quality.
3. V57.4.3.2: owner agreed edition-first; establish complete publication plan then place. Second round 156 assessed→120 events/115 articles, 10 Essentials/40 Recommended/65 Worth Knowing, 21/32 cumulative calls (8 valid,8 format,5 HTTP503). Large ranking payload around117KB; Worth Knowing event-key order indicated mechanical ranking; all 115 on home violated reading-time objective.
4. V57.4.3.3: four distinct decisions Information Value, Standalone Article Value, Editorial Priority, Placement. Category Only available to reader rather than discarded. 156 candidates→128 events/114 articles, 10/7/5 home (22), 92 category-only; 12/40 calls (10 valid,2 503,0 validation failures); ranking 7→2 calls. Sparse output only meaningful ordering, not unnecessary all-event AI ranking. OECD moved Essential→Recommended, still covered. Owner explicitly agreed important stories on home, others by category.
5. V57.4.3.4: 14 supplement reviews, seven detached, seven retained; 114→121 articles, 128/128 events retained, 9/20 calls. MI6 primary had five loosely related AI/robotics/oncology/privacy/assessment events: detach, keep each as Category Only. Mobile JoyYou card and elderly card application, ICC and courtroom testimony retained; earlier UN investigation separated. No new combination search or global rerank in this test.

## Final decisions and rationale
Homepage saves time; whole website provides completeness. Select all worthwhile stories first, then Essentials importance-first without category quotas, Recommended merits extra reading, Worth Knowing adds useful/interesting knowledge, Category Only is publishable. No hard total article count; do not pad homepage. Use Python for deterministic ledger and ownership; separate logical decisions need not mean separate API calls. Removal Test (does removing supplement reduce understanding of primary?), Headline Test (does headline accurately describe combined article?), Source Anchor Validation; orphan/group review if standalone primary absent. Supplement must have genuine complementarity and retain own event identity. Review relationships without making unsupported causal claims. This solves observed problems, not every future editorial issue.

## Deferred / unresolved
Need fresh snapshot integration and meaningful event-based A/B evaluation; source validity, writer and feedback still pending. Sparse ranking/category priority can inform research, not bias global importance. Historical reports not verified against source bodies. V57.5 is next.

## References
F:26546–31125, especially 26816–26910, 28357–28435, 28505–28580, 28778–28875, 29728–29820, 30298–30440, 30848–30970. [Editorial Handbook](../EDITORIAL_HANDBOOK.md), [ADR-006](../decisions/ADR-006.md), [ADR-007](../decisions/ADR-007.md), [test registry](../TEST_REGISTRY.md).
