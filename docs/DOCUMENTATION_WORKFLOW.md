# Documentation Workflow
## Storage
Canonical public knowledge in existing `the-daily-brief/docs/`. Private archive in separate private repo or secure local backup; original DOCX files and sensitive artifacts must not be copied to public repo. ChatGPT Project holds latest accessible reviewed docs; remove/replace stale copies or label version. GitHub commit is canonical, not chat memory.

## Updates
| Trigger | Update |
|---|---|
| Completed meaningful checkpoint | Development Journal, CURRENT_STATE, TEST_REGISTRY; consolidate interim results and unresolved items |
| Accepted design change | record in working context; new ADR + affected domain docs at checkpoint, earlier only when major decision/handoff risks loss |
| Milestone | VERSION_HISTORY, ROADMAP, architecture if changed |
| Constitution change | explicit owner agreement and ADR |
| New conversation | checkpoint first, read START_HERE and CURRENT_STATE, then relevant files |

ADR fields: context, decision, rationale, alternative, consequences, status, source anchor. Supersede rather than delete. Never let discussion-only ideas overwrite accepted policy. Test registry records input/run/commit when available, mode, scope, output, failures and limitations.

## Recovery acceptance test
Open a new conversation with public docs (and current source/artifact only when needed). Ask it to explain: no category quota; edition-first; event vs article vs storyline; evidence sufficiency vs validity vs fidelity; two-strike policy; passive tracking; 57.5.1 failure and five audits; exact next step and unknown run ID; live vs target version; public vs private boundary. It must not infer deployment or claim verified facts from headline tests. Any incorrect/missing answer → update docs and repeat before resuming development. Two attempts did not complete content assessment: GitHub docs inaccessible, then direct ZIP generation interrupted. See J010.

## Checkpoint-based maintenance — owner-approved 2026-12-12
Supersedes the earlier every-test/bug-fix update expectation. Do not require GitHub docs upload for each small step. During a development series retain meaningful outcomes, failed attempts, rationale, proposed/accepted distinction and deferred ideas in working notes; consolidate into the relevant files at completion of a meaningful checkpoint (e.g. Editorial Quality & Efficiency Audit, not each V57.5.x attempt). If a conversation may end or a major decision risks loss, produce an interim handoff. Never wait for a fixed token threshold or assume memory is complete. Owner controls acceptance/merge; assistant prepares changes and, when authorized, stages them in an isolated branch/PR. No automatic background maintenance assumed.

Canonical public docs on GitHub. Private repo optional, secure local archive adequate. Do not upload raw conversation, unreviewed artifacts, credentials or private material to public. Original DOCX retained unchanged; private searchable transcript/index is aid, not public publication or replacement of attachments. At checkpoint append meaningful findings rather than overwrite history. Keep concise bootstrap, detailed domain docs and independently traceable historical record. Public site rendering remains allowlisted, not all docs blindly exposed.

V1.1 completeness review expanded substantive sections and retained original historical text locally; independent recovery acceptance remains pending. A human or fresh AI should test representative cases, rationale and operational constraints using docs without archive, then locate supporting original anchors if uncertain. No claim of exhaustive semantic extraction.

## Development Journal (V1.2, accepted)
See [journal index](journal/INDEX.md), [template](journal/TEMPLATE.md) and [ADR-012](decisions/ADR-012.md). One journal per meaningful checkpoint; record chronology including discussion, competing approaches, rationale, attempts, test methods/metrics/failures, accepted/rejected decisions, open questions, deferred ideas and source references. Update in-chat working notes as work occurs; export interim journal before risky handoff or when important knowledge may be lost. Do not assume durable memory or automatic file updates. At checkpoint consolidate journal and affected living docs/ADR/registry/status into one delivery and user commit. Historical corrections are dated amendments, not silent erasure; current accepted domain docs/ADRs govern policy. Keep originals and sensitive artifacts private.

## Portable recovery
GitHub is canonical; reviewed ZIP is a portable snapshot, not a second knowledge base. Check revision and file access separately from comprehension. Use staged docs-only recovery (product/editorial; evidence/reliability/history; frontend/roadmap/continuity; application scenarios and gaps). Ask for completed output each round; preserve responses before changing chats. Avoid interpreting inaccessible files or interrupted generation as content failure. If a gap is substantive, fix relevant docs and retest; do not endlessly polish wording.

## 2026-12-13 acceptance and operating amendment
The earlier incomplete recovery tests above remain historical. Owner accepted practical recovery after the V1.2 docs-only assessment and successful current GitHub reads (main b1e3ff0). No additional comprehensive exams are needed before ordinary development unless a substantive gap appears. At each checkpoint continue in the same chat where practical; documentation consolidation is separate from handover. GitHub connector can fetch actual runs/logs/artifacts and stage reviewed changes in PRs. Keep raw reports and encrypted checkpoints in a private evidence archive; publicly record results, IDs and hashes only. This does not establish exhaustive comprehension of original transcripts.

