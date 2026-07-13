# create-prd-frd-with-grill

在既有 App「**OpScamBuster（反詐戰警）**」的 **iOS 與 Android 雙平台**程式碼、SRD / Reverse Engineering 文件基礎上，為任意新功能需求快速產出**可直接交付**的規格文件與 OpenSpec 工作流產物。

這套 skill 的核心紀律是 **「先拷問（grill）、再寫作」**：動筆前先像資深 reviewer 一樣逐分支追問設計、把模糊語言收斂成精準詞彙、拿口頭描述去跟程式碼對質，避免 LLM 虛構 API、自創不一致的命名、或編出看似合理卻無法實作的流程。

---

## 本專案內容

| 檔案 | 給哪個方法用 | 說明 |
|------|------|------|
| [`SKILL_create-prd-frd-with-grill.md`](SKILL_create-prd-frd-with-grill.md) | 方式一 | 主流程 Skill 規格 — 定義觸發條件、9 步工作流程、拷問紀律與交付物。以 Project Knowledge 檔案方式載入。 |
| [`ProjectWithGrillInstructions.md`](ProjectWithGrillInstructions.md) | 方式一 | Project Instructions（Grill 版）— 掛在 Project 上的預設行為與守則，指向上面的 Skill。 |
| [`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill) | 方式二 | **打包好的 skill 檔**（實為 zip，內含 `create-prd-frd-with-grill/SKILL.md`，帶 YAML frontmatter 的 `name` / `description`），可直接在 Claude 的 **Add skill** 上傳匯入。內容與方式一的 Skill 一致，並把方式一由 Instructions 提供的預設行為內化到 §0。 |
| `screenshots/` | — | 操作截圖（下文各步驟會標明檔名）。 |

> **兩個方法做的事完全一樣**（同一套 9 步 grill 流程、同一組交付物），差別只在載入方式：方式一把 Instructions + Skill 掛在 Project；方式二把 [`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill) 這個 skill 檔直接加進 Claude。維護時若要改流程內容，需解開此檔改內容再重新打包（見文末「修改與重新打包」）。

### 產出的交付物（雙平台預設）

| 文件 | 份數 | 檔名慣例 |
|------|------|----------|
| **PRD**（產品需求，偏使用者） | 只 1 份（共用） | `PRD_[FeatureName]_YYYY-MM-DD.md` |
| **FRD**（功能規格，偏系統） | 每平台各 1 份 | `FRD_[FeatureName]_iOS.md`、`FRD_[FeatureName]_Android.md` |
| **Open Questions** | 只 1 份（共用，平台標記） | `OpenQuestions_[FeatureName].md` |
| **OpenSpec Clarification** | 只 1 份（共用，平台標記） | `OpenSpecClarification_[FeatureName].md` |

> 使用者未明確指定平台時，預設同時產出 iOS + Android。只有明確說「只要 iOS」「只做 Android」才單做一個平台。

---

## 兩種使用方式

有兩種方式可以使用這套 skill 與 instructions。**建議採用「方式一：Project + Instructions」**，因為它能把 SRD / 逆向文件、Instructions、Skill 綁在同一個 Project 內，團隊成員可以重複使用、每次開新對話都自動套用同一套規則，不需要每次重貼。

---

### ✅ 方式一（推薦）：建立 Project，載入 Instructions 與 Skill

把 Instructions、Skill 與來源文件都掛到一個 Project 上，之後只要在這個 Project 裡開對話，規則就會自動生效——一次設定、長期重複使用。

**設定步驟**（參考截圖 [`screenshots/create-project-to-load-instructions-and-skill.png`](screenshots/create-project-to-load-instructions-and-skill.png)）：

1. 在左側切到 **Chat**，點 **Projects** 建立（或進入）一個 Project，例如「反詐戰警」。
2. 點右側 **Instructions** 區塊的 ✏️（鉛筆）圖示，把 [`ProjectWithGrillInstructions.md`](ProjectWithGrillInstructions.md) 的內容貼進去。
3. 點右側 **Files** 區塊的 **＋**，把以下檔案都上傳到 Project 的 Knowledge：
   - Skill 規格：[`SKILL_create-prd-frd-with-grill.md`](SKILL_create-prd-frd-with-grill.md)、以及 `SKILL_openspec-*.md` 系列（propose / apply-change / archive / explore）。
   - 來源文件：`ios_docs/` 的 `iOS_*.md`、`android_docs/` 的 `ANDROID_*.md`（SRD、Reverse Engineering、Template）。
4. **重點：務必在這個 Project 內的對話框輸入需求**（截圖中標記為第 5 步的紅框），不要另開一般 chat，否則 Instructions 不會套用。
5. 直接用自然語言描述新需求即可，例如：

   > APP 內新增檢舉入口，直接導連至 165 反詐騙系統

   不需要輸入 `/create-prd-frd`——Instructions 已設定「只要收到任何新功能／新需求描述，就自動執行完整流程」。

