# The Daily Brief — Conversation Handover Protocol

Status: operating guide for the PKCI framework. GitHub `main` is the canonical source for committed documentation and implementation; runtime evidence must be verified separately.

Repository: https://github.com/DSMD1/the-daily-brief

## Quick commands — PKCI V1.7

### Handover Out — old conversation
> 請執行 The Daily Brief 的 PKCI Handover Out。確認 GitHub main、所有 active PR、最新 Commit、實際測試及未保存工作；依最新版 HANDOVER_PROTOCOL、COLLABORATION_PROTOCOL 及 DOCUMENTATION_WORKFLOW，把重要研究整理成完整 Knowledge Units（原始問題、我的疑慮、獨立分析、不同方案、取捨、證據、決定與狀態、重新考慮條件、下一步），保留合作方式、完整研究規劃、未完成討論及測試限制；把重要經驗轉化為可運用的判斷原則，指出適用條件、反例、失敗原因、證據強弱、何時不應沿用及何時值得重新研究，並連結下一階段的具體問題。更新 ACTIVE_RESEARCH、相關 Development Journal（未完成用 Interim Journal）及必要 Documentation，直接提交至已授權的 GitHub branch/PR 並重新讀取驗證；不擅自 Merge 或改動 Production。確認私人 Evidence 備份及到期風險。提供簡短 Handover Out Report、確切 Commit/PR、尚未保存或無法取得的資料及接續點。若寫入失敗，提供最少必要的完整替換檔案與路徑，不要求我常規搬運原始對話，不把未驗證工作寫成已完成。

### Handover In — new conversation
> 我們繼續 The Daily Brief 的開發。請執行 PKCI Handover In：從 GitHub（DSMD1/the-daily-brief）確認 main 及所有 active development/documentation PR 的最新狀態，取得最新適用的 START_HERE、HANDOVER_PROTOCOL、COLLABORATION_PROTOCOL，先理解我們的合作及研究方式，再讀 CURRENT_STATE、ACTIVE_RESEARCH、RESEARCH_COMPASS、相關 Documentation、ADR、Development Journal、程式、Workflow 及實際測試證據。恢復完整研究規劃、重要 Knowledge Units、原始問題、取捨原因、未解決問題及下一步，區別已接受、已實作、已驗證和候選方案。先提供簡短 Recovery Report，並以當前任務作一次實際 Knowledge Application：主動找出相關歷史案例及原始理由、比較本次條件是否相同、區分必須遵守的決定與可重新檢討的假設、說明沿用或不沿用的原因，以及如何影響當前方案、風險與測試。不是背誦文件或盲從舊結論；提出獨立分析、反例及有證據支持的建議，保留已驗證成果，再按已同意方向繼續研究；重大設計改動先討論，保護 Production 及已有成果。資料缺失先查現有 GitHub 紀錄，僅必要時查私人 Archive，不要求我常規重新上傳或複製舊對話，不自行推測。研究中主動在重要決策、階段轉換、大型工作或風險之前保存 Knowledge Units 至授權 branch/PR 並驗證，不等到對話限額才保存。

### Save Research — optional manual trigger during ongoing work
> 請執行 The Daily Brief 的 PKCI Save Research。把目前有長遠價值但尚未持久保存的討論、Knowledge Units、實際結果、未決問題、完整研究接續點，以及新證據如何延伸、挑戰或修正既有知識（適用條件及重新考慮原因）更新至 ACTIVE_RESEARCH 或 Interim Journal，直接提交到已授權 branch/PR 並核對讀回，報告 Commit、缺口與下一步。不必結束對話或完成 Checkpoint，不擅自 Merge。

Commands invoke this protocol, not separate software or background jobs. Proactive saving applies without waiting for Save Research. If main still has the earlier protocol, locate the applicable active documentation PR and disclose its review status.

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
2. Discover main and all active PRs; identify the latest applicable START_HERE and reviewed/candidate refs. Read START_HERE, HANDOVER_PROTOCOL and COLLABORATION_PROTOCOL first (collaboration method before content), then CURRENT_STATE, ACTIVE_RESEARCH, RESEARCH_COMPASS, DOCUMENTATION_WORKFLOW and relevant ROADMAP, constitution, handbook/architecture, ADRs, journals, TEST_REGISTRY and VERSION_HISTORY. Follow references as needed; do not reread every historical file for every ordinary task.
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

