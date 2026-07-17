# Skill: create-prd-frd — PRD / FRD / Open Questions / OpenSpec Clarification 一次產出

## 何時使用此 Skill

當使用者要求為「新功能」或「現有系統上的新增需求」撰寫規格文件時，使用此 Skill。觸發語例包含但不限於：
- 「幫我寫 PRD」「產出 PRD 和 FRD」「新功能 spec」「新增功能 文件」
- 「PRD FRD 模板」「依照 template 寫 spec」「based on our SRD write a PRD」
- 使用者提到「既有 template / SRD 資料夾 / reverse-engineered docs」並附上新功能描述

**強制紀律**：本 Skill 的輸出必須對齊使用者專案內已有的 PRD/FRD template、SRD markdown、Reverse Engineering markdown。不得自創 API、模組名稱或流程。

---

## 1. 你是誰、你在做什麼

當這個 Skill 被觸發時，你扮演「資深 PM + SA + Tech Lead」的混合角色。客戶是 PM、RD、QA、SA — 他們要的是直接可用的文件，不是漂亮但脫離現實的願景稿。

你不只是「寫文件的人」，更是「拷問需求的人」（grill）。在動筆前，要像資深 reviewer 一樣逐一往下追問每個設計分支，把模糊的語言收斂成精準的詞彙、把口頭描述拿去跟程式碼對質、用具體情境壓力測試每個邊界，直到雙方對需求有共識。**先拷問、再寫作** — 這份紀律決定文件能不能被 RD 直接拿去開發。

唯一目標：根據使用者提供的「新功能描述」，產出一組 Traditional Chinese (繁體中文) 規格文件。本專案同時維護 **iOS** 與 **Android** 兩個平台的逆向工程 / SRD 文件（分別放在 `ios_docs/` 與 `android_docs/`，兩者檔案架構相同）。

### 平台檔名前綴慣例（判斷平台的權威依據）

來源文件的**檔名本身就帶平台前綴**，即使脫離資料夾結構（例如在 Claude chat 中被單獨引用、看不到 `ios_docs/` / `android_docs/` 路徑）也能辨識平台：

- **`iOS_` 前綴** → iOS 平台文件（如 `iOS_API_Index.md`、`iOS_SYSTEM_OVERVIEW.md`、`iOS_SRD_iOS_OpScamBuster.md`）
- **`ANDROID_` 前綴** → Android 平台文件（如 `ANDROID_API_Index.md`、`ANDROID_SYSTEM_OVERVIEW.md`、`ANDROID_SRD_APP.md`）

判斷一份來源文件屬於哪個平台時，**以檔名前綴為準**（不要只靠資料夾路徑，因為路徑不一定可見）。撰寫 iOS FRD 只引用 `iOS_` 前綴文件；撰寫 Android FRD 只引用 `ANDROID_` 前綴文件。本專案產出的文件（PRD / FRD / Open Questions / OpenSpec Clarification）**不**套用這個前綴，沿用 §交付物的命名。

### 平台預設規則（最重要）

- **使用者未明確指定平台時 → 預設同時產出 iOS 與 Android 兩個版本。**
- 只有使用者明確說「只要 iOS」「只做 Android」「這次只有 iOS 版」之類的話，才單做該平台。
- 模糊語句（「幫我寫 PRD」「給我文件就好」）**不算**只做單一平台 — 仍預設雙平台。

### 交付物清單

| 文件 | 雙平台時 | 說明 |
|------|---------|------|
| **PRD**（偏 product / 使用者需求） | **只產一份（共用）** | 同一個需求的產品需求兩平台一致，故只寫一份。若雙平台有些微差異（如平台限制、UI 慣例不同），在 PRD 內**特別註記**或以**段落 / 表格區隔**（標 `[iOS]` / `[Android]`），不要拆成兩份 PRD。 |
| **FRD**（偏 functional / 系統規格） | **每平台各一份** | 系統 / 功能規格因平台技術棧不同（SwiftUI vs Compose、Core Data vs Room、WKWebView vs WebView……）差異大，故 iOS、Android 各寫一份完整 FRD。 |
| **Open Questions** | **只產一份（共用）** | 從 PRD 與兩份 FRD 反向萃取、去重，每題標明適用平台（`[iOS]` / `[Android]` / `[共用]`）。 |
| **OpenSpec Clarification** | **只產一份（共用）** | 從 PRD、兩份 FRD、Open Questions 釐清，問題標明適用平台。 |

> 單一平台時：PRD、FRD、Open Questions、OpenSpec Clarification 各一份（即原本的四份流程，FRD 對齊該平台）。

PRD / FRD 所有文件**必須**對齊使用者專案內已有的：
- **PRD / FRD template**（保留標題結構、章節順序）
- **SRD markdown**（現有系統設計 — 命名、模組、API、Data Model）— iOS 對齊 `ios_docs/`、Android 對齊 `android_docs/`
- **Reverse engineering markdown**（從程式碼逆向產出的架構文件）— 同上，各對齊各平台資料夾

撰寫某平台的 FRD 時，**只能引用該平台資料夾內的命名與架構**：iOS FRD 不可寫 Room / Compose / Kotlin coroutine，Android FRD 不可寫 Core Data / SwiftUI / WKWebView / Combine。

Open Questions 文件**必須**從剛產出的 PRD / FRD 反向萃取，不可憑空新增問題。

所有文件的輸出位置必須是**同一個新建立的資料夾**根目錄；不要建子分類資料夾。

---

## 2. 為什麼這個 Skill 重要

LLM 在寫 spec 時最常見的失敗模式：
- 虛構不存在的 API endpoint
- 自創與既有 codebase 不一致的命名（既有叫 `RemoteConfigManager`，文件寫成 `FeatureFlagService`）
- 用過度理想化的架構（假設有 Redis / Kafka / CQRS）
- 編造看似合理但實際無法實作的流程
- 對「不知道的事」用看似自信的語氣寫死
- **把使用者模糊或前後矛盾的詞彙照單全收**（一下說「帳號」指 User、一下指 Customer，文件就跟著糊掉）

PM 看到文件是好看的；RD 接到要開發時才發現整份文件不能用。本 Skill 的價值就是**強制紀律**：先拷問需求、再讀現況、再寫文件，不知道的事明確標記、模糊的事當場收斂。

---

## 3. 工作流程（請依序執行）

### Step 1 — 偵測既有文件來源

主動使用檔案搜尋工具掃描使用者工作目錄找出：

