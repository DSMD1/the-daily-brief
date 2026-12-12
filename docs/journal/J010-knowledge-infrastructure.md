# J010 — Knowledge infrastructure and continuity

Status: OPEN / interim; V1.2 journal adopted; independent documentation recovery acceptance still pending.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Original development conversation reached its length limit. Owner wanted to avoid losing accumulated ideas, reasons, experiments and decisions before continuing V57. Original complete and overlapping V57 DOCX histories were supplied. Preserve actual knowledge, not just the latest status or a summary of successful features.

## Discussion and exploration (2026-12-12 conversation)
- Initial split public vs private repositories: owner wanted most technical knowledge public in existing repository. Separate private repository optional; secure local original archive acceptable. No keys, raw publisher text, decrypted logs, confidential conversations in public docs. GitHub docs canonical; later public About via footer, Editorial Handbook for general readers and Under the Hood for IT audience; generate from reviewed allowlisted content at V2 integration, not parallel manual copies.
- V1.0: 26 Markdown files (14 root + 11 ADR + index). Owner screenshot confirmed root and decisions paths, commit ef10310/130 commits, not every file body. V1.1 expanded 26 files to 75,106 uncompressed bytes vs about 39KB and private searchable text/index; source anchors preserve retrieval. This is qualitative curation, not exhaustive semantic extraction. Owner asked whether important content complete and preferred updating at meaningful checkpoint, not every bug fix. Both accepted.
- Recovery Test #01: fresh conversation could access stale-looking repository listing with 129 commits, some Python, not docs. It identified missing knowledge and refused invented policy; scenarios A/C aligned, B/E largely aligned, D exact policy unavailable, F reasonable proposal. Access failure means documentation completeness not tested. Commit-count difference suggests older view but cause unknown. Preserve uploaded answer privately (`Pasted text(1).txt`), no need to republish full text.
- Recovery Test #02: direct ZIP in Temporary Chat, generation stalled/analysis UI changed, after reload temporary conversation lost. No final assessment available. Proposed split into four rounds in a new persistent conversation, docs-only and explicit access manifest; not yet confirmed completed. Avoid conflating UI failure with document deficiencies. Portable ZIP is a versioned copy of canonical docs, not separate editable truth; use exact revision if available.
- Owner then raised whether each checkpoint should record what was done, tested, discussed and decided. Existing history/registry/ADRs captured conclusions more than thought process. Proposed Development Journal and retrospective entries; owner approved. Preserve disagreements and rejected approaches, test results and limitations, unresolved ideas, not verbatim raw conversation. No extra GitHub update for every test.

## Implementation / validation
PKCI V1.2 adds journal index, reusable template and ten retrospective/interim journals covering foundation through current audit and knowledge recovery. Existing 26 files retained, workflow/reading map/status/ADR policy updated; original archive remains private. Actual historical artifacts not all available; do not label historical reports independently verified. Recovery result still incomplete; no code or production updates authorized by docs work. Package delivery includes local ZIP and relative-link validation; user upload is a separate step.

## Decisions
Living knowledge base describes accepted current policy; journal records chronological evolution; ADR records formal decisions/supersession; registry indexes experiments; raw archive is private source of last resort. At checkpoint consolidate related updates in one commit. Before context loss, export interim journal, even if checkpoint unfinished. Significant decision must be saved early if at risk. In-chat working notes alone are not durable; keep a local interim snapshot at handoff if needed. Never claim automatic background saving.

## Unresolved / next action
V1.1 remote upload not independently confirmed; V1.2 upload pending. Independent docs-only test should be shorter, separate verified access from content assessment, report unresolved ambiguities, and evaluate application scenarios. Review in stages, avoid endless docs polishing. Then safely resume V57.5.2, checking actual repo/inputs/checkpoint. No new functional features adopted by PKCI.

## References
Current conversation: owner screenshots, Recovery Test #01 uploaded assessment, V1.1 public and private archive ZIPs, owner checkpoint and journal approvals. [Documentation workflow](../DOCUMENTATION_WORKFLOW.md), [ADR-011](../decisions/ADR-011.md), [ADR-012](../decisions/ADR-012.md), [current state](../CURRENT_STATE.md).
