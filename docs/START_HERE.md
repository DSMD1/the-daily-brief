# The Daily Brief — START HERE
Documentation V1.6 — V57.8 lightweight passive tracking checkpoint (owner review via PR #4)

## Recovery protocol
Read [CURRENT_STATE](CURRENT_STATE.md), [PROJECT_CONSTITUTION](PROJECT_CONSTITUTION.md) and [COLLABORATION_PROTOCOL](COLLABORATION_PROTOCOL.md) before changing code. Then consult the domain documents below, the relevant ADR and actual repository revision / test artifact. Do not assume a proposal has been implemented. Do not silently reverse accepted decisions. If source code or evidence is missing, state the gap.

Product: a Traditional Chinese personal daily news magazine, designed to catch up efficiently and understand the world. HK$0 operating target. Live product V1; V2 under development; engineering checkpoint V57.8 scoped passive tracking research concluded; V58 writing next, partial source validity/recovery and full V2 integration pending. Documentation version is independent of these.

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

## Latest recovery — V57.7 (supersedes older status above)
Read CURRENT_STATE, [J012](journal/J012-source-integration.md), [ADR-014](decisions/ADR-014.md), PR #3 and actual artifacts. Latest tested code 8be22aaffc726bdda82eeba1b85a325a3b7962a2; current documentation-only revision not a new test. Original plan unchanged, shadow not adopted. Next discuss passive storyline tracking. Check main and open PR state before coding. Local private evidence bundle prepared; remote archive upload pending.

## Latest recovery — V57.8 (supersedes older status above)
Read CURRENT_STATE, [J013](journal/J013-passive-tracking.md), [ADR-015](decisions/ADR-015.md), [PR #4](https://github.com/DSMD1/the-daily-brief/pull/4) and TEST_REGISTRY. Latest tested code 611988d640aeb8e197a6c5bdce88e5e61c792594. Main remains canonical for merged work; this docs checkpoint is not a new test. Next discuss V58 Writer design. V57.7 archive status amendment (Dec 15 SGT): PR #3 merged to main d5673f5bf36146e718eacfc9dd6f28525ce03d1a after owner upload; private repository listing rechecked, the-daily-brief-v57.7-evidence-private.zip, 5,497,314 bytes, Git blob bdeea4f5deacad67426204bfae5794ab8703d9e2. Supersedes older pending-upload statements; encrypted contents not independently decrypted.