**優點**：SRD / 逆向文件、Instructions、Skill 集中管理；團隊共用；每次開新對話自動套用；不必重複貼上規則。

---

### 方式二：在 Claude 加入 Skill 套件後，直接在對話中寫需求

若不想建 Project，也可以把本專案的 skill 檔加進 Claude，然後在 Chat / Cowork / Code 的對話框直接叫用。適合一次性、臨時的產出。做的事與方式一完全一樣（同一套 grill 流程、同一組交付物），只是載入格式不同：

- 方式一：把 Skill 當 **Project Knowledge 檔案**（`SKILL_create-prd-frd-with-grill.md`）+ Instructions 一起掛上。
- 方式二：把 [`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill) 這個 **skill 檔**匯入。檔案內是 `create-prd-frd-with-grill/SKILL.md`，帶有 skill 標準需要的 YAML frontmatter（`name: create-prd-frd-with-grill`、`description`），Claude 才能辨識並自動觸發；同時把方式一由 Instructions 提供的預設行為（未指定就預設雙平台、完整一組全產）內化到套件的 §0，所以沒有 Project Instructions 也照樣生效。

**步驟：**

1. **加入並選用 Skill**（參考截圖 [`screenshots/use-skill-step1.png`](screenshots/use-skill-step1.png)）：
   在對話框點 **＋** → **Skills**，若尚未加入先用 **Add skill** 上傳 [`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill)，再從清單選 `create-prd-frd-with-grill`。

2. **輸入需求**（參考截圖 [`screenshots/use-skill-step2.png`](screenshots/use-skill-step2.png)）：
   在對話框以 `/create-prd-frd-with-grill` 開頭，接上功能描述，例如：

   > `/create-prd-frd-with-grill APP 內新增檢舉入口，直接導連至 165 反詐騙系統`

   建議仍搭配一個含 SRD / 逆向文件的 Project（截圖中選用了「反詐 iOS 規格文件」），Skill 才有現況可對齊。

3. **執行與拷問**（參考截圖 [`screenshots/use-skill-step3.png`](screenshots/use-skill-step3.png)）：
   Skill 會依序執行（右側 Progress：探索既有文件 → 建立心智模型 → 收斂設計決策 → 撰寫 PRD → 撰寫 FRD → self-audit → 交付），過程中會**主動拷問**你的需求。例如它會問「導連至 165 反詐騙系統的具體開啟方式為何？」並列出 `SFSafariViewController`、外部 Safari、內嵌 WKWebView、撥打 165 專線等選項——回答後才會往下寫，確保文件能被 RD 直接拿去開發。

**限制**：每次都要記得選 Skill、貼來源文件；規則不會跨對話自動保留。

---

## 兩種方式怎麼選？

| | 方式一：Project + Instructions（推薦） | 方式二：直接叫用 Skill 套件 |
|---|---|---|
| 載入格式 | Instructions + Skill markdown 掛 Project | [`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill) 打包 skill 檔（含 frontmatter）|
| 做的事 | 9 步 grill 流程、同一組交付物 | **完全一樣** |
| 設定成本 | 一次設定 | 每次都要選 Skill |
| 重複使用 | ✅ 開新對話自動套用 | ❌ 每次重來 |
| 團隊共用 | ✅ Project 可分享 | ❌ 個人操作 |
| 來源文件 | 綁在 Project Knowledge | 每次需自備／選 Project |
| 叫用方式 | 直接寫需求 | 需 `/create-prd-frd-with-grill` 前綴 |
| 適合場景 | 長期、團隊、反覆產文件 | 一次性、臨時試用 |

---

## 修改與重新打包 skill 檔（方式二維護用）

[`create-prd-frd-with-grill.skill`](create-prd-frd-with-grill.skill) 實為 zip。要改流程內容時，先解開、改 `SKILL.md`、再重新打包，Claude 上傳的才是最新版：

```bash
# 1. 解開到暫存資料夾
unzip create-prd-frd-with-grill.skill -d _skill_src

# 2. 編輯 _skill_src/create-prd-frd-with-grill/SKILL.md（保留 YAML frontmatter）

# 3. 重新打包回 .skill 檔
rm -f create-prd-frd-with-grill.skill
cd _skill_src
zip -r ../create-prd-frd-with-grill.skill create-prd-frd-with-grill -x '*.DS_Store'
cd ..
rm -rf _skill_src
```

打包後內部結構須維持 `create-prd-frd-with-grill/SKILL.md`（skill 資料夾在壓縮檔根目錄）。同時記得讓此 `SKILL.md` 與方式一的 [`SKILL_create-prd-frd-with-grill.md`](SKILL_create-prd-frd-with-grill.md) 流程內容保持同步。
