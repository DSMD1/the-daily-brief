# Version History
Conversation-derived milestone chronology; not an exhaustive per-commit changelog. V1–V44 detailed intermediate changes require further indexing; do not assign guessed version numbers.

| Version | Milestone / learning |
|---|---|
| V1 | Working static daily site; first end-to-end run reported 49s |
| early V2–V44 | Magazine design, Essential 10, categories/multi-tag, article depth, images, catch-up; AI newsroom roles |
| V45–49 | evidence gate, fidelity, body extraction, Google News source locator |
| V51–55 | 503 investigation; fallback, two-strike, encrypted checkpoints, recovery, partial publish |
| V56.1–.3 | internal/external source discovery, publisher locator, hybrid researcher |
| V56.4–.4.3 | evidence sufficiency and adaptive/targeted recovery |
| V56.5–.5.3 | pipeline, title accuracy, identity protection and update compatibility |
| V56.6 | paired enrichment quality test; upstream selection and writer issues identified |
| V57.1–.2 | editorial audit, scout coverage/reserve |
| V57.3–.3.1 | safe consolidation, adaptive group validation, mixed proposal review |
| V57.4.1 | independent newsworthiness |
| V57.4.2–.2.2 | hierarchy, article composition, basic storyline awareness and fix |
| V57.4.3–.3.1 | Chief Editor, final ranking and decision architecture; homepage-first failure |
| V57.4.3.2 | edition-first |
| V57.4.3.3 | distinct article value and placement; Category Only |
| V57.4.3.4 | complementarity refinement and group/orphan review |
| V57.5 | editorial integration on fresh snapshot, provisional plan |
| V57.5.1 | independent audit interrupted by response format |
| V57.5.2 | resumed with smaller focus batch; 24 validated reviews retained, format failure |
| V57.5.3 | exact deduplication, shared source hints, per-review validation and targeted retry; 41/58 |
| V57.5.4 | multiple valid evidence pairs per event; 58/58 matches, 645/645 scout, 48/102 joint |
| V57.5.5 | joint pair validation, audit-only 64 ceiling; first run 102/102 joint, recovery finished all five diagnostics |
| Docs V1.0 | recovery draft, public docs and private source traceability; new frontend transparency requirement |

## Detailed historical navigation
The original engineering version labels and product versions were not one sequence; retain both, do not infer missing version labels. This is a phase index, not a full commit log.
| Original discussion phase | XML paragraph anchors F | Main topics |
|---|---|---|
| V1 / early V2 | 00000–02319 | initial idea, zero cost, repo, RSS, first deployment, regions/tags, extraction |
| V2.3–early frontend | 02320–05089 | multi-editor, early reliability, magazine previews, data integration |
| Preview6–10 / Image V5 | 05090–06442 | article depth, images, approved design baseline |
| Accuracy and source fidelity | 06443–07834 | over-conservative verification, source-grounded correction |
| V46–49 | 07835–09765 | extraction diagnostics, evidence gate, source discovery, direct RSS |
| V51–54 | 09766–12698 | model experiments, 503 causes, free-only fallback, recovery design |
| V55 | 12699–13990 | final spec, recovery engine, partial publishing, website, cross-run test |
| V56 design | 13991–15475 | enrichment, research timing, V2/V3 boundary |
| V56.1–4.3 | 15476–18499 | internal/external, direct locator, hybrid researcher, sufficiency, adaptive recovery |
| V56.5–6 | 18500–20483 | integration, resource allocation, identity regression, paired evaluation |
| V57.1–3.1 | 20484–23226 | coverage, reserve, consolidation, mixed review |
| V57.4.1–2.1 | 23227–25673 | value, hierarchy, semantic discovery, group recovery |
| V57.4.2.2 | 25674–26545 | storyline awareness and continuation |
| V57.4.3–3.1 | 26546–29049 | global chief, auditor, held review, homepage-first failure |
| V57.4.3.2–3.4 | 29050–31125 | edition-first, placement, sparse ranking, supplement refinement |
| V57.5–5.1 | 31126–32077 | fresh integration, audit, old collector discussion |