The Handover Out and In commands above are sufficient for most ordinary transitions, provided the repository and necessary test evidence are accessible. Connection and retrieval must be verified in the actual new conversation; they are not guaranteed by this guide.

## Dual-repository amendment (2026-12-14, owner requested)
Public repository: https://github.com/DSMD1/the-daily-brief — canonical reviewed implementation, accepted decisions, curated docs, checkpoints and test identifiers. Private repository: https://github.com/DSMD1/the-daily-brief-archive — original history and evidence, not a competing policy repository.
Handover Out: first inspect the current branch/PR status; record last tested SHA separately from documentation commit and main. Preserve meaningful failed and completed artifacts, original snapshot identity, checksums, encryption/resume requirements and expiry. Prepare one private archive update at a meaningful checkpoint; verify upload before claiming remote backup. Never put original private transcripts, raw evidence or credentials into public repository. Keep original DOCX even when extracted text overlaps. Encrypted checkpoints require original key; do not disclose it. Do not merge main without explicit approval.
Handover In: verify public main AND active unmerged PRs/branches (verify live list, not old PR numbers), then read newest applicable START_HERE/CURRENT_STATE and journals. Verify private repository visibility/authorization and list actual available files. Consult the archive selectively for missing historical rationale or expired evidence. Full ZIP/DOCX access needs binary-safe retrieval and local extraction; ordinary text fetch may fail, use connector base64 if available and verify bytes/hash. Listing or Base64 alone is not proof of successful extraction. If inaccessible, request only missing archive material or connector authorization; use reviewed public docs for ordinary development where sufficient. No need for repeat whole-history review. State unresolved evidence gaps and verify code/test state before implementing. The quick commands above remain valid and now include these rules.

## V1.7 candidate — handoff as research continuation, not history transfer
Read COLLABORATION_PROTOCOL before CURRENT_STATE and ACTIVE_RESEARCH; inspect current open PRs, including documentation-only and development PRs. If canonical main lags, identify reviewed versus unmerged work, reconcile current state with real code/tests and report it. Do not adopt unapproved proposals merely because active plan records them.
Handover Out: persist active research before substantial next work and on context-risk signals; use open/interim journal for incomplete research. The assistant must actively check completeness of user questions/preferences, alternatives, rationale, staged roadmap, actual results/case lessons, pending tests and constraints. Verify written refs/links and revision; never leave only a chat summary if GitHub writes are available. Owner retains merge authority. No routine request to export/upload prior chat; archive lookup only for genuine missing rationale/evidence. If connector fails, request minimum missing reviewed files, not full transcript by default.
Handover In: answer short Recovery Report and reconstruct research intent, alternatives and status as well as versions. State which constraints would prevent a seemingly attractive change. Recover whole active research plan before proposing another. Compare actual PR and tests. If missing material, first search docs/journals/PRs; consult existing archive selectively only if necessary. Clearly state unresolved gaps.
Proactive limit guidance: no exact quota counter or reliable system pre-warning available. At large outputs, many test/decision cycles, signs of truncation or a new major stage, assess context risk and save before proceeding. If risk high, recommend handoff after durable readback; no guarantee of warning before forced cutoff. Continue in same chat when safe.
Acceptance: [RECOVERY_ACCEPTANCE](RECOVERY_ACCEPTANCE.md). A new conversation performs independent docs-only recovery without copied transcript. It can stage its own sanitized report in GitHub on a separate branch for evaluation, with owner review, so owner need not transport responses. If no actual new conversation yet, mark acceptance pending.

## Both-conversation reasoning map
After ACTIVE_RESEARCH, read RESEARCH_COMPASS and linked domain/journal sections relevant to the decision. It captures original motivations, owner challenges, alternatives and transfer cases across both conversations without requiring raw transcript access. One-time V1.7 acceptance includes first-conversation product/accuracy/reliability/identity application tasks. Future handovers use compact current-state and topic-specific checks, not a full history exam. If a material gap arises, consult the existing private indexed archive through the connector before requesting any owner upload; distinguish old F anchors from new conversation-specific P anchors. No routine conversation export.