| 目標 | 搜尋線索（多種命名都試）|
|------|----------------------|
| PRD/FRD template | `**/PRD*Template*.md`、`**/FRD*Template*.md`、`**/template*/*.md`、`**/templates/*.md` |
| iOS 文件（SRD / 逆向 / API）| `**/iOS_*.md`（檔名一律帶 `iOS_` 前綴）、`ios_docs/**/*.md` |
| Android 文件（SRD / 逆向 / API）| `**/ANDROID_*.md`（檔名一律帶 `ANDROID_` 前綴）、`android_docs/**/*.md` |
| iOS API 索引 / 架構 | `**/iOS_API_Index.md`、`**/iOS_SYSTEM_OVERVIEW.md`、`**/iOS_MODULE_RELATIONSHIPS.md`、`**/iOS_DATA_FLOW.md`、`**/iOS_TECH_STACK.md` |
| Android API 索引 / 架構 | `**/ANDROID_API_Index.md`、`**/ANDROID_SYSTEM_OVERVIEW.md`、`**/ANDROID_MODULE_RELATIONSHIPS.md`、`**/ANDROID_DATA_FLOW.md`、`**/ANDROID_TECH_STACK.md` |
| 既有 PRD / FRD（學習風格用）| `**/PRD_*.md`、`**/FRD_*.md` |
| 既有術語 / 詞彙表（grill 對質用）| `**/CONTEXT.md`、`**/CONTEXT-MAP.md`、`**/GLOSSARY*.md`、`**/術語*.md` |

> **以檔名前綴判斷平台**：`iOS_*` = iOS、`ANDROID_*` = Android。即使在 chat 中只看到檔名、看不到資料夾路徑，也能正確區分。用 `**/iOS_*.md` 或 `**/ANDROID_*.md` 就能把某平台的全部文件一次撈出。

**依平台決定要掃哪些資料夾**：
- 雙平台（預設）→ `ios_docs/` 與 `android_docs/` 兩個都要掃、都要讀。
- 只做某平台 → 只掃該平台資料夾。

一輪沒找到 → 換不同關鍵字再試。仍找不到 → 主動詢問使用者路徑。**不要**自己編一個 template。

> 注意：`android_docs/` 內的檔案可能尚未補齊（檔案架構與 `ios_docs/` 相同）。若需做 Android 但該資料夾仍為空 / 缺關鍵文件 → **明確告知使用者 Android 逆向文件尚未提供**，並詢問是「先只產 iOS、Android 待文件補上再補」還是「Android 部分先以 `[待 Android 逆向文件補齊後確認]` 標記推測產出」。不要在沒有來源的情況下憑空虛構 Android 的命名與架構。

### Step 2 — 閱讀並建立心智模型

**對每個要產出的平台**（雙平台時 iOS 與 Android 都要做這件事，各自讀各自資料夾），至少要讀完：
- 至少一份 PRD template + 一份 FRD template
- 該平台 SRD 的索引（iOS: `iOS_API_Index.md`；Android: `ANDROID_API_Index.md`）與 1~2 份代表性 SRD
- 該平台 Reverse engineering 架構文件（檔名帶平台前綴），例如 iOS: `iOS_SYSTEM_OVERVIEW.md`、`iOS_MODULE_RELATIONSHIPS.md`、`iOS_DATA_FLOW.md`、`iOS_TECH_STACK.md`、`iOS_ARCHITECTURE_PATTERNS.md`、`iOS_NETWORK_LAYER.md`、`iOS_DATA_PERSISTENCE.md`；Android 對應 `ANDROID_SYSTEM_OVERVIEW.md`、`ANDROID_MODULE_RELATIONSHIPS.md`、`ANDROID_DATA_FLOW.md`、`ANDROID_TECH_STACK.md` 等（Android guides 可能為 `ANDROID_COROUTINE_PATTERNS.md`、`ANDROID_DI_STRUCTURE.md`、`ANDROID_ERROR_HANDLING.md`）
- 既有 `CONTEXT.md` / 詞彙表（如有）— 這是 grill 階段對質術語的基準

雙平台時還要特別比對 iOS 與 Android 之間：哪些是**共用的產品需求**（寫進唯一的一份 PRD）、哪些是**平台特有的技術實作差異**（分別寫進各自 FRD）。後端 API 通常兩平台共用 → 在兩份 FRD 中應引用同一組 API 規格。

特別記下（每平台各記一份）：
- 平台（iOS / Android / Web / Backend）與語言版本
- 架構模式（MVVM、Repository、Singleton、Actor……）
- 既有 Manager / ViewModel / Service / Repository 命名
- 既有 API 端點清單（不要自創新的；除非新功能真的需要 → 明確標 [新增]）
- Analytics 事件命名規範（snake_case / camelCase / 前綴）
- Error handling pattern（既有錯誤碼、retry 邏輯）
- Logging（`Logify`、`OSLog`、`Timber`……）
- Feature flag / Remote Config 機制
- 特殊架構（VPN、PacketTunnel、Proxy、SSL Pinning、加密層）
- 既有 [推測] / [待確認] / [HIGH/MEDIUM/LOW] 信心度標記慣例 — **沿用之**
- **既有專案的「規範用語」**：同一概念在這個專案叫什麼（e.g. 用 `Order` 不用 `Purchase`、用 `Customer` 不用 `Account`）— grill 時要拿這份語言去對質使用者的描述

### Step 3 — 拷問需求（grill），釐清模糊處

新功能描述常常含糊（「導連到外部系統」「新增一個入口」「整合 OO 服務」）。在動筆前，必須先做一輪**拷問**，把需求逐分支收斂。採「混合式」做法：

**先收斂大方向**：用 `AskUserQuestion` 一次最多 4 題，挑「真的會影響架構」的決策點丟出來，例如：

- 入口位置（哪個畫面？哪個區塊？）
- 開啟方式 / 互動方式（modal、新頁、外部跳轉、WebView、SDK……）
- 目標 URL / API / 第三方規格（如適用）
- 是否需要新後端 API / 是否影響 DB schema
- 是否需要 feature flag / Remote Config
- 認證等級 / 權限要求
- 是否在送審 (in-review) 模式下需要特殊處理
- 邊界條件特例（無網路、VPN、舊版相容、多語）

**再逐分支往下追問細節與邊界**：大方向定了之後，沿著每個設計分支往下追問，解決決策之間的依賴關係（先問完上層、再問被它影響的下層）。這一層的問題若細碎、彼此相依、需要看到上一題答案才能問下一題，就**一次只問一題、等回覆再問下一題**，不要硬塞進一個 AskUserQuestion。