Anchors correspond to original DOCX XML paragraphs (0-based, including empty paragraphs); local searchable transcript preserves numbering. Historical report headings are indexed separately in private archive. Neither index proves every proposed change was deployed.

## Knowledge infrastructure revisions
- V1.1: expanded domain knowledge and local searchable archive; upload not independently confirmed.
- V1.2: journal index/template, retrospective and interim journals, ADR-012, portable recovery and checkpoint documentation policy. Owner upload and recovery acceptance pending. See [journal index](journal/INDEX.md). No engineering version advance.

## Dec 13 verified checkpoint amendment
V1.2 docs uploaded and practical recovery accepted; standard handover protocol added. V1.3 checkpoint draft records actual GitHub runs, adopted collaboration process and current development status. No V2 production launch. V57.5.5 success run 49114162363, code commit a61d85db403a2c056c9912463ee7546a4e4782a3. See J009/TEST_REGISTRY for evidence and limitations.

## V57.6 checkpoint and PKCI V1.4
- V57.6: 90 nominated sources plus 20 controls; independent gap analysis. Potential omissions, not true recall.
- V57.6.1: reverse pair identity test; conservative splits, conflict/over-separation risk.
- V57.6.2: paired three-axis and contextual review; A/B confounds and contextual over-merges.
- V57.6.3: lightweight adapter; 13/14 chosen regression checks; no new daily layer.
- V57.6.4: opt-in integration, exact old plan replay, shadow test complete; residual mixed-event merges remain. No production adoption. Source Department integration is next.
- PKCI V1.4: private archive verified, dual-repository handover, V57.6 checkpoint (draft stacked PR #2; main unchanged).

## V57.7 checkpoint and PKCI V1.5
- V57.7 handoff and .1 validity: event ownership preserved; 11/12 validity partial.
- V57.7.2 allocation and .2.1 recovery: routing verified, 0/3 bodies recovered; defer direct-source coverage improvement.
- V57.7.2.2 scoped body review: six targets, four advisory nominations.
- V57.7.2.3 bounded feedback: one shadow split, 88 unchanged; no adopted plan.
- V57.7.3 context: 4/4, ten candidate spans, no fresh external research; all context separate from core. Scoped research concluded, not production adoption.
- PKCI V1.5 draft: J012, ADR-014, registry, current state and private evidence bundle (local only). Passive storyline discussion next.

## V57.8 and PKCI V1.6
- V57.8.1: chronological historical retrieval, 237 legacy proxies, zero AI.
- V57.8.2: directional information delta, 25/25 pair reviews after targeted format repair; six synthetic expectations matched, historical ambiguity remains.
- V57.8.3: optional sidecar over 102 ledger rows, 14/14 pair hints, original 89 articles unchanged; no production consumption.
- PKCI V1.6: J013 and ADR-015; scoped research concluded. V57.7 archive status amendment (Dec 15 SGT): PR #3 merged to main d5673f5bf36146e718eacfc9dd6f28525ce03d1a after owner upload; private repository listing rechecked, the-daily-brief-v57.7-evidence-private.zip, 5,497,314 bytes, Git blob bdeea4f5deacad67426204bfae5794ab8703d9e2. Supersedes older pending-upload statements; encrypted contents not independently decrypted.

## 2026-12-15 — V58.1 and PKCI V1.7 candidate
V57.8 PR #4 merged; V58.1 Writer handoff test succeeded on open PR #5 (26 checks, zero AI, no article generation). See J014 and TEST_REGISTRY. PKCI V1.7 candidate documentation-only improvement after actual handover gap: durable ACTIVE_RESEARCH, detailed journals, recovery evaluation. See J015/ADR-016; independent acceptance and owner review pending. No V2 production launch.
