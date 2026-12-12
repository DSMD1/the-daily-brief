# Public Transparency — approved product requirement
Status: accepted direction in current conversation, implementation deferred to V2 frontend integration.

Footer: unobtrusive About The Daily Brief link, not primary navigation. Two audience paths:
1. Editorial Handbook: purpose, simple discover → understand → evaluate → compose → verify → publish flow, homepage/category logic, sources, limitations and feedback. Reader-friendly explanation, no claim that AI guarantees accuracy.
2. Under the Hood: architecture diagram, technical responsibilities, 2-strike/fallback, recovery, evidence pipeline, resource policies, test methodology/results, version history, GitHub link. Distinguish proposed settings from actual deployed configuration. IT friends can review and suggest changes.

Docs-as-code: public Markdown is canonical; build static about/index.html, editorial.html, engineering.html from allowlisted reviewed sections later. Avoid separately maintained factual copies. Version metadata can be generated from structured state when designed; no new runtime/API dependency needed. Display live product version, target product version, internal development build and docs version separately. Historical test numbers labelled with scope; do not display unverified headlines as facts.

Public docs: philosophy, design, architecture, ADR, sanitized tests, state, roadmap, collaboration protocol. Private repository: original conversation, private feedback, private handover, sensitive diagnostics. Credentials only in Secrets, never docs or archive. Explicit allowlist for website build; no private repo contents bundled. Review potential personal data, licensed text and security details before public commit. No frontend files created in this documentation release.

## Presentation boundaries
Public site is for readers and friends providing feedback; keep About entrance low-profile, not a primary daily-reading control. Editorial Handbook reader page explains why and how in accessible language; Under the Hood technical page describes policies (including 2-strike), pipeline, testing and version status. GitHub public repo is canonical for the majority of reviewed docs, private material may stay local; no requirement for a second repo. Show current deployed behavior separately from V2 target, historical results and proposals. Do not expose the raw historical transcript or security-sensitive payloads via docs builder. Implementation deferred.