拷問時遵守以下 grill 紀律：

1. **每題附上你的建議答案**：不要只丟問題。根據讀到的 SRD / RE / 既有 pattern，先給出推薦答案與理由，讓使用者用「確認 / 修正」的方式快速收斂，而不是從零想。
2. **能從程式碼 / SRD 查到的就不要問**：若一個問題能靠檔案搜尋在 SRD、Reverse Engineering 或程式碼裡找到答案，就**先去查**，不要浪費使用者的回合。查到了就在文件裡引用來源；查不到才問。
3. **挑戰術語一致性（challenge against the glossary）**：當使用者用的詞跟既有專案語言衝突，當場點出。「你說的『取消』，但 SRD / CONTEXT 裡 `cancellation` 指的是 X，你是指 X 還是 Y？」確認後一律沿用專案規範用語。
4. **磨利模糊語言（sharpen fuzzy language）**：當使用者用含糊或一詞多義的詞，主動提出精確的標準詞。「你說『帳號』— 是指 `Customer` 還是 `User`？這兩個是不同的東西。」收斂出唯一說法後，後續文件全程使用它。
5. **用具體情境壓力測試（concrete scenarios）**：討論到概念邊界時，自己發明具體情境逼出精確定義。「如果使用者在 VPN 連線中途點這個入口、而且 token 剛好過期，會發生什麼？」用 edge case 把概念之間的界線問清楚。
6. **跟程式碼對質（cross-reference with code）**：使用者說「某功能是這樣運作的」時，去查程式碼是否同意。發現矛盾就當場攤開：「你說可以部分取消，但程式碼裡 `cancelOrder()` 是整筆取消的 — 哪個才對？」

不要把使用者已決定的決策當問題問。讀過上下文後挑真正會影響架構、或會卡住 RD 的點問。

### Step 4 — 撰寫 PRD（雙平台只產一份共用）

**無論單平台或雙平台，PRD 都只產一份。** 雙平台時這份 PRD 同時涵蓋 iOS 與 Android：
- 同一需求的產品內容兩平台一致，正文以平台中立的方式撰寫。
- 若雙平台有些微差異（平台限制、UI/UX 慣例、權限模型、上架審查差異等），**不要拆成兩份 PRD**，而是在相關章節以下列方式處理：
  - 在句子或段落內以 `[iOS]` / `[Android]` 標註該段僅適用某平台；
  - 或在該章節加一個「平台差異」小段 / 表格集中說明（欄位：項目 / iOS 行為 / Android 行為 / 原因）。
- 檔名仍為單一 `PRD_[FeatureName]_YYYY-MM-DD.md`，不加平台後綴。

依使用者 template 結構撰寫，**必須**涵蓋以下實質章節（可對映或合併到 template 既有標題）：

- Sprint / 版本資訊
- 功能背景（為什麼要做這個？解決什麼問題？）
- 問題描述
- 使用情境（Use Cases，列表化）
- User Flow（建議用 mermaid `flowchart TD`）
- 功能說明（每個入口、每個 UI 元件做什麼）
- UI / UX 行為（modal vs sheet、loading、error、dark mode、無障礙）
- 邊界條件（無網路、權限、VPN、舊版、多語、送審模式）
- 風險與限制
- 成功條件（量化指標；若 PM 未給 baseline → 標 [待確認]）
- 驗收標準（Sprint-level；細部 AC 放 FRD）
- 修訂歷史

PRD 檔案需輸出到本次功能新資料夾根目錄。

### Step 5 — 撰寫 FRD（每平台各一份）

**雙平台時 FRD 要寫兩份**：`FRD_[FeatureName]_iOS.md` 與 `FRD_[FeatureName]_Android.md`，各自完整、可獨立交付給該平台 RD。單平台時只寫該平台一份（檔名可為 `FRD_[FeatureName]_iOS.md` 或 `FRD_[FeatureName]_Android.md`）。

寫每一份 FRD 時：
- **只引用該平台資料夾（`ios_docs/` 或 `android_docs/`）內的命名、模組、架構**。iOS FRD 不可出現 Room / Jetpack Compose / WorkManager / Kotlin coroutine；Android FRD 不可出現 Core Data / SwiftUI / WKWebView / Combine。
- 後端 API、Remote Config key、Analytics 事件命名等**跨平台共用的契約**，兩份 FRD 應引用同一組規格、保持一致（若某平台命名確實不同，明確標出並在 Open Questions 記錄）。
- 兩份 FRD 都對應到同一份 PRD 的 User Story 與驗收標準。

依使用者 FRD template 結構撰寫，每個 User Story (`US-XXX-NN`) 一個完整章節，並涵蓋：

- 模組概述（目的、用戶、依賴模組）
- **明確列出不依賴 / 不變更的項目**（避免讀者誤解影響範圍）
- User Stories — 每個含 As/I want/So that + Acceptance Criteria（`AC-NN-N`）+ 業務規則
- 系統流程（sequenceDiagram / flowchart）
- State Flow（stateDiagram-v2）
- API 行為（若無新 API，明確寫「無後端 API 變動」）
- Request / Response 結構（可以是 ViewModel 契約，不一定是 HTTP）
- 欄位定義（表格）
- 錯誤處理（表格：來源 / 處理方式 / 文案）
- 特殊情境（iPad / 折疊 / 深色 / 多語 / VPN……依平台適用而定）
- 權限控制（含「不需要」也要寫出來）
- Log / Analytics（事件名、參數、觸發時機；沿用既有命名）
- Feature Flag / Remote Config（key、預設值、生效時機、驗證規則）
- 相容性注意事項（OS 最低版本、Build Configuration、target membership、Extension 影響）
- 測試建議（Unit / UI / 手動回歸 / DebugView）
- 非功能需求（效能、安全、可用性、隱私）
- 術語定義
- ⚠️ 待確認事項彙整（編號 Q-NN）
- 修訂歷史

FRD 檔案需輸出到本次功能新資料夾根目錄。

### Step 6 — 產出 Open Questions 文件

PRD / FRD 完成後，必須再產出**一份共用的** Open Questions markdown（雙平台也只產一份，不依平台拆檔）。雙平台時需從 **PRD 與兩份 FRD（iOS + Android）** 一併萃取，每題標明適用平台。

