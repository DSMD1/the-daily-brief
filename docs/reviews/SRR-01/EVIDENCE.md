# SRR-01 研究證據與重算方法

2026-12-18 HKT。獨立 Review 的附錄。只含衍生統計、反例及定位資料。沒有新模型請求、外部搜尋實驗或發布授權。下文 .31d 指 V58.2.31d，.5i 指 V58.3.5i。

## E1 研究基線

- [main 6b08c30](https://github.com/DSMD1/the-daily-brief/tree/6b08c30224f5729c6442223099ce61ea9bccd4eb) 為正式基線。[PR #5](https://github.com/DSMD1/the-daily-brief/pull/5) 的 dev/v58-writer 於研究時為唯一開放開發 PR，仍是 Draft，分支自 8c39d39 分出。開 PR 前觀察到 mergeable=false，整合時重新檢查。不可用舊分支覆蓋 main 較新 PKCI 文件。
- [開發快照](https://github.com/DSMD1/the-daily-brief/tree/7af6f8fd39076ae0d267bcf0023ac816ac6cbe7f) 下所有工程路徑均相對 repo root。[最近七個提交的差異](https://github.com/DSMD1/the-daily-brief/compare/dbabb6b29b67926d41e13342a84dd4b25908c8a0...7af6f8fd39076ae0d267bcf0023ac816ac6cbe7f) 只有文件。V58.3.6 程式 95aaafb99479915130bc2c53cfdf5fb9d73691da，工程 HEAD dbabb6b29b67926d41e13342a84dd4b25908c8a0。查工程 HEAD 及交接 HEAD 的 workflow_dispatch 未見執行，私庫未找到 .6 manifest。未宣稱已通過。
- [上次成功 Run 50222335740](https://github.com/DSMD1/the-daily-brief/actions/runs/50222335740) 對應 deb6b58a40eb3832d9918180d555c0a3abd7c538，job 154892606579。查詢 workflow runs 時要帶 workflow_dispatch，單查 commit 曾對已知成功的 .5i 回傳空集合。核對 job、版本、manifest 與實際回覆，不能只看綠燈。
- 私人 DSMD1/the-daily-brief-archive @ bd07ec1270bb27ab2a7bacadbbfe9f6792cf1e89，以下私庫路徑皆相對 research/。只在獲授權的私人環境讀取。不得將原文、Draft、原始回覆、私密憑證、封存檔或聊天記錄放入公開 PR。

## E2 選材交集，SRR 重新分析

來源為 v58.2.31c/editorial-reference.json 的 cases、v58.2.31d/ab-live-review.json 的 tasks 及 rows、v58.3.2/matched-writing-inputs.json 的 cases。另有 v58.2.31d/ab-reference-comparison.json 可核對。參考 [31c](https://github.com/DSMD1/the-daily-brief/actions/runs/49852829325)、[31d](https://github.com/DSMD1/the-daily-brief/actions/runs/49854303725)、[3.2](https://github.com/DSMD1/the-daily-brief/actions/runs/49861384970)。

每事件獨立建集合，不可跨事件用 S1-P1 等局部識別碼合併。H 是 baseline.evidence，逐一在 tasks.units 中按 event、source_id、unit_id、text 核對，84/84 一致。R 是 stage=A 已驗收結構的 validated.reader 中的 unit_id。U 是 R 聯集各 claims 的 unit_ids 與 context_ids。L 在 U 外再計入 limit_ids，僅供追蹤。這些集合均非 Writer 授權。Group 命中指預設 groups 中至少一個 ids 在該集合，非完整回答、真值或文章品質。

|事件|原始段數|按既知排除後 D*|H|R|R∩H|U|U∩H|H 未見於 L|Group 命中 R / U / H / 全部|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
|T02|74|31|22|5|3|8|4|15|3 / 4 / 8 / 8|
|T03|33|33|16|7|7|7|7|9|5 / 5 / 6 / 7|
|T04|60|52|23|5|5|6|6|12|3 / 3 / 6 / 8|
|T06|28|28|23|6|6|9|8|14|5 / 5 / 7 / 8|
|總數|195|144|84|23|21|30|25|50|16 / 17 / 27 / 31|

D* 為本次新增的離線可得性對照。依 .31c excluded 的 event-source 及含首尾的段號範圍，T02 移除 S2-P24–26 和 S4-P1–40，T04 移除 S1-P44–47 及 P54–57，另兩例未標排除。剩餘 144 段含全部 84 段人工材料，觸及 31/31 參考群組。這個結果由人工排除和同源 Reference 構成，天然有利於 D*，不能當作自動隔離成功、成稿改善或安全證明。段落數不等於 token 數。D* 和日後自動 D 必須分列。

- 21/84=25%，25/84≈29.8%，分母均為 H。R 中 21/23 同時在 H，顯示重疊方向不對稱。不能寫成遺失 75% 有用資訊。人工材料也只命中 27/31。
- U 相對 H 未命中的例子有 T02 夜間及上課安排、家長控制、其他回應和訴訟背景，T03 獲釋人士，T04 現行適用範圍、營運及 Charter、部分反應，T06 推出條件和過往適用範圍。可能有替代段落。需要判讀重要性及多段依賴。
- T02 S4-P9 被列為必要語境，理由卻承認是另一宗事件。不能用集合聯集直接自動放行。T04 C5 把帶有錯誤下半句的複合主張整體否定，遺失獲支持的金額部分。兩種錯誤要分別處理。
- .3.2 兩臂都由人工挑選，22/16/23/23 段和 12 組依賴。test_writer_context_preparation.py 與 test_writer_actual_writing.py 只隔離額外結構的影響。不能據此宣稱 A 已寫出同等文章，也不能假定 R 是正式交接規格。

## E3 成本與覆核

[.31d 結果](https://github.com/DSMD1/the-daily-brief/pull/5#issuecomment-7779171385)。按 rows.stage 加總 usage.totalTokenCount，未回報者標缺失，無法用成功請求時間推算整體並行耗時。

|事件|A|B_reader + B_verify|只看 B_verify 與完整參考不一致處|要求全文|
|---|---:|---:|---|---|
|T02|5843|7878|C6 partial → none|否|
|T03|4018|5341|C5 partial → none|是|
|T04|5368|6791|C4 full → none|是|
|T06|3651|5050|C3 full → partial|否|

A 4 次 18,880，B_reader 15,149，B_verify 9,911，B_recovery 15,488 加一次未知的 503。B 共 12 次至少 40,548。前兩步 25,060 較 A 高 32.7%，四例方向相同。這是抽去實測 recovery 的帳面分解，並非另一次自適應實驗。test_writer_ab_comparison.py 中只要已選材料少於全體且前置有效即強制覆核，覆核亦不得新增 reader 選段。四個偏差中只有兩項主張自行要求全文，不能據此估計普遍漏報率。部分偏差源於所見證據不同。

A 23/24 狀態吻合。匹配三案 A、B 各 17/18，Reader Groups 分別 11/24 和 10/24，tokens 14,862 與 35,207。四例累計請求時間 A 44.29 秒、B 183.26 秒。A 有跨事件例，B 有服務失敗。24 探針為 10 full、4 partial、10 none，並非 24 件獨立新聞。

歷史單來源反例見 v58.2.23/fresh-semantic-review.json、v58.2.25/reader-live-review.json、v58.2.28/verification-live-review.json。A 19,715，Reader 17,933，Selected Verify 9,405，合計 27,338，較 A 高 38.66%。Reader 加全文核實共 36,458。Reader-only 曾將群組交集由 14 提升至 23，聯集 24，分母 31，含被拒的原始診斷資料。兩批 31 群組不可合併。較長噪音來源仍可能受益，沒有可靠路由閾值。

## E4 Writer、背景和自然重複

- [.3.1](https://github.com/DSMD1/the-daily-brief/actions/runs/49858505728) v58.3.1/foundation-audit.json，16 次中 15 份可檢，11 份缺 71 個標記關聯，並非 71 個事實錯誤。人工拆解八個分量只是參考。
- [.3.3](https://github.com/DSMD1/the-daily-brief/actions/runs/49970465867) v58.3.3/writing-live-review.json。8 次，6 個結構通過，3 組可配對，T04 兩稿 ID 均是 1 而非 T04。基準 12,883、結構 14,976，輸入 9,394 vs 11,505，輸出 3,489 vs 3,471。增加 2,093 tokens 幾乎全由輸入造成。有效配對 9,554 vs 11,065。只有 T06 有匿名讀者直接評價，兩篇相若，較短的乙是 structured，不能等同研究架構 B。見 [讀者回覆](https://github.com/DSMD1/the-daily-brief/pull/5#issuecomment-7794811914) 及 J014 .3.4。
- T02 內文保留金額上限而標題或摘要弱化，推出時間混合。T03 角色、時間、歸因和年齡範圍。T04 H 已有 S1-P10 及 S2-P2，兩稿提及部分適用範圍但未明示部分只看非 BBC 點播服務者的影響，費額變化不能推出機構總收入變化。T06 批准、推出、局部測試範圍及訂閱資訊。錯 ID 稿只能診斷。這些是相對提供來源的檢視，無獨立世界真值核證。
- .5a 人工移除後由 144 降至 128 段。.5b v58.3.5b/background-gap-live-review.json 8 次 0 有效，缺 root reason。.5c v58.3.5c/background-gap-refinement-review.json 4/4 有效但沒有自發缺口。樣本也縮至 T03、T04，不能全歸因 Prompt。.5d v58.3.5d/context-coverage-reference.json 是人工答案。
- .5e 54 筆搜尋記錄、52 URL、7 次探測零正文。.5f 重用資料，6 次 fetch_once 取得 3 份正文，選樣與解析有變。.5g 59 段，4 候選、55 保留不使用。.5h T04 減量組移去 S1-P10、P30、P31 和 S2-P2，並非只移除單一因素。2020 官方資料只作歷史說明，具名評論不是現行法核實，另一來源時間疑點未解除。禁止背景補足核心事實。
- .5i v58.3.5i/combined-research-live-review.json，45 fixtures，8 請求，A 4/4 vs A_context 3/4，17,956 vs 19,411 tokens，47.55 vs 60.33 秒。有效配對三組狀態相同。五問中四項已有答案、一項即時細節，在 claim hold 前已無背景候選。T04 reduced 提問集中國會進度及執行，未問繳費範圍。未提問不能證明答不出。
- .31d 與 .5i T03 full A 的 payload_sha256 相同，12,776 bytes，同報 gemini-3.1-flash-lite，六狀態一致，Reader 7→8，多 S1-P23。不是穩定性估計。T04 由 60 段改為 52 段，payload 不同，不當重複樣本。

## E5 私庫核對值

本次原始審閱重算以下 UTF-8 內容 SHA256 與既有 pins 或 manifest 相符。不是所有封存檔的還原證明。

|research/ 相對路徑|bytes|SHA256|
|---|---:|---|
|v58.3.2/matched-writing-inputs.json|75950|61b2e7b467df8f8f621e09f1b51417ef7b893ea62c74ad54b6ab679158a01d39|
|v58.3.3/writing-live-review.json|78408|4d5e2ae736de5d70707a1592cdda26f0a6d3a58b6fc17e2c9c3d1115b28db0eb|
|v58.3.5c/background-gap-refinement-review.json|18207|9dd968df17d76b143d75341cf84a064b7178872fa5d6ee6c629a9b8104edb1d4|
|v58.3.5h/experimental-background-view.json|14165|cbdbef79f93147765e0b2cac7ed91be72a25e36c5d341d566086d52d63ae49e6|
|v58.3.5i/combined-research-live-review.json|89056|4fc994111873dd76236e8cd8318aaa402590b41452f49c5c21fddd1b2283a211|

完整 run 對照及早期限制見 [J014 交接 KU1–7](https://github.com/DSMD1/the-daily-brief/blob/7af6f8fd39076ae0d267bcf0023ac816ac6cbe7f/docs/journal/J014-V58.3-interim-handover.md)。