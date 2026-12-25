# J004 — API diagnostics and recovery infrastructure

Status: V51–V55.4 historical stage tests complete; production integration not independently confirmed.

Historical reconstruction from archived project conversations and PKCI V1.1; not an independently replayed test or commit audit. F references identify zero-based XML paragraphs in the private full archive. Candidate news labels are examples, not verified news claims. Missing run IDs, artifacts and dates are unknown unless stated.


## Objective / initial state
Intermittent Gemini 503 failures blocked large editorial tasks and wasted previously completed work. Determine actual failure class before permanently shrinking editorial workload or adding paid services.

## Discussion and exploration
Health checks, output caps, input compaction, different model fallback and batch splitting were considered. A simple successful ping cannot prove real workloads will work; a large payload can succeed later unchanged. The owner wanted Gemini preferred and alternatives only when necessary, within HK$0. No automatic paid fallback. Model availability and schema correctness are different issues.

## Experiments and results
| Version | Reported observation | Consequence |
|---|---|---|
| V51 | small 138-byte, large 197,420-byte JSON and 79,727-byte Chief simulation succeeded | payload size alone insufficient explanation |
| V52 | all 8 scouts recovered in 57s, actual 128,572-byte Chief request 503 after healthy ping | preserve prior tasks, assess real workload |
| V53 | original 128.6KB/16k output, 8k cap and compact 45.2KB all 503; before/after health 200; OpenRouter free 404 | no evidence downsizing solved failure; reject paid escalation |
| V54 | 4/4 HTTP responses; original payload later generated 60 events, 12.02s, 24,206 input tokens; new prompt schema failed | capacity fluctuation plausible, not proven sole cause |
| V55.1–3 | recovery engine, partial publication, website integration | staged development; separate execution and display |
| V55.4 | mock 3 models each two 503; 2 safe full + 8 briefs; separate runner resumed remaining 8 with 4 mock calls, zero extraction repeat, 10/10 completed | simulation proves path, not real uptime or accuracy |

## Final decisions and rationale
- Model-specific consecutive 503 policy: first strike fallback; successful validated real task resets that model; second consecutive strike disables model for cycle; health check insufficient. Prefer last successful eligible model. No extra fixed 3-minute cooldown or separate circuit breaker; normal pacing retained. Format errors require appropriate local retry/split, not automatic 503 strikes.
- If all eligible models fail to progress: save compatible encrypted checkpoint and stop current cycle, safely publish eligible partial output on initial exhaustion; retain previous complete edition. Automatic up to four cycles including initial, 30/60/120-minute intervals, manual one extra. Reset cycle strikes but retain cumulative resource constraints. Save each valid task immediately, atomic writes, no unnecessary repeat. Recovery display truthful and unobtrusive, hidden on normal completion.
- Test budgets are safeguards rather than product quality metrics. A request ceiling is not permission to keep retrying a model already disabled.

## Later operational question / unresolved
Old Test News Collector schedule historically `7,22,37,52 * * * *` checks every 15 min for recovery; if no pending tasks it should skip collection/API. Owner asked about recurring green runs in V57; recommendation was disable old test workflow while isolated V57 workflows run, not disable production Daily News Brief. Actual latest workflow state and logs are unverified. Verify scheduling, artifact expiry, checkpoint key compatibility, per-cycle/total budgets and safe publication in final end-to-end integration.

## References
F:09766–13990 (10215–10265, 10637–10685, 11260–11335, 12699–12760, 13673–13745); F:32029–32075. [Reliability](../RELIABILITY_AND_RECOVERY.md), [ADR-004](../decisions/ADR-004.md), [test registry](../TEST_REGISTRY.md).


## V53 provider history recovered at V58.9.1 (2026-12-24 HKT)
Owner recalled the same AI previously tried. The indexed original private Conversation 001 P09470–P09514 explicitly compared OpenRouter, Cloudflare Workers AI, Groq and Cerebras: OpenRouter was first candidate, Cloudflare second (10,000 daily Neurons; some models paid), Groq third (8K TPM barrier for a ~23K-token SEA Editor). Selected exact model was Qwen3.8 27B via OpenRouter, ID qwen/qwen3.8-27b:free, not a Cloudflare endpoint. P09730–P09781 records actual V53 Chief Editor diagnostic, 72 proposals/111 sources: E OpenRouter 404, the provider stated the free variant unavailable and paid variant available; no automatic paid fallback. P09849–P09854 records service response received but Qwen editorial quality not tested. P10030–P10037 and P10254 record later pause of OpenRouter/local AI to focus Gemini diagnostics. No successful Qwen Writer or Cloudflare endpoint run found in the accessible indexed historical Conversation 001/002 or current published development records; absence of found evidence is not proof no other test occurred. This corrects earlier V58.9.1 summary that named only OpenRouter 404 without exact model and prior Cloudflare consideration. V58.9.2 candidate would be a new direct-host route and actual matched Writer task, not a novel model or a repeat of the old failed Chief request. First verify current eligible free access and provider/model applicability; no paid escalation; no source reacquisition, no production changes, no live requests yet. Historical evidence is indexed conversation-derived, not independent replay of V53 original artifact.