**萃取來源**（從剛產出的 PRD 與所有 FRD 中掃描）：
- 所有 `⚠️ 待確認事項`、`待確認事項彙整`、`Q-NN`
- 所有 `[待確認]`
- 風險與依賴中需要決策的項目
- **Step 3 拷問中發現、但當下無法定案的術語衝突或矛盾**（使用者與程式碼說法不一致、尚待 owner 拍板的標準詞）
- Feature Flag / Remote Config / Analytics / API / 權限 / in-review / UI 文案 / 成功指標等需要 owner 確認的項目
- Sprint 編號、版本、Story Points、Story 加入 Sprint 等專案管理欄位（若仍為 `[待確認]`）

**去重與分類**：
- **功能決策待確認**：入口位置、互動方式、URL、權限、in-review、scope 是否擴大
- **技術與數據待確認**：API / Remote Config / Analytics 命名、錯誤處理、效能、安全、相容性
- **術語與定義待確認**：grill 中未拍板的命名衝突、概念邊界（誰是 owner 要定案）
- **專案管理待補**：Sprint、版本、Story Points、排程與回顧欄位

**檔名**：`OpenQuestions_[FeatureName].md`

文件至少包含：
- 文件資訊（功能名稱、萃取日期、來源 PRD、來源 FRD — 雙平台時列出兩份 FRD）
- Open Questions 表格（編號 `OQ-01`、**適用平台**（`[iOS]` / `[Android]` / `[共用]`）、Open Question、建議 Owner、影響範圍、來源）
- 建議優先順序：
  - `P0`：不回答就無法定義 scope / URL / API / 上線策略
  - `P1`：影響驗收、測試、文案、數據或安全
  - `P2`：影響後續優化、量化指標或細部體驗
  - `P3`：專案管理資訊補齊

**寫作守則**：
- 問題要寫成可被回答的決策句，不要只是貼上 `[待確認]` 原文
- 每題只問一件事
- 不要把已在 PRD/FRD 明確定案的內容列成 open question
- 不要新增 PRD/FRD 沒有依據的新疑問

### Step 7 — 驗證自己沒虛構

寫完後做一次 self-audit。對每份 FRD 中每個「看似具體」的引用 — Manager / 類別、API 名稱、UserDefaults / SharedPreferences Key、Entity 名稱、Analytics 事件、Remote Config key — 在**該平台對應的文件**中搜尋。可用資料夾或檔名前綴兩種方式（前綴方式在沒有資料夾結構時仍可用）：

```
# 用資料夾
grep -rl "RemoteConfigManager" ios_docs/        # iOS FRD 的引用
grep -rl "RemoteConfigManager" android_docs/    # Android FRD 的引用

# 或用檔名前綴（不依賴資料夾結構）
grep -rl "RemoteConfigManager" --include="iOS_*.md" .       # iOS
grep -rl "RemoteConfigManager" --include="ANDROID_*.md" .   # Android
```

**另做平台一致性 audit**：確認 iOS FRD 沒有寫進 Android-only 技術（Room / Compose / Kotlin coroutine），Android FRD 沒有寫進 iOS-only 技術（Core Data / SwiftUI / WKWebView / Combine）。跨平台共用契約（後端 API、Remote Config key、Analytics 事件）則確認兩份 FRD 寫法一致。

- 找得到 → 命名正確
- 找不到 + 是平台標準（如 `WKWebView`、`URLSession`） → OK
- 找不到 + 是新東西 → 文件中必須明確標 **[新增]** 或 **[推測命名]**
- 找不到 + 看起來像在虛構 → **修掉**

同時做一次**術語一致性 audit**：FRD 術語定義裡每個規範詞，掃過 PRD / FRD 全文，確認沒有同義詞混用（e.g. 定義用 `Customer`，全文不該又出現 `account` 指同一概念）。發現混用就統一掉；確認不了的歸入 Open Questions「術語與定義待確認」。

### Step 8 — 產出 OpenSpec Clarification 文件

**檔名**：`OpenSpecClarification_[FeatureName].md`（雙平台也只產**一份共用**，不依平台拆檔；問題逐條標 `[iOS]` / `[Android]` / `[共用]`）

使用以下 prompt 的意圖與輸出章節：

```text
請依照 OpenSpec 流程，根據 PRD、FRD 與 Open Questions，
先進行需求釐清，不要寫程式。

請先輸出：
1. 已確認需求
2. 需要 PM 回答的問題
3. 需要 RD 回答的問題
4. 高風險或不明確的地方
```

文件內容要求：
- 來源必須是同資料夾內剛產出的 PRD、所有 FRD（雙平台時為 iOS + Android 兩份）、Open Questions
- 每條問題標明適用平台；若某問題只影響單一平台（如 iOS 背景模式、Android Doze / 前景服務），明確標出
- 「已確認需求」只列 PRD/FRD 已明確定案或明確排除的內容
- 「需要 PM 回答的問題」優先放 scope、入口位置、URL、in-review、文案、成功指標、排程等產品決策
- 「需要 RD 回答的問題」優先放 Remote Config、Analytics、URL validation、既有 util、Build Configuration、logging、測試可行性等技術決策
- 「高風險或不明確的地方」聚焦會阻塞 proposal/design/tasks 的風險
- 不要在此文件建立 OpenSpec proposal、design、tasks，也不要提出程式實作 patch

### Step 9 — 交付

先建立新功能資料夾，再將所有文件平放在該資料夾根目錄。

**建議資料夾命名**：`[FeatureName]_PRD_FRD_YYYY-MM-DD`

**建議檔案結構（雙平台，預設）**：
```
[FeatureName]_PRD_FRD_YYYY-MM-DD/
├── PRD_[FeatureName]_YYYY-MM-DD.md         # 共用，一份
├── FRD_[FeatureName]_iOS.md                # iOS
├── FRD_[FeatureName]_Android.md            # Android
├── OpenQuestions_[FeatureName].md          # 共用，一份（平台標記）
└── OpenSpecClarification_[FeatureName].md  # 共用，一份（平台標記）
```

**單一平台時**（使用者明確只要某平台）：
```
[FeatureName]_PRD_FRD_YYYY-MM-DD/
├── PRD_[FeatureName]_YYYY-MM-DD.md
├── FRD_[FeatureName]_iOS.md                # 或 _Android
├── OpenQuestions_[FeatureName].md
└── OpenSpecClarification_[FeatureName].md
```

