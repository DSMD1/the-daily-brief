# Source & Evidence Department
## Accepted purpose
補足不足，適度錦上添花。Research serves understanding, not a fixed count of sources. Evidence Sufficiency is a research decision, not publication-worthiness decision. Major events with supported core facts can be safely shorter; unsupported claims cannot be written as verified fact.

## V56 design evolution
Internal Source Discovery → External Source Discovery → Direct Publisher Locator → Hybrid AI Source Researcher → Evidence Sufficiency & Selection → Adaptive/Targeted Recovery → Pipeline Integration → Event Identity Integrity / Update Compatibility → paired Enrichment A/B Evaluation. Reuse original materials and completed work; Python finds candidate URLs/relationships, AI judges relevant evidence where needed. Google News discovery is not itself original publisher verification. Search for the actual original article where possible; do not bypass access restrictions or rely on unsupported generated text.

## Three separate questions
- Source Validity: is the core claim/event credible and supported? Check attribution, event time vs publication, independent corroboration vs syndicated copies, contradictions, official/primary evidence where needed. V57.5.1 only identifies requirements, not fact-checks.
- Evidence Sufficiency: can the writer explain what happened without invention? Core Facts, Event Details, Necessary Context, Significance, Evidence Reliability. Basic Understanding is the minimum goal; Deeper Understanding is additional value, not a mandatory fixed length or score. Search adaptively for missing valuable information; stop when adequate or resource limit reached.
- Article Fidelity: does generated text accurately reflect evidence? Check people, dates, numbers, claim attribution, causal links, uncertainty and analysis; repair specific unsupported claims, not repeatedly regenerate everything. V58/V59 formal integration pending.

## Evidence levels and output
Article Text, RSS Summary, Headline Only. Use only support available at each level. Evidence Gate prevents invented full stories. Headline-only is limited information, not equivalent to verified full article. Do not remove important coverage merely because full text unavailable; seek better evidence or clearly constrain/hold unsupported claims.

## Identity protection
Search for the same event, not merely same topic. Preserve original identity and source anchors; allow supported updates/corrections without treating all differences as new events. Newly found separate events should be routed back via planned Editorial Feedback Loop, not silently rewrite editorial plan. Supplement causal relationships require body evidence. Background Research triggered by actual understanding need, distinct from ongoing storyline tracking.

## Test evidence
V56.6 paired test: 20/20, body evidence 13→19, full articles 10→17; 9 evidence packages changed, 11 unchanged reused. Source department 36 calls, 11m17s; small sample and generous per-story budget, not a production guarantee. Writer over-inference and upstream identity defects remained. See TEST_REGISTRY.

## V45–V49：從核查失敗到證據基礎
核查 Editor 曾過度保守，將具體新聞換成制式文字；改成 Source Fidelity 是為了保護內容而非另寫一次。V44 報告59篇，Essential 10全保留，全文中位數283（前版177），21次局部修正不等於21次正確修正；41/59 Review Notes 也不等於41則有錯。歷史案例：核查把原文中的德國外長 Wadephul 改成其他職稱，當時對話記錄以政府資料確認原文職稱，說明模型過時知識不能凌駕證據。對日期、數字、職稱修正須有可定位的原文支持；無實質問題直接通過；來源相互矛盾時呈現差異。不要將核查過程的無意義備註堆給讀者。來源 F:06654–06659、07164–07249。

V46 extraction 從22/58到35/58正文（37.9%→60.3%），Essential 10全取得；53/64失敗連結是 Google News 未解析，瓶頸是到達原文而非全部是正文 parser。V47 Evidence Gate 令僅憑標題撰寫全文降為0、58/58選題保留，但正文取得仍60.3%，替代來源0。V48 Direct RSS 17/25、Google News 0/20、5/7 feeds 可用、45秒、0 AI calls。V49 Test A Direct RSS 21/25、VnExpress 0/5→5/5、Google News仍0/20、40秒；Inquirer由2/5到1/5，404 feeds沒有樣本不可計入。故以 publisher RSS/直接原文為主、Google News做廣度 discovery；不是完全禁止 Google News，也不應把聚合轉址當作可信原文。來源 F:07970–08034、08540–08572、08878–08915、09146–09190。

## V56 運作順序與界線
確定在 Chief Editor provisional selection 後進行主要 Enrichment；是否需要全面 pre-selection research 留待測試。Initial Evidence Assessment（正文/RSS/標題）→ Internal Discovery（現有 pool）與 External Discovery（新增來源）→ extraction/filtering（Python）→ Hybrid AI Source Researcher（語義相關性、來源質素、資訊缺口、背景需求，按需 batch）→ Evidence Selection（Event、Background、Analysis）→ Evidence Package（來源、時間、文本、類型、驗證）→ Writer/Fidelity。背景不能代替當前事件證據；有長期背景的簡單新聞亦可按理解需求研究。追求搜集廣度、篩選品質，不要求固定來源數、不以採用率判成功。V2 有限背景，V3 獨立 Backstory。來源 F:15000–15223、15185–15210。

