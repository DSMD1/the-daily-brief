# J002 — Magazine, article depth and images

Status: Historical accepted preview baseline; V2 website integration and image compliance pending.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Build an attractive magazine that supports a fast morning scan and a detailed article-reading experience. Early iterations had too many sections on home, inconsistent card proportions and articles that felt like short summaries even after clicking.

## Discussion and exploration
- The owner wanted thumbnails on each story, Essentials 10 as the first-screen carousel, then Recommended Reading and Worth Knowing. The broader category navigation is for exploration, not another huge homepage list. Preserve chronological browsing and return position; mobile and desktop both matter.
- Preview 06 was an intermediate milestone. Preview 10 plus Image Integration V5 became the historical approved design baseline. Further UI perfection before real daily usage has diminishing returns; do not restart a settled design from scratch.
- Article structure: quick Summary, In a Nutshell, Full Story, Why It Matters and optional What to Watch. A reader who already clicks wants detail. The owner accepted completeness over brevity: neither fixed word targets nor padding. Earlier ranges (200–400 characters for simple events to 800–1,500 for major international events) were suggestions, not hard limits.
- Images: candidate publisher URL does not prove reuse rights. Explore licensed photos / Wikimedia, reference images, useful charts, then placeholders; later original article image strategy and visual fallback were tested. No invented news-scene photos. Label reference vs event imagery and check rights. Preserve actual preview before modifying.

## Implementation and tests
- Early article depth: 20 stories, Full Story median 254 characters, max 445, only 8/20 full-text sources. Existing restrictions included one successful full text per event, 5,000 chars per source, and a summary-oriented prompt. These explained thin content, not a desired writing rule.
- Editorial depth iteration: longer naturally organized multi-source story approved; 35/47 stories had candidate images (74.5%). Candidate availability was not publication eligibility.
- Preview 10 historical image spec: Essentials 3:2; Recommended lead 16:9, desktop max 270px, secondary 3:2/144px; Worth Knowing/Keep Exploring 3:2/144px; article image original aspect, max 340px; responsive mobile variations. These are preview parameters, not immutable product principles.

## Findings and final decisions
Optimize reading cost, not deletion of useful information. Depth must be grounded, not generated to hit length. User was satisfied with the design direction and preferred to move to accuracy rather than endlessly polish previews. Images support comprehension, not proof of event. Preserve front-end baseline for final integration.

## Deferred / unresolved
Actual preview files and screenshot sequence should be referenced when integrating; exact image-license policy and selection need verification. Historical final design is not yet proof of current V2 production. Full writer contract to be developed in V58; accuracy in V59; catch-up and transparency pages still pending.

## References
F:03578–06442, especially 05090–05230, 05445–05480, 06301–06362. [Product design](../PRODUCT_DESIGN.md), [public transparency](../PUBLIC_TRANSPARENCY.md), [test registry](../TEST_REGISTRY.md).