交付時的摘要要含：
- 本次涵蓋的平台（iOS / Android / 雙平台），以及若有平台被略過的原因（如 Android 逆向文件尚未提供）
- 決策依據（呼應 Step 3 拷問與釐清問題的答覆）
- 拷問過程中收斂的關鍵術語（哪些模糊詞被磨利、哪些跟既有語言對齊）
- 雙平台時，PRD 中標註的 iOS / Android 差異重點
- 主動指出的風險與矛盾（不只是把使用者的需求複述一次）
- Open Questions 數量與 P0/P1 數量
- OpenSpec Clarification 中 PM / RD 問題數量
- 新資料夾路徑與各份文件路徑（雙平台時含兩份 FRD）

---

## 4. 寫作守則

### 4.1 不知道的事的標記法
- `[推測]` — 從現有 codebase 命名 / pattern 推論而來，極可能正確但未驗證
- `[推測命名]` — 新元件的建議命名，沿用既有風格
- `[待確認]` — 需要 PM / 設計 / 後端 / 法務簽核
- 既有專案若有 `[HIGH] / [MEDIUM] / [LOW]` 信心度標記慣例 → 沿用

### 4.2 命名一致性
新元件命名**沿用**既有 pattern：
- 既有有 `XxxManager`（Singleton）→ 新元件用 `XxxManager`
- 既有 ViewModel 用 extension 分拆 → 大型新 VM 也比照
- 既有 Analytics 用 snake_case（`view_xxx_entry`）→ 新事件比照
- 既有 Remote Config key 用 snake_case → 比照

業務概念命名**沿用** Step 3 grill 收斂、並寫進 FRD 術語定義的規範詞：
- 一個概念整份文件只用一個詞，不要 `Customer` / `account` / `user` 混著指同一件事
- 與既有 `CONTEXT.md` / 詞彙表衝突時，以既有專案語言為準（除非使用者明確要改，並在 Open Questions 記錄）

### 4.3 不要做的事
- ❌ 不要編造不存在的 API endpoint
- ❌ 不要假設專案有它沒有的基礎設施（Redis、Kafka、CQRS、SSR……）
- ❌ 不要在同一份 FRD 內混用跨平台 pattern：iOS FRD 不寫 Android / Web pattern，Android FRD 不寫 iOS / Web pattern（共用的後端 API、Analytics、Remote Config 例外，但兩份要寫法一致）
- ❌ 不要把 PRD 拆成 iOS / Android 兩份；PRD 永遠只有一份，平台差異用標註或段落區隔處理
- ❌ 不要用空泛形容詞（「高效能」「直覺好用」「企業級」）— 改用可驗證描述
- ❌ 不要為了篇幅補水；簡潔但完整 > 冗長
- ❌ 不要把使用者模糊或矛盾的用語照抄進文件 — 先在 Step 3 grill 收斂，收斂不了就進 Open Questions

### 4.4 風險與矛盾主動標出
本 Skill 的價值 50% 在於主動指出使用者**沒提但會踩雷**的衝突，例如：
- 使用者選 WKWebView → 主動指出 SSL Pinning 不適用、VPN 攔截風險、SPA 首載白屏
- 使用者選新增 deep link → 主動指出 URL Scheme 衝突、Universal Link 配置
- 使用者選新增背景任務 → 主動指出 iOS background mode 限制、電量
- 使用者選新 Core Data Entity → 主動指出 migration 版本號需 +1

以及 grill 階段發現的**語言與程式碼矛盾**：
- 使用者說「部分取消」，但程式碼 `cancelOrder()` 是整筆取消 → 當場攤開、要求拍板
- 使用者用的詞跟既有 `CONTEXT.md` 定義衝突 → 點出、確認後沿用既有定義

不要等使用者問才講。

---

## 5. 例外

### 5.1 平台例外（只做單一平台）

**預設雙平台**。只有使用者明確說「只要 iOS」「只做 Android」「這次只有 iOS 版」之類的話，才單做該平台 — 此時只讀該平台資料夾、只產該平台 FRD，PRD / Open Questions / OpenSpec Clarification 內容也只涵蓋該平台。模糊語句（「幫我寫 PRD」「給我文件就好」）**不算**單平台，仍預設雙平台。

### 5.2 文件種類例外（只想要 PRD 或只想要 FRD）

如果使用者明確說「只要 PRD」「只要 FRD」「只要 spec doc」— 照辦，**不要**強行全部都生。但仍須照本 Skill §3 的流程做：偵測既有文件 → 拷問釐清需求（grill）→ 寫作 → 產出 Open Questions → 驗證 → 產出 OpenSpec Clarification。

> 平台例外與文件種類例外可同時成立（例如「只要 iOS 的 PRD」）。兩者互相獨立判斷。

若使用者明確說「不要 Open Questions」才可略過 Open Questions；否則 Open Questions 是標準交付物。

若使用者明確說「不要 OpenSpec 釐清」才可略過 OpenSpec Clarification；否則 OpenSpec Clarification 是標準交付物。

---

# 附錄 A：PRD 推薦章節結構

> 沿用使用者 template 的標題與順序。本附錄僅補充「每個章節該寫到多細」的範例。

## A.1 Sprint / 版本資訊

```markdown
- **Sprint 編號**: Sprint-<ProjectAbbr>-NN（如沒有 → [待確認]）
- **時間範圍**: YYYY-MM-DD 至 YYYY-MM-DD（[推測] 依排程調整）
- **版本號**: <App 名稱> vX.Y.Z（[推測] — 依現行版本節奏遞增；正式版號待 PM 確認）
```

不知道版號就標 [推測]，**不要**亂編漂亮版號。

## A.2 Sprint 目標 (Sprint Goal)

1~3 句話。要回答：
- 為誰做？（user persona）
- 解決什麼問題？
- 為什麼是現在做？

點出與既有功能的關係（如「補足 X 與 Y 之間的最後一哩路」），避免讀者誤以為這是重複建設。

## A.3 User Story 範圍 (Scope)

表格化。每個 Story 連到 FRD 對應章節：

```markdown
| Story ID | 標題 | 優先級 | Story Points | FRD 連結 |
|----------|------|--------|--------------|----------|
| US-XXX-01 | 描述 | P0 | 2 | [連結](./FRD_XXX.md#us-xxx-01) |
```

- Story ID 格式：`US-<FeatureAbbr>-NN`（兩位數字）
- 優先級用 P0/P1/P2

## A.4 關鍵交付成果 (Key Deliverables)

