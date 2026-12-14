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

## 診斷歷史與不能重新作出的假設
| 版本 | 觀察 | 設計教訓 | 來源 F |
|---|---|---|---|
| V51 | 138-byte 基本請求、197,420-byte 大 JSON、79,727-byte Chief 模擬曾成功 | 大 payload 本身不是充分失敗原因 | 10231–10249 |
| V52 | 8個 Section Editors 全部恢復，57秒；health check 成功但 128,572-byte Chief 返回503 | 不重做完成工作；基本健康檢查不代表真實任務容量 | 10215–10265 |
| V53 | 72提案、111來源；原請求128.6 KB/16k output、8k output、45.2 KB compact 均503；前後 health check 200 | 不因單次服務問題永久縮減內容或拆 Chief；OpenRouter 免費模型404，不自動付費 | 10637–10685 |
| V54 | 相同原 Chief 請求後來成功（60事件，12.02s，24,206 input tokens）；4/4 HTTP成功，新 prompt 一組結構未通過 | HTTP成功與 schema 成功不同；支持容量波動假設，不證明唯一因果 | 11260–11335 |
| V55 | 將故障視為常態，使用有效工作進展決定是否繼續 | 不設短冷卻/獨立 circuit breaker；模型級 strike，不因一個模型503放棄整個 run | 12699–12760 |

## Recovery 操作契約（V55 確定規格）
正常先延續上一個成功模型。第一次503記為 Strike 1並切換；只有成功完成有效任務才清零；同模型連續第二次503停用至下一 cycle。所有模型不能推進才進入 recovery，初次耗盡時啟動安全 partial publishing；自動最多4 cycles（含初次），30/60/120分鐘間隔，manual 額外一輪。Cycle 開始重置 strikes，但累積資源預算不能因新 runner 被抹去。成功任務立即持久化，格式錯誤不同於503；依錯因局部重試、隔離或拆批，不憑空補造缺失資料。正常完成隱藏錯誤提示。來源 F:12699–12760。

V55.4 模擬完整流程：10則虛構新聞已完成選題、提取與寫作，先完成2篇 fidelity，再模擬3模型各2次503；只發布2篇安全全文與8則 brief，狀態 RECOVERING，保留上一完整 edition；獨立 runner 恢復後只校對剩餘8篇，0次重複提取、4次模擬 API、10/10完成。這是模擬資料、實際程式路徑測試，不能當成真實新聞準確率或日常 SLA。來源 F:13673–13745。

## 仍須驗證
實際 repo 的 scheduler、artifact retention、加密 key 相容性、run input SHA、恢復時有無重做、partial publication 邊界。V57各工作流有獨立 checkpoint；舊 Test News Collector 的定時執行是否關閉仍待確認，不能誤停正式 Daily News Brief。來源 F:32029–32075。

## Recovered research priority — 2026-12-15
Owner explicitly preferred solving Gemini reliability first and using alternative model providers only if Gemini genuinely became insufficient. During V54/V55 discussion the owner corrected a shift toward skill-based task routing: efficiency/quality optimization and 503 recovery are separate questions, not competing policies. A future routing experiment may coexist with recovery but must not be claimed to solve outages without evidence. Preserve real tasks, model-specific fallback and cycle recovery rather than repeated short health checks. HK$0 remains target; no new provider or paid escalation automatically. See J004 and RESEARCH_COMPASS; private Conversation 001 P10033–P10037/P11229–P11247.
