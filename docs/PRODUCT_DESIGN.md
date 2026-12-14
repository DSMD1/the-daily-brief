# Product Design
Status: accepted direction; V2 frontend not fully integrated.

## Reading journey
首頁採 Magazine 風格，Essential 10 作首屏重點（Carousel 方向）；Recommended Reading 及 Worth Knowing 精選，其他值得發布的新聞由 Category Pages 提供。保留流式閱讀體驗，不把首頁變成所有分類的長列表。精選參考量 10 / 約5–8 / 約3–5，後兩者是彈性參考，非發布配額。沒有足夠好內容不硬填。點進文章後返回原瀏覽位置，支援手機及桌面、Light/Dark、日期歷史、閱讀進度及已讀概念。

## Categories
Topics: Trending（包括娛樂、運動、文化）、Business & Economy、Tech & AI；Regions: International、Hong Kong、United States、China、Southeast Asia。台灣不設獨立 tab，重要事件仍可被報道。Multi-tag：同一篇可在不同分類出現，完整 Edition 不重複。Category Review 尚未完成；不要把早期每類五篇構想當現行發布上限。

## Article experience
每篇盡量有相關 thumbnail，圖片比例、來源及真實內容待整合測試。Summary 讓讀者快速理解；Why it matters 提供有根據的意義與影響；Full Story 需要真正新增資訊，而非把摘要擴寫；必要背景融入文章，What to Watch 視資訊價值及證據使用，不強迫填滿欄位。原始來源可查閱。閱讀深度因證據而異。

## Catch-up
While You Were Away: 幾天沒讀仍可補回重大事件；不能將沒有新進展但尚未閱讀的重要新聞直接視作無用。The Backstory、Discover、Storyline 須保留構想，V2/V3 範圍見 ROADMAP。天氣、股市等首頁輔助模組屬較低優先構想，未確認實作。

## Public explanations (accepted 2026-12-12)
低調 Footer About 入口；一般讀者 Editorial Handbook，技術讀者 Under the Hood。用 GitHub Markdown 作內容來源，按 audience 篩選；清楚標明現行版本與實驗架構。V2 frontend integration 時實作，不在本次修改網站。詳見 PUBLIC_TRANSPARENCY。

## 早期產品設計及其演變（歷史／現行區分）
- 起點是每天約 5–10 分鐘掌握國際及本地重要消息，而非無限滾動的即時新聞 App。原先提出 ChatGPT 自動簡報、RSS Reader、獨立 Dashboard；選獨立站點是為了自訂體驗、歷史版次及自動更新。早期 Next.js/Supabase/Vercel 與付費 API 方案被零成本約束取代；不是現行架構。
- 最初 15 則、Top 3、固定權重或地區比例等屬早期探索；後來使用 Essential 10、分類瀏覽及 edition-first，不能把舊配額重新套入。2026-11-27 對話最初提出台灣獨立分類，後由使用者明確改為東南亞與美國，台灣重要事件仍可納入國際。
- Multi-tag 是同一文章的多入口，不是複製新聞；Trending 可以含娛樂、運動及文化，不因為非政治題材而自動降級。優先以新聞價值決定首頁，分類順序與重要性排名是不同問題。
- V2 前端定稿基礎為 Design Preview 10 + Image Integration V5。Design Preview 06 是較早里程碑，並非最後圖片規格。未來整合需取得實際 HTML/JSON，不可僅憑截圖重寫。
- 既有預覽採 Essential 圖片 3:2、卡片全寬，優先保留面部/內容；Recommended 主圖 16:9、桌面最高 270px，次圖 3:2、144px；Worth Knowing / Keep Exploring 縮圖 3:2、144px；文章圖按原比例，最高 340px。手機獨立尺寸；這是歷史定稿預覽參數，非不可調整的憲章。使用者接受 V2 先定下來，避免上線前無限微調。
- 圖片策略曾先採授權圖片（包括 Wikimedia Commons），後探索原文圖片及完整視覺備援。圖片存在不等於可合法重用；需確認授權、相關性、來源及標註現場/參考圖。不能生成虛構新聞現場圖片。35/47 候選圖片（74.5%）只代表找到候選，不代表可刊登。

來源：F:00000–00420（起點與零成本）；F:01290–01410（分類與閱讀需求）；F:05090–05230（閱讀層次）；F:05445–05480（文章與圖片）；F:06301–06362（定稿）。

## 文章閱讀層次與寫作契約
首頁 Summary 快速告知發生甚麼；In a Nutshell 提供核心資訊；The Full Story 整合多來源值得知道的事實與自然脈絡；Why It Matters 清楚解釋影響、重要性及必要背景；What to Watch 在有真實資訊價值時提供具體後續。讀者已點入文章，不應再替他刪除大部分細節。Completeness over brevity；優化的是閱讀成本，而不是資訊本身。不用固定字數，不用填充無意義段落，不逐段重製媒體全文。短而具體可勝過長而空泛。

歷史測試：20 則文章 Full Story 中位數 254 字元、最長445、正文取得8/20，揭示三個限制：每事件最多一份成功正文、每來源上限5,000字元、Prompt 仍以摘要為主。這是當時程式現況，不是 V58 寫作限制。長度參考範圍曾提出簡單事件200–400、一般400–800、重要科技商業600–1,200、重大國際800–1,500、複雜專題可更長；後來確認不以長度作硬性 KPI。來源 F:05104–05184、05445–05463。

## Recovered design motivation — 2026-12-15 (no new UI commitment)
Owner's concern with the early homepage was that scanning a vertical Essential 10 list felt like finishing a checklist and provided no reason to explore. The accepted aim is quick catch-up with optional deep reading, and discovery/curiosity through a natural magazine journey rather than maximizing session length. Three natural modes (quick scan, category exploration, deep reading) need not be separate settings; time ranges discussed were illustrative. Preserve editorially curated home and broader complete edition, meaningful follow-on navigation, visual rhythm and return position. This supplements J001/J002; verify actual approved preview files before frontend integration. Source private Conversation 001 P02734–P02749, P03352–P03385, P28011–P28039 (new P namespace).