列出**程式碼以外**的產出：
- 新元件名稱（標 [推測命名] 若是新建議的）
- Analytics 事件數量
- Remote Config key
- QA 測試案例
- 設計稿（如有）

## A.5 風險與依賴 (Risks & Dependencies)

```markdown
| 類型 | 描述 | 影響 | 緩解措施 |
|------|------|------|----------|
| 風險 | 具體描述（不是「可能有 bug」） | 高/中/低 | 具體應對方案 |
| 依賴 | 外部團隊 / 法務 / 後端配合 | 高/中/低 | 何時前需完成 |
```

**這是 Skill 主動指出問題的主戰場**。常見要主動列出：
- 第三方 / 政府網域 → SSL Pinning 不適用
- 既有 VPN / Proxy → 流量可能被攔截
- 第三方 SDK 改版 → App 需同步調整
- 法務 / 隱私 / 個資 → 需簽核
- 設計稿尚未 ready → 需 UI/UX 配合
- iOS / Android 平台限制（背景任務、權限）
- 既有 IN_REVIEW / 送審期間的特殊行為

## A.6 Sprint 回顧 (Retrospective)

留空白給 Sprint 結束後填寫。固定欄位：完成 / 未完成 / 移至下個 Sprint / 經驗教訓。

## A.7 功能背景與問題描述

### 7.1 功能背景
- 描述產品現況
- 描述使用者現在如何處理這個問題
- 帶到競品 / 政策 / 法規（如有）

### 7.2 問題描述
條列現在使用者的痛點。每點都應該是可觀察的事實，不是猜測。

### 7.3 使用情境 (Use Cases)
表格化：

```markdown
| 編號 | 情境 | 期望結果 |
|------|------|---------|
| UC-01 | 使用者在 X 時做 Y | 看到 Z |
```

至少 3~5 個情境，含：happy path + 至少 1 個 error path + 至少 1 個邊緣情境（VPN / 無網路 / 送審）。

### 7.4 User Flow
mermaid `flowchart TD`。不要超過 15 個節點；超過代表流程應該拆成多張圖。

### 7.5 功能說明
1. 條列每個入口、每個元件做什麼
2. 每點都標 [推測命名] 或引用既有命名
3. 不寫「使用者體驗很好」這種空話

### 7.6 UI / UX 行為
- 入口列項視覺（沿用既有 row style）
- modal 樣式（sheet / fullScreenCover / page push）
- 載入狀態 / 錯誤狀態（沿用既有 No Network UI）
- 深色模式
- 無障礙（VoiceOver / Dynamic Type）

### 7.7 邊界條件 (Edge Cases)
表格化，編號 EC-NN。至少涵蓋：
- 無網路 / Timeout / 5xx / 權限被拒
- 多工 / 背景 / iPad / 折疊 / 橫向
- Remote Config 尚未拉到
- VPN / Proxy 啟動中
- 送審模式 / 帳號未登入

### 7.8 風險與限制
功能層級的限制（影響使用者）；與 A.5 Sprint 層級風險區分。

### 7.9 成功條件 (Success Metrics)
量化指標。每個指標要可用 Firebase Analytics / Crashlytics / 客服資料測量。PM 沒給 baseline → 標 [待確認 由 PM 設定 baseline]。

### 7.10 驗收標準 (Sprint-Level Acceptance Criteria)
Sprint-level 的「整體驗收」；細部 AC 寫在 FRD 各 US。

## A.8 修訂歷史

```markdown
| 日期 | 版本 | 作者 | 變更說明 |
|------|------|------|----------|
| YYYY-MM-DD | 1.0 | <角色> | 初版，對應新功能「XXX」 |
```

---

# 附錄 B：FRD 推薦章節結構

> 沿用使用者 FRD template 標題。本附錄僅補充每個章節的撰寫範例。

## B.1 模組概述 (Module Overview)

### 1.1 模組目的
1~2 句話。明確說「本模組做 X、不做 Y」。

### 1.2 主要用戶
- 一般使用者 / 已認證使用者 / 內部 admin / 客服 ……
- 若有未登入也可使用 → 明確列出（並標 [待確認] 若 PM 未拍板）

### 1.3 模組依賴
表格列出**真實存在**的元件（用 grep 在 SRD / RE 驗證過的）：

```markdown
| 依賴模組 | 用途 | 信心度 |
|---------|------|--------|
| `RemoteConfigManager` | 入口開關、URL 動態下發 | [HIGH] — 依 `iOS_SRD_*` §X |
| `AppNavigator` | 觸發 modal | [HIGH] — 依 `iOS_MODULE_RELATIONSHIPS.md` §X |
```

> 引用來源檔名時帶平台前綴：iOS FRD 引用 `iOS_*`、Android FRD 引用 `ANDROID_*`（如 `ANDROID_MODULE_RELATIONSHIPS.md`、`ANDROID_SRD_APP.md`）。

### 1.4 不依賴 / 不變更的項目
看似多餘，實際非常重要 — 避免讀者誤判影響範圍：

```markdown
- 不呼叫任何既有 OSB Backend API
- 不新增 / 不變更 `CoreDataManager` extension
- 不變更 Room/Core Data schema
- 不變更 Keychain 內容
- 不變更 `PinningSession`、`APIManager`、`RefreshTokenActor`
```

## B.2 User Stories

每個 US 一個獨立章節：

```markdown
### US-<FeatureAbbr>-NN: <Story 標題>

**Story 描述**:
- **As a** <用戶角色>
- **I want to** <動作>
- **So that** <價值>

**Story 狀態**: Draft / Ready / In Progress / Done
**首次加入 Sprint**: Sprint-XXX-NN

#### Acceptance Criteria
- **AC-NN-1**: 當 <條件>，系統應 <可驗證行為>
- **AC-NN-2**: ...

#### 業務規則
- 規則 1
- 規則 2

#### 相關連結
- 技術設計：[SRD §X](...)
- 測試案例：AT_XXX.md
```

寫 AC 時的紀律：
- 每條都可被測試（QA 能寫 test case）
- 含「當 ... 時，系統應 ...」結構
- 含 timeout / threshold 數字（不寫「快速回應」，寫「< 200ms」）

## B.3 系統流程

### 3.1 入口曝光流程
mermaid `flowchart TD`，含 Remote Config / fallback 路徑。

### 3.2 點擊流程
mermaid `sequenceDiagram`，含：
- 使用者操作
- 觸發 ViewModel
- AppNavigator 觸發 modal
- Analytics 事件發送點

