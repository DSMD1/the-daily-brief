# The Daily Brief — Conversation Handover Protocol

Status: operating guide for the PKCI framework. GitHub `main` is the canonical source for committed documentation and implementation; runtime evidence must be verified separately.

Repository: https://github.com/DSMD1/the-daily-brief

## Quick commands

### Handover Out — old conversation

> 請執行 The Daily Brief 的 Handover Out，按照 PKCI 整理本階段尚未保存的討論、開發、測試、結果、決策及未完成事項，準備需要更新的 Documentation 和 Development Journal，並提供新對話接續所需的資料、上傳路徑及 Commit Message。若 Checkpoint 尚未完成，請建立 Interim Journal，不要將未驗證的工作寫成已完成。

### Handover In — new conversation

> 我們繼續 The Daily Brief 的開發。請執行 Handover In，按照 PKCI 從 GitHub 讀取最新的 Documentation、Development Journal、相關程式及測試紀錄，確認目前 Checkpoint、未解決問題及下一步，先提供簡短 Recovery Report，再繼續開發。若資料無法取得，請明確指出，不要自行推測。

## When to hand over

- At a meaningful development checkpoint or department boundary (e.g. V57 to V58), consolidate documentation, but do not switch conversations merely because a checkpoint was reached. Hand over when the conversation becomes too long/unstable, context loss is a realistic risk, or the owner requests a new conversation. The assistant cannot see an exact remaining conversation quota.
- Do not switch chats or update all documentation for every small bug fix. Preserve working records during development; consolidate at the checkpoint. Export an interim record sooner if continuity is at risk.
- If the old chat is already unavailable, begin Handover In from the last saved checkpoint and reconcile later committed code and available test evidence. State what could not be recovered.

## Handover Out checklist

1. Establish the last verified checkpoint and separate accepted decisions, code written, code committed, tests actually run, results, pending validation and production state.
2. Summarize the chronological development record: objectives; discussions and differing views; alternatives and trade-offs; changes and reasons; experiments, data, failures and limitations; lessons; accepted/rejected/superseded/deferred decisions; unresolved questions and next steps.
3. Update the relevant living documents, ADRs, Test Registry, Version History, Roadmap and Current State only as warranted. Write or append the relevant Development Journal. Use an Interim Journal for unfinished checkpoints; preserve status as unfinished.
4. Record available exact identifiers: branch, commit SHA, source files, workflow path, input parameters, Actions run IDs, artifact names, snapshot/checkpoint compatibility, retention or expiry risks. Mark missing identifiers as unknown. Do not invent results or cite tests merely because test code exists.
5. Supply complete changed files, exact upload paths, commit message and any separate evidence required for handover. Do not assume upload or deployment succeeded. Keep secrets, raw private conversations and other sensitive or unsuitable materials out of the public repository. Keep necessary private artifacts securely; do not ask for API keys or decrypted checkpoints in chat.
6. The user uploads/commits the files, or explicitly authorizes an available GitHub action, and confirms the repository state. Keep the previous conversation as a historical reference.

## Handover In checklist

1. In the dedicated The Daily Brief ChatGPT Project, start a new conversation. Use the GitHub connector if available; otherwise try direct public GitHub access. Verify actual branch and accessible commit SHA (or report inability to verify freshness). Do not treat search snippets as full files.
2. Read `docs/START_HERE.md`, `docs/CURRENT_STATE.md`, `docs/COLLABORATION_PROTOCOL.md`, `docs/DOCUMENTATION_WORKFLOW.md`, and `docs/ROADMAP.md`; then read the relevant handbook/architecture documents, ADR index and relevant ADRs, journal index and relevant journal entries, `docs/TEST_REGISTRY.md` and `docs/VERSION_HISTORY.md`. Follow references as needed; do not reread every historical file for every ordinary task.
3. Inspect relevant committed code and workflows. Compare documented status against implementation and available run evidence. A current commit alone does not establish that a test passed or a feature was deployed.
4. Report the following concisely before modifying code:
   - Repository access, branch, commit SHA and freshness/coverage limitations.
   - Documentation version, current development checkpoint and last verified result.
   - Relevant decisions, open issues and agreed next action.
   - Missing dependencies, run IDs, artifacts or checkpoint recovery risks.
   - Whether ready for discussion/planning, implementation, or actual test execution.
5. Resolve material discrepancies before risky changes. Discuss significant design changes before implementation; protect V1 production and preserve valid completed work. No need for a new comprehensive recovery exam if ordinary recovery is sufficient.

## Fallback if GitHub access fails

