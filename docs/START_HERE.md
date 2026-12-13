# The Daily Brief — START HERE
Documentation V1.4 — V57.6 research checkpoint and dual-repository handover (owner review via stacked PR #2)

## Recovery protocol
Read [CURRENT_STATE](CURRENT_STATE.md), [PROJECT_CONSTITUTION](PROJECT_CONSTITUTION.md) and [COLLABORATION_PROTOCOL](COLLABORATION_PROTOCOL.md) before changing code. Then consult the domain documents below, the relevant ADR and actual repository revision / test artifact. Do not assume a proposal has been implemented. Do not silently reverse accepted decisions. If source code or evidence is missing, state the gap.

Product: a Traditional Chinese personal daily news magazine, designed to catch up efficiently and understand the world. HK$0 operating target. Live product V1; V2 under development; engineering checkpoint V57.6.4 scoped integration verification complete; opt-in candidate, residual editorial issues and full V2 integration pending. Documentation version is independent of these.

## Reading map
| Topic | Document |
|---|---|
| Product and frontend | [PRODUCT_DESIGN](PRODUCT_DESIGN.md) |
| Editorial | [EDITORIAL_HANDBOOK](EDITORIAL_HANDBOOK.md) |
| Architecture | [SYSTEM_ARCHITECTURE](SYSTEM_ARCHITECTURE.md) |
| Source research | [SOURCE_AND_EVIDENCE](SOURCE_AND_EVIDENCE.md) |
| Reliability | [RELIABILITY_AND_RECOVERY](RELIABILITY_AND_RECOVERY.md) |
| Future | [ROADMAP](ROADMAP.md) |
| Decisions | [ADR index](decisions/INDEX.md) |
| History | [VERSION_HISTORY](VERSION_HISTORY.md), [TEST_REGISTRY](TEST_REGISTRY.md), [Development Journal](journal/INDEX.md) |
| Public presentation | [PUBLIC_TRANSPARENCY](PUBLIC_TRANSPARENCY.md) |
| Documentation operations | [DOCUMENTATION_WORKFLOW](DOCUMENTATION_WORKFLOW.md) |

Status vocabulary: Accepted = design agreement; tested = evidence exists within stated scope; planned = not implemented/confirmed; superseded = not current. Historical test summaries are conversation-derived unless explicitly marked artifact-verified. This draft is not a full code audit. Public documents must pass owner review before upload. Private local archive (or optional private repository) contains searchable original discussion text and source traceability. See VERSION_HISTORY and TEST_REGISTRY for historical anchors. The current public docs are curated, not an exhaustive transcript; practical recovery accepted after later docs-only assessment and live GitHub connector verification; two earlier access/output attempts were incomplete. See [J010](journal/J010-knowledge-infrastructure.md).

For continuity, consult the current open journal alongside CURRENT_STATE. The journal preserves discussion, attempts and outcomes, not authoritative replacement policy. If GitHub access fails, use the latest reviewed full docs ZIP. Check the manifest and read in manageable rounds before assessing content completeness.

At the Dec 13 checkpoint, read J009's dated continuation and CURRENT_STATE before further work. Do not confuse a completed diagnostic with an accepted production change. Verify PR/commit state and available artifacts.

## Current development recovery (Dec 14)
Main remains canonical for reviewed/merged work. Latest unmerged development is in [PR #1](https://github.com/DSMD1/the-daily-brief/pull/1) (dev/v57.5.2-editorial-audit) and stacked [PR #2](https://github.com/DSMD1/the-daily-brief/pull/2) (dev/v57.6-editorial-gap). Check both PR heads/status before concluding main is the latest development checkpoint. The latter holds V57.6.4 plus this documentation draft. Read [J011](journal/J011-editorial-gap-and-relationship.md) and [ADR-013](decisions/ADR-013.md). Private evidence repository: https://github.com/DSMD1/the-daily-brief-archive (owner-authorized access; verify in each recovery). [HANDOVER_PROTOCOL](HANDOVER_PROTOCOL.md) explains how to use both. Do not infer access or unpacking from a file listing.