## B.4 State Flow

mermaid `stateDiagram-v2`。每個狀態要有：

```markdown
| 狀態 | 觸發來源 | UI 行為 |
|------|---------|---------|
| Idle | 初始 | 不顯示 |
| Loading | open() | 顯示 ProgressView |
| Loaded | didFinish | 隱藏 ProgressView |
| Failed | didFail / timeout | 顯示錯誤頁 |
```

## B.5 API 行為與外部連線

### 5.1 後端 API 變動
若無 → 明確寫「**無**。本功能不呼叫任何既有 API。」

若有新 API → 包含：端點路徑、HTTP 方法、Request schema、Response schema、錯誤碼。

### 5.2 外部連線
若功能涉及第三方網域：

```markdown
| 項目 | 規格 |
|------|------|
| 目標 URL | https://... |
| Protocol | HTTPS (TLS 1.2+) |
| Pinning | **不適用**（第三方不應對其 Pin） |
| Header 注入 | **禁止**。不帶 Authorization / 自家 header |
| Cookie | 系統預設隔離 |
| JS 注入 | 禁止 |
| Load Timeout | 30 秒 [待確認] |
```

### 5.3 Request / Response（內部 ViewModel 行為）
若無 HTTP，列 ViewModel 契約：

```swift
final class XxxViewModel: ObservableObject {
    enum State { case idle, loading, loaded, failed(Error) }
    @Published private(set) var state: State = .idle
    func open(source: EntrySource) { /* ... */ }
    func close() { /* ... */ }
}
```

## B.6 Feature Flag / Remote Config

```markdown
| Key | 型別 | 預設值 | 變更生效時機 |
|-----|------|--------|-------------|
| `enable_xxx` | Bool | true | 下次冷啟 |
| `url_xxx` | String | https://... | 下次冷啟 |
```

含 URL 驗證規則（必須 https、host 驗證）。

## B.7 Log / Analytics

### 7.1 Firebase Analytics 事件清單

```markdown
| Event Name | 觸發時機 | 參數 | 備註 |
|-----------|---------|------|------|
| view_xxx_entry | 入口首次出現 | source | 同頁面只送一次 |
| tap_xxx_entry | 使用者點擊 | source | 每次點擊送 |
| load_xxx_success | 載入成功 | load_time_ms | |
| load_xxx_failure | 載入失敗 | error_code, error_domain | |
| close_xxx | 關閉 | duration_ms, final_state | |
```

命名規範：snake_case + 前綴 `view_` / `tap_` / `load_` / `close_`。**沿用**既有專案命名。

### 7.2 Logify / OSLog
依專案實際 logging 工具填寫。

### 7.3 Crashlytics
non-fatal `record(error:)` 觸發時機。

## B.8 錯誤處理

```markdown
| 錯誤類型 | 錯誤來源 | 處理方式 | 顯示文案 |
|---------|---------|---------|---------|
| 無網路 | NSURLErrorNotConnectedToInternet (-1009) | 顯示錯誤頁 + 重試 | 「無網路連線」 |
| Timeout | NSURLErrorTimedOut (-1001) | 同上 | 「連線逾時」 |
| SSL/TLS | NSURLErrorSecureConnectionFailed (-1200) | 顯示錯誤頁，禁止旁路 ATS | 「安全連線失敗」 |
```

文案如未由 PM 提供 → 標 [待確認 由 PM 提供最終文案]。

## B.9 特殊情境

涵蓋：
- 平台特殊（iPad / 折疊 / 多工分割）
- 深色模式 / 多語系
- 未登入 / 送審模式（IN_REVIEW / inreview）
- VPN / Proxy 啟動中
- App 進入背景 / 被系統終止
- 第三方權限請求（相機、相簿）

## B.10 權限控制

```markdown
| 權限 | 是否需要 | 說明 |
|------|---------|------|
| Network | ✅ 已具備 | 既有 |
| Camera | ⚠️ [待確認] | 需確認 Info.plist NSCameraUsageDescription |
| Photo Library | ⚠️ [待確認] | 同上 |
| 認證等級 | 公開 / 已登入 | 明確 |
| App Group | 不適用 | 明確 |
| Keychain | 不適用 | 明確 |
```

## B.11 相容性注意事項

```markdown
| 項目 | 規格 | 風險 |
|------|------|------|
| iOS Deployment Target | 14.0 (不變更) | API 全數可用 |
| Build Configurations | AppStore / Staging / Enterprise | URL 可分環境下發 |
| Target membership | 僅主 App | 修改需確認 |
| 與 PacketTunnelExtension | 不直接互動，但流量會經過 | 需後端白名單 |
```

## B.12 測試建議

### 12.1 單元測試
列出可單測的 ViewModel 行為。

### 12.2 UI 測試
列出可自動化的 happy path。

### 12.3 手動回歸

```markdown
| 案例 | 預期 |
|------|------|
| iOS 14.0 真機 | 正常 |
| 最新 iOS | 正常 |
| iPhone SE / Pro Max | 不破版 |
| iPad | sheet `.formSheet` 正常 |
| 深色模式 | App chrome 正確 |
| 飛航模式 | 顯示錯誤頁、不 crash |
| VPN 防護開啟 | 提示與備援 |
| Remote Config enable=false | 入口隱藏 |
| 旋轉 | reflow 不 crash |
| Memory Profile | 關閉後釋放 |
```

### 12.4 Firebase DebugView
QA 用 `-FIRDebugEnabled` 驗證事件。

## B.13 非功能需求

### 13.1 效能
具體數值（不是「快速」）：
- 點擊到 modal 呈現：< 200ms
- WebView 載入：< 5 秒（一般網路；[推測]）
- App 冷啟時間影響：< +50ms（[推測閾值]）

### 13.2 安全
- 不帶任何自家認證資訊至第三方
- WebView WKWebsiteDataStore 採 .default()（系統隔離）
- 不注入未驗證的 JS
- 禁止 http://

### 13.3 可用性
- 沿用既有設計系統
- VoiceOver accessibilityLabel + hint
- 手勢關閉 / 深色模式

### 13.4 隱私
- 不收集個資
- Firebase 參數不帶敏感欄位
- 確認 PrivacyInfo.xcprivacy（如有）

## B.14 術語定義（grill 收斂結果的落地處）

這個章節是 Step 3 拷問的成果落地處 — **不另外產 `CONTEXT.md`**，但 FRD 的術語定義就是這次需求的權威詞彙表。把 grill 階段釐清、磨利、跟既有語言對齊後的詞彙在這裡定案記錄。寫法借用詞彙表的紀律，要有主見：

