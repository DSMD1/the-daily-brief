# System Architecture
## Boundaries
Live V1: GitHub Actions + Python collector/editor + JSON + static HTML/CSS/JS on GitHub Pages. V2 is a separately tested evolution; never assume the target flow is deployed. Historical repo: `DSMD1/the-daily-brief`, branch main, website https://dsmd1.github.io/the-daily-brief/. Current branch/commit/workflow configuration must be verified from actual repo before edits.

## V2 target flow
```mermaid
flowchart TD
 C[Collection: publisher RSS / discovery] --> S[Section Scouts / local priority]
 S --> I[Mixed proposal and event identity]
 I --> N[Newsworthiness / storyline awareness]
 N --> V[Information and article value]
 V --> A[Audit / edition composition / complementarity / orphan review]
 A --> P[Global placement and provisional editorial plan]
 P --> E[Source validity / research / evidence package]
 E --> W[Article writing]
 W --> F[Fidelity review and safe output]
 F --> D[Edition JSON / website]
 E -. planned feedback .-> I
 E -. planned feedback .-> V
```
This is a logical model, not a mandatory one-request-per-box architecture. V57.5 tested through provisional plan only; V56 source system tested separately; downstream feedback and full V2 integration remain pending.

## Responsibilities and contracts
| Stage | Expected contract |
|---|---|
| Collection | original ID, publisher, title, URL, published time, available summary; preserve snapshot |
| Identity | source ownership, stable event identity, mixed proposals and relationship decisions |
| Editorial | independent value decisions, composition, placement, full ledger, review reasons |
| Handoff | `editorial-plan.json` marked provisional_editorial_plan; primary and supplements, source refs |
| Evidence | provenance, evidence level, source validity and missing information requirements |
| Writer/review | evidence-grounded content with identities protected and local repair where possible |
| Publication | validated edition and safe status; no raw full publisher text or secrets |

Cross-cutting: Gemini preferred, adaptive batch splitting, validator, request budgets, encrypted checkpoint, atomic save, recovery, diagnostics. Python validates schema, exact IDs and ownership; AI handles semantics. A validator passing is not fact-checking. See reliability and evidence documents.

## Implementation contracts and failure boundaries
1. Collection snapshot must retain immutable original identifiers, timestamps, publisher/title and provenance; identical SHA is needed for frozen comparisons. Multi-tag pools may overlap, e.g. V57.5 839 assignments but 805 unique source items.
2. Candidate nomination may span multiple sections. Preserve Recommended/Reserve and all original proposal IDs. Mixed proposal review can split one proposal; source ownership is auditable. A complete-link merge may be blocked by unknown pair; review that missing relationship, never assume equivalence from transitivity.
3. Event catalog is stable across value review. Storyline is additive metadata; no silent rewriting of event IDs or article blueprints. A later evidence challenge must explicitly reopen the relevant decision rather than overwrite records.
4. Independent value and standalone decisions may be produced together in one request only if separately reasoned and validated; joint assessment is pending experiment. Global ranking need not output every event's exact position; sparse homepage selection and category priority preserve the complete publication ledger.
5. Provisional plan contains primary/supplement ownership and held dispositions; cannot be deployed as verified articles. Source department judges actual evidence; reader-facing content generation and accuracy remain separate stages.
6. Validator checks allowed enum, exact identifiers, no duplicate/unknown rows, evidence source ownership; does not establish semantic correctness or fact truth. Batch errors can be isolated where safe; resume only on compatible cache/input/schema.
7. V57.5.1 audit is separate read-only diagnostic; no plan mutation. A→B match supports same_event, partial_coverage, related_only, no_match, uncertain; evidence requires A and B owned source IDs for matching statuses; no_match must have no matches. Scout nominations optional, no forced missed events. Joint assessment requires exact per-unit decisions; targeted/validity require exact scoped keys/source anchors. Actual test script uses 48-request ceiling; matching batch12, scout80, joint12, targeted/validity16 in V57.5.1, all test parameters not production rules. V57.5.2 unresolved batch6 proposal has not been tested. Source: V57.5.1 script as reviewed in current conversation; F:31804–32021.

## V57.6.4 opt-in integration
event_relationship.py adds a three-axis validator and conservative adapter to existing consolidation. test_editorial_integration.py Pilot(relationship_mode=True) uses the existing identity stage, projects independent information_review_required and identity_review_required, passes relationship metadata to composition and retains raw reviews for handoff; legacy default unchanged, checkpoints cannot cross modes. The shadow experiment uses 9 cross-unit pairs, not reconstructed original clean-proposal inputs, and does not generate a new plan. Exact old plan replay plus deterministic fixture tests prove scoped compatibility only. No real production request comparison or full live end-to-end quality verification. Do not enable automatically or treat tentative merges as facts. See J011.
