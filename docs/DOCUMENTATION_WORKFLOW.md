# Documentation Workflow
## Storage
Canonical public knowledge in existing `the-daily-brief/docs/`. Private archive in separate private repo or secure local backup; original DOCX files and sensitive artifacts must not be copied to public repo. ChatGPT Project holds latest accessible reviewed docs; remove/replace stale copies or label version. GitHub commit is canonical, not chat memory.

## Updates
| Trigger | Update |
|---|---|
| Every meaningful test/bug fix | CURRENT_STATE, TEST_REGISTRY |
| Accepted design change | new ADR + affected domain docs |
| Milestone | VERSION_HISTORY, ROADMAP, architecture if changed |
| Constitution change | explicit owner agreement and ADR |
| New conversation | checkpoint first, read START_HERE and CURRENT_STATE, then relevant files |

ADR fields: context, decision, rationale, alternative, consequences, status, source anchor. Supersede rather than delete. Never let discussion-only ideas overwrite accepted policy. Test registry records input/run/commit when available, mode, scope, output, failures and limitations.

## Recovery acceptance test
Open a new conversation with public docs (and current source/artifact only when needed). Ask it to explain: no category quota; edition-first; event vs article vs storyline; evidence sufficiency vs validity vs fidelity; two-strike policy; passive tracking; 57.5.1 failure and five audits; exact next step and unknown run ID; live vs target version; public vs private boundary. It must not infer deployment or claim verified facts from headline tests. Any incorrect/missing answer → update docs and repeat before resuming development. A new conversation test has not yet been performed.