## V1.4 dual-repository checkpoint
Owner established and authorized private archive DSMD1/the-daily-brief-archive. Public docs remain authoritative for decisions, private originals and report archives are evidence and lookup aids. Verify both repositories where relevant, distinguish branch/PR status from main. Archive existence/listing and binary retrieval were verified for the two uploaded ZIPs; remote extraction and DOCX parsing not yet verified. Keep all private material private; checkpoint archives should include a manifest, checksums and retained encrypted checkpoints when available, no secrets. Follow updated HANDOVER_PROTOCOL. Uploads and merges are independent; confirm actual results. No new routine documentation burden per test.

## V1.7 candidate — research-state continuity (2026-12-15)
Owner requests comparable research understanding across chats without routine manual transcript export. See ADR-016/J015; independent acceptance pending. Refine checkpoint-based maintenance, not a return to per-fix paperwork.
- START_HERE/CURRENT_STATE remain compact current entry points; old snapshots explicitly historical. ACTIVE_RESEARCH is the living continuation map, not a policy authority. It records agreed roadmap and pending design alternatives, questions and rationale, owner priorities and concerns, exact current status/next action, recent evidence and dependencies, protected constraints, evaluation criteria and deferred ideas.
- Persist material decisions, major new questions/roadmap changes, stage transitions and unfinished design discussions as a small durable active record/interim journal BEFORE starting next substantial implementation or long test/analysis. Do not wait for completed department, context cutoff or owner's prompt. Small bug/test details may accumulate for checkpoint consolidation. No background updates; assistant performs writes during conversation via approved branch/PR, verifies readback and reports pending owner review. A chat-only summary is not durable.
- At meaningful checkpoint use expanded journal template: chronological reasoning and counterarguments, representative cases, why alternatives were rejected, boundary conditions, lessons and failures, owner concerns/response, unadopted ideas with revisit conditions, next-stage design and unresolved discussions. Maintain precise evidence/status links and distinguish observed vs inferred vs proposed. Update affected ADR/domain/registry/roadmap/index only where changed. No raw private transcripts or sensitive source material in public documents.
- Before closing checkpoint, run a continuity self-check: could an unfamiliar developer reconstruct both why and what next, name all active proposed phases, repeat no unnecessary completed work, avoid known pitfalls, and preserve owner preferences? Missing material -> fill before claiming handoff readiness. Verify actual branch/PR, commit/links and artifact expiry; keep full archive optional, verify original bytes/size/hash if archived. Owner approval required for merge, not for routine preparation of authorized draft documents.
- If context grows (many long analyses, large code/outputs, multiple test cycles, topic change or signs of truncation), issue proactive Handover Advisory and persist first. Cannot inspect exact remaining chat quota or guarantee advance warning. Prefer save at decision boundaries even if no apparent limit risk.
- Independent docs-only recovery acceptance: follow HANDOVER_PROTOCOL V1.7 and RECOVERY_ACCEPTANCE. Do not declare full semantic equivalence from keyword coverage, successful reads or one self-assessment. Keep repair scoped to material gaps; no routine owner copy/paste of transcript or recovery reports.

## Transferable judgment and source-map extension
Maintain RESEARCH_COMPASS as a compact cross-domain reasoning map only when a new durable lesson materially changes how the team evaluates alternatives. Do not duplicate the full domain docs or journal. For a material lesson preserve original question, owner concern, rejected alternative, reason/case evidence, accepted versus proposed status, boundary/revisit conditions, and link to canonical policy/journal. This is a semantic unit, not a per-message record. One-time both-conversation source map lives privately; routine handovers never require raw archives. Current independent acceptance tests application of original product/reliability/editorial/source thinking as well as active roadmap. Do not promise exact memory equivalence or declare no gaps without evidence.

## Knowledge Unit — collaboration-first refinement
Preserve the collaborative reasoning process, not merely outcomes. In ACTIVE_RESEARCH or the relevant open/interim journal, record:
1. Original question/problem and motivation.
2. Owner perspective, concern, requirement or exploratory question (not automatically approval).
3. Independent analysis, counterarguments and assumptions.
4. Alternatives considered.
5. Tradeoffs and why a direction is preferred/rejected.
6. Actual evidence, failures, uncertainty and limitations.
7. Decision/status/explicit approval (proposed, accepted, rejected, deferred, implemented, verified are distinct).
8. Reconsideration criteria or open questions.
9. Next action, dependencies and source/PR/commit/run/artifact references.
Use compact natural prose; mark pending/not applicable rather than inventing. No new file for every unit or per-bug paperwork. Record once, link from active pointer, consolidate at checkpoint. Save before substantial next work; verify exact written revision and content, otherwise disclose incomplete durability. Optional Save Research invokes the same rule. Private originals stay private. Independent evaluation includes applied collaboration method. See [COLLABORATION_PROTOCOL](COLLABORATION_PROTOCOL.md) and [HANDOVER_PROTOCOL](HANDOVER_PROTOCOL.md).