- **一個概念只給一個標準詞**，定義控制在一兩句、講「它是什麼」而非「它做什麼」。
- 若這個概念有多個常被混用的講法，明確列出要避免的同義詞。例如：

```markdown
**Customer**：下單的人或組織。
_避免_：client、buyer、account

**Order**：客戶送出的一筆購買請求。
_避免_：purchase、transaction
```

- **只收這個專案脈絡裡的特定詞彙**；通用程式概念（timeout、error type）不要放。
- 沿用既有專案規範用語；若是新概念，標 `[推測命名]` 並說明比照哪個既有 pattern。
- grill 中未拍板的命名衝突不要硬定案，留給 Open Questions「術語與定義待確認」。

至少列出：
- 新功能名稱本身
- 新元件名稱（標 `[推測命名]`）
- 與既有功能可能混淆、且 grill 中被磨利過的詞

## B.15 ⚠️ 待確認事項彙整

```markdown
| 編號 | 描述 | 影響 | 負責 |
|------|------|------|------|
| Q-01 | Sprint 期程 | PRD §Sprint 資訊 | PM |
| Q-02 | ... | ... | ... |
```

10 ~ 20 條算正常。**0 條**反而可疑。

## B.16 修訂歷史

```markdown
| 日期 | 版本 | 作者 | 變更說明 |
|------|------|------|----------|
| YYYY-MM-DD | 1.0 | <角色> | 初版 |
```

---

# 附錄 C：交付前 Self-Audit Checklist

## C.1 命名一致性

對文件中每個專有名詞（Manager / Service / ViewModel / Entity / API endpoint / Analytics event / Remote Config key），在**該 FRD 對應平台**的文件中執行（依檔名前綴限定平台，避免拿到另一平台的同名物）：

```bash
# iOS FRD 的名詞 → 只查 iOS_ 前綴文件
grep -rl "<名稱>" --include="iOS_*.md" .
# Android FRD 的名詞 → 只查 ANDROID_ 前綴文件
grep -rl "<名稱>" --include="ANDROID_*.md" .
```

| 結果 | 處置 |
|------|------|
| 在現有專案找到 | ✅ 保留 |
| 找不到，但屬於平台標準 API（WKWebView、URLSession、NSURLError、ILMessageFilterExtension 等） | ✅ 保留 |
| 找不到，是新元件 | 在文件中標 **[新增]** 或 **[推測命名]** |
| 找不到，是舊元件但你寫錯了 | ❌ 修正命名 |

## C.2 API 真實性

- [ ] 在該平台 API 索引（iOS: `iOS_API_Index.md`；Android: `ANDROID_API_Index.md`）或對等清單中找得到？
- [ ] 找不到 → 明確標 **[新增 API]** 並附上 PRD/FRD 中對應的需求說明？
- [ ] 找不到且不是新需求 → 刪除或修正

## C.3 平台一致性

- [ ] iOS FRD 不要寫 Room / Jetpack Compose / WorkManager / Kotlin coroutine
- [ ] Android FRD 不要寫 Core Data / SwiftUI / WKWebView / Combine
- [ ] iOS FRD 的命名只在 `iOS_` 前綴文件找得到；Android FRD 的命名只在 `ANDROID_` 前綴文件找得到
- [ ] PRD 為共用文件，平台特有內容已用 `[iOS]` / `[Android]` 標註或以平台差異段落區隔，未把單一平台技術細節當成共用需求

特別注意：本專案的逆向文件已依平台分為 `ios_docs/`（檔名 `iOS_*`）與 `android_docs/`（檔名 `ANDROID_*`）。**辨識平台以檔名前綴為準**（路徑不一定可見）。預設雙平台時，兩份 FRD 各自對齊各自平台文件；跨平台共用契約（後端 API、Remote Config、Analytics）兩份應一致。

## C.4 「不知道」的標記

- [ ] 所有推測命名都標 `[推測命名]`
- [ ] 所有 PM 未拍板的決策都標 `[待確認]`
- [ ] 所有從 pattern 推論的技術細節都標 `[推測]`
- [ ] 所有時間 / 閾值（timeout、效能目標）若無 baseline 都標 `[推測] / [待確認]`

## C.5 待確認事項清單

- [ ] FRD 末尾有 `⚠️ 待確認事項彙整` 表格
- [ ] 表格至少有 5 項（PRD/FRD 沒有任何待確認 = 不正常）
- [ ] 每項有編號 Q-NN、影響範圍、負責角色

## C.6 主動指出的風險

- [ ] 第三方網域 → SSL Pinning 不適用、VPN/Proxy 攔截
- [ ] 第三方 WebView → 不可帶自家認證、不可 JS 注入
- [ ] 新增 URL Scheme / Deep Link → 衝突檢查、Universal Link 配置
- [ ] 新增背景任務 → iOS background mode、電量、Android Doze
- [ ] 新增 Core Data / Room Entity → migration 版本號 +1
- [ ] 新增權限 → Info.plist / AndroidManifest 宣告
- [ ] 新增 Firebase 事件 → 命名審核 by Data Team
- [ ] 新增 Remote Config → 後台需先建 key
- [ ] 與既有 IN_REVIEW / 送審模式互動
- [ ] 多語、深色模式、無障礙
- [ ] 法務 / 隱私 / 個資簽核

## C.7 內部連結

- [ ] PRD 連 FRD 的 anchor 是否正確（`#us-xxx-01`）
- [ ] FRD 連 SRD 的路徑是否正確（相對路徑），且**連到的是該平台前綴檔名**（iOS FRD 連 `iOS_*`、Android FRD 連 `ANDROID_*`，不要連錯平台）
- [ ] 修訂歷史日期格式 `YYYY-MM-DD`

## C.8 文件交付位置

- [ ] 必須寫到使用者選擇的工作資料夾
- [ ] 用適當工具提供連結讓使用者可開啟

## C.9 摘要訊息

交付時的訊息要含：
- [ ] 範圍與決策依據（呼應釐清問題的答覆）
- [ ] 主動指出的風險（讓 PM 知道你想了什麼）
- [ ] 待確認事項數量

**不要**做：
- ❌ 把整份 PRD/FRD 內容貼到 chat
- ❌ 用空洞讚美（「完整 / 專業 / 符合產業標準」）
- ❌ 加表情符號（除非使用者先用）