## 代表案例與設計取捨
- V56.5：50篇，正文72→78%，3/14不足事件獲補足（21.4%）；36次 API、9m33s，109配對只採4，targeted search 4次，36篇原有充足事件沒有 enhancement。瓶頸是低價值候選消耗資源，不是採用率低本身。YouTube AI 音樂、拉加德職務候選均未獲 targeted search。
- V56.5.1：47篇、36次 API、9m33s，初步 recovery4/16（25%）、63候選配對、22 targeted search、7新增來源、3個充足事件得到 enhancement；原文66→74.5%。猩猩保育案例透過新增來源補足事件細節；前兩個不足案例雖有3/2次搜尋仍不足。兩輪選題不同，不是嚴格受控品質比較。
- V56.5.2：天貝文化候選錯配巴布亞事件、AI加密候選錯配AI治理事件，均獲阻止；同一城市的不同活動及歷史火山資料也不應代替當前事件。正常猩猩與體育爭議補充通過。渡輪服務時間從星期一改星期二被錯誤拒絕：identity不等於details。6/7 selection、6/6 fidelity、8 requests，整體failed。
- V56.5.3：接受同一事件日期/數量更新及官方更正，拒絕另一事件和歷史資料取代。10/10 selection、10/10 review、11 requests、0 validator errors；4重建/6合成、只有5個經writer，不等於正式準確率。
- V56.6：同一組20篇（10 Essential + 5 limited + 5 article-text；若不足以原排序補樣），固定材料後比較有無 Enrichment；11份材料沒變完全重用輸出，9份有變。正文13→19、full10→17、Essential full6→8、全部20選題保留，36 source calls、11m17s。6/7 recovery（85.7%）不可直接比較整期25%（資源密度不同）。OECD例從只有標題到包含報告重點的689字元，數字仍須核實；香港體育爭議例360字元已有具體程序價值，但 writer 混入同一來源無關國安言論，需改善 relevance。

以上新聞名稱僅歷史測試標籤，不是現時新聞事實認證。來源 F:18714–18795、19122–19215、19588–19645、19846–19920、20031–20350。

## 後續 handoff
V57.5 揭露來源本身可能錯誤；源頭可信與忠於來源是兩種驗證。對人物死亡、政府變動、數字歸屬、事件身份或推斷因果的候選先提出具體核實需求，不能把多個轉載當獨立證據。V57.5.1 validity audit 只標記需求；真實核實、資源優先級、feedback loop 未完成。

## Next integration discussion after V57.6.4
Use provisional event/source ownership and review flags; preserve original titles and evaluate actual body evidence. Explicitly separate validity, sufficiency and fidelity. When an original candidate is already mixed, do not trust one matching source excerpt as proof that the entire multi-source unit shares identity. Route supported corrections/independent events to bounded reassessment of affected decisions; keep old provenance, do not reuse stale ranking or composition after material changes. Reuse V56 evidence work. Resource allocation and background research design remain to agree; no new per-event blanket audit or unfounded daily cost claim.

## V57.7 checkpoint (supersedes prior next-discussion status)
See [J012](journal/J012-source-integration.md) and [ADR-014](decisions/ADR-014.md). Reuse V56 principles; concrete event-level handoff, validity, allocation, scoped body review, shadow feedback and context pilots implemented. Importance and specific gaps before optional context; no fixed quantity or forced background. Context never supports core event alone. Analysis attributed, not fact. Three recovery cases unresolved, validity partial; 12 wrapper probes failed, noisy ranking and publisher access remain. Four context tasks all selected existing material, no live none/research_needed or external background search. Shadow split not adopted; exact placement and Writer evidence consumption pending. No claim of semantic verification or daily API efficiency. Continue passive tracking design and later fresh integrated tests.

## Recovered motivation for quality over volume — 2026-12-15
Owner challenged an early negative evaluation of low enrichment adoption: finding few useful new sources is not necessarily failure when existing evidence is already sufficient. Finding many irrelevant candidates and missing worthwhile gaps are distinct problems. Do not maximize adoption rates, source counts or article length. Compare actual information gain, unsupported content, unresolved high-value gaps and resource cost. This is why V56.6 used paired articles and why V58.2 should compare evidence depth on the same cases; fresh and multi-day tests follow. See J005/J014 and RESEARCH_COMPASS, private Conversation 001 P15846–P15875.