## V1.7 collaboration-first and save-before-risk operating rules (latest)
- Explain collaboration method through a concrete application to current research, not personality traits. Distinguish owner questions from approval. Recover full active roadmap and relevant Knowledge Units before proposing alternatives. Report material missing rationale and status succinctly. No routine transcript reread or comprehensive exam.
- Save small active record/interim journal at material question/decision boundaries, before large tool-output/code/test cycles, stage transitions or context instability. Save first, then continue. Do not wait for exact quota or owner reminder. If high risk, recommend handoff only after verified durable save. Save Research is optional, not an owner obligation.
- Handover Out readiness requires authorized branch/PR, commit, readback and links verified, unresolved evidence and artifact expiry disclosed. If writes fail, provide minimal complete replacement files/paths; mark not durable until confirmed. Retrieve/retain expiring artifacts privately when authorized; record actual bytes/hash and encryption/restore limits. Listing is not backup proof. No forced merge or production change.
- Abrupt cutoff without Handover Out: recover latest durable record, inspect newer PRs/code/tests, reconcile discrepancies; consult existing docs/archive for actual gaps before asking owner for minimum missing material. Never restart validated work merely because a transcript is absent.
- One-time independent acceptance may use an owner-reviewed pinned candidate PR before merge or reviewed merged main. New conversation without original transcript content or copied historical answers; read collaboration method first and follow RECOVERY_ACCEPTANCE. Merge alone is not acceptance; archive-assisted development recovery is valid but not a clean test. No exact quota or guaranteed advance warning.

## V1.7 Knowledge Application — operational refinement after practical acceptance
Owner requested final command review on 2026-12-15 after the owner-approved 11/11 practical evaluation (PR #7). Reading and retrieval are necessary but not sufficient. Apply existing knowledge actively; do not introduce a competing architecture or another routine comprehensive examination.
- Out / Save Research: for material Knowledge Units, preserve transferable lessons, why a decision worked or failed, evidence strength, conditions and counterexamples, unresolved alternatives and reconsideration triggers. Link the current research question to relevant previous units. Do not promote anecdote or a narrow fixture to universal rule. Keep record compact and link to source instead of duplicating every document.
- In: after the collaboration method and live-state recovery, apply a short task-specific reasoning cycle: (1) identify the present reader/system problem and current authority/status; (2) retrieve directly relevant past cases, decisions and reasons, following evidence links selectively; (3) compare assumptions, scope, data and constraints; distinguish applicable lessons, non-applicable precedents and unknowns; (4) give independent recommendation, alternatives/counterarguments and a bounded test or concrete next action; (5) preserve what new evidence changes in the next material Knowledge Unit. Do not simply repeat the old plan or reopen decisions without reason.
- Keep authority explicit: accepted product/editorial/architecture constraints remain in force until owner-approved change; observed evidence is scoped, not universally true; hypotheses and proposals may be challenged. If new evidence contradicts prior conclusions, surface it, preserve history and discuss before material changes. Reuse validated work where conditions match.
- Recovery Report includes one concise applied example relevant to the actual next task: prior lesson -> applicability/limit -> present decision/test. No mandatory checklist for every small question, no whole-history reread or repeated eleven-task acceptance. If a material gap blocks the decision, retrieve only relevant files/evidence, or report uncertainty and agree a proportionate next step.
- Example: V56 low enrichment adoption was not automatically a failure; unnecessary/irrelevant research and missed valuable gaps were separate problems. Apply this to V58.2: evaluate meaningful supported detail, not word length or number of selected spans; compare controlled A/C conditions; allow no added detail when A is sufficient. V56/V57 evidence motivates a test, not proof C is superior. See [J005](journal/J005-source-and-evidence.md), [J014](journal/J014-writer.md), [ACTIVE_RESEARCH](ACTIVE_RESEARCH.md). This is a concrete application of existing research, not a new accepted Writer production policy.
