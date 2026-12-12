# Reliability & Recovery
Accepted V55 policy (historical test scope; actual current implementation/configuration requires code verification).

## Two-strike model policy
- Prefer last successful eligible Gemini model. First HTTP 503 for a model: strike 1, fallback to another eligible model; distinguish transient from persistent failure.
- Actual successful validated task resets that model's consecutive strikes to zero; a trivial health check is insufficient evidence.
- Second consecutive 503 for that model: unavailable for current cycle. Other models may continue. No extra fixed 3-minute cooldown or independent circuit-breaker timer; retain normal request pacing.
- All models unavailable: save checkpoint, end cycle and enter long recovery cooldown. Historical agreed automatic limit 4 cycles including initial, intervals 30/60/120 minutes; manual recovery one extra cycle. Retain global time/request ceilings. These are V55 design settings, not a guarantee of live configuration.
- Format errors are not automatically HTTP 503 strikes. Diagnose validation, retry/split batches as appropriate, preserve schema/evidence checks; do not bypass validator to finish.

## Persistence and publishing
Save each valid completed task immediately; encrypted checkpoint binds input/version and preserves completed work. Resume only compatible snapshot and task schema; never rerun successful tasks unnecessarily. Atomic output, diagnostics and separate workflow recovery. No API key or decrypted checkpoint in public artifacts. Recovery design includes safe partial publishing after first exhaustion, retaining prior complete edition and clear status panel; normal success needs no error banner. Never publish unverified partial material just to meet schedule.

## Resource constraints
Free-tier target, request/time limits, adaptive batch splitting, model fallback and diagnostic logs (HTTP status, model, finish reason, validator rejection, count). Do not equate diagnostic lines with actual requests. Per-test budgets are diagnostic safeguards, not permanent editorial rules. No paid escalation without agreement. Test workflow is isolated from production.

## Validation history
Historical simulations tested consecutive strikes/reset, alternating models, all unavailable, encrypted recovery and no rework. Current integration still needs full end-to-end testing. Old Test News Collector was suggested to be disabled while V57 runs independent workflows; actual state unverified. Keep Daily News Brief production running; do not change workflow without checking repo.