- Try direct URLs for the actual files and verify the revision rather than relying on search indexing.
- If still incomplete, request only necessary files or the current repository ZIP: https://github.com/DSMD1/the-daily-brief → select `main` → Code → Download ZIP. A repo ZIP is a portable snapshot, not a second knowledge base. Record its revision if known.
- GitHub Actions logs, artifacts and encrypted checkpoints are not normally included in a source ZIP. Download required artifacts separately while available; check retention/expiry and resume compatibility. Never include secrets in public documents.
- If artifacts cannot be recovered, state the limitation and agree on a controlled alternative before restarting a test. Do not silently change a frozen input or claim continuity from an unavailable checkpoint.

## Where this guide lives

Recommended path: `docs/HANDOVER_PROTOCOL.md`. Bookmark its GitHub page: https://github.com/DSMD1/the-daily-brief/blob/main/docs/HANDOVER_PROTOCOL.md (available after upload). The existing The Daily Brief Project Instructions provide the standing instructions for AI behavior; this file is the human-facing operating guide and reusable prompts. GitHub remains canonical. A local Markdown copy is optional for offline access.

The two commands above are sufficient for most ordinary transitions, provided the repository and necessary test evidence are accessible. Connection and retrieval must be verified in the actual new conversation; they are not guaranteed by this guide.

## Dual-repository amendment (2026-12-14, owner requested)
Public repository: https://github.com/DSMD1/the-daily-brief — canonical reviewed implementation, accepted decisions, curated docs, checkpoints and test identifiers. Private repository: https://github.com/DSMD1/the-daily-brief-archive — original history and evidence, not a competing policy repository.
Handover Out: first inspect the current branch/PR status; record last tested SHA separately from documentation commit and main. Preserve meaningful failed and completed artifacts, original snapshot identity, checksums, encryption/resume requirements and expiry. Prepare one private archive update at a meaningful checkpoint; verify upload before claiming remote backup. Never put original private transcripts, raw evidence or credentials into public repository. Keep original DOCX even when extracted text overlaps. Encrypted checkpoints require original key; do not disclose it. Do not merge main without explicit approval.
Handover In: verify public main AND active unmerged PRs/branches (currently stacked #1 and #2), then read newest applicable START_HERE/CURRENT_STATE and journals. Verify private repository visibility/authorization and list actual available files. Consult the archive selectively for missing historical rationale or expired evidence. Full ZIP/DOCX access needs binary-safe retrieval and local extraction; ordinary text fetch may fail, use connector base64 if available and verify bytes/hash. Listing or Base64 alone is not proof of successful extraction. If inaccessible, request only missing archive material or connector authorization; use reviewed public docs for ordinary development where sufficient. No need for repeat whole-history review. State unresolved evidence gaps and verify code/test state before implementing. The quick commands above remain valid and now include these rules.

## V1.7 candidate — handoff as research continuation, not history transfer
Read ACTIVE_RESEARCH directly after CURRENT_STATE; inspect current open PRs, including documentation-only and development PRs. If canonical main lags, identify reviewed versus unmerged work, reconcile current state with real code/tests and report it. Do not adopt unapproved proposals merely because active plan records them.
Handover Out: persist active research before substantial next work and on context-risk signals; use open/interim journal for incomplete research. The assistant must actively check completeness of user questions/preferences, alternatives, rationale, staged roadmap, actual results/case lessons, pending tests and constraints. Verify written refs/links and revision; never leave only a chat summary if GitHub writes are available. Owner retains merge authority. No routine request to export/upload prior chat; archive lookup only for genuine missing rationale/evidence. If connector fails, request minimum missing reviewed files, not full transcript by default.
Handover In: answer short Recovery Report and reconstruct research intent, alternatives and status as well as versions. State which constraints would prevent a seemingly attractive change. Recover whole active research plan before proposing another. Compare actual PR and tests. If missing material, first search docs/journals/PRs; consult existing archive selectively only if necessary. Clearly state unresolved gaps.
Proactive limit guidance: no exact quota counter or reliable system pre-warning available. At large outputs, many test/decision cycles, signs of truncation or a new major stage, assess context risk and save before proceeding. If risk high, recommend handoff after durable readback; no guarantee of warning before forced cutoff. Continue in same chat when safe.
Acceptance: [RECOVERY_ACCEPTANCE](RECOVERY_ACCEPTANCE.md). A new conversation performs independent docs-only recovery without copied transcript. It can stage its own sanitized report in GitHub on a separate branch for evaluation, with owner review, so owner need not transport responses. If no actual new conversation yet, mark acceptance pending.

## Both-conversation reasoning map
After ACTIVE_RESEARCH, read RESEARCH_COMPASS and linked domain/journal sections relevant to the decision. It captures original motivations, owner challenges, alternatives and transfer cases across both conversations without requiring raw transcript access. One-time V1.7 acceptance includes first-conversation product/accuracy/reliability/identity application tasks. Future handovers use compact current-state and topic-specific checks, not a full history exam. If a material gap arises, consult the existing private indexed archive through the connector before requesting any owner upload; distinguish old F anchors from new conversation-specific P anchors. No routine conversation export.
