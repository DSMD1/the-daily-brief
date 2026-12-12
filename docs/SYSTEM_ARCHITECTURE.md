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
