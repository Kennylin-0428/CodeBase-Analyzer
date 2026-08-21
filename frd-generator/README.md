# frd-generator — FRD 工時評估產生器

依一份 **PRD** 產生 **FRD 工時評估文件**：用 IFPUG 功能點分析（FP）推導規模與總工時，輸出符合 `Executive_Summary_Template` 的 One-Page Estimate（含 FPA 推導明細）。

> 自包含 skill：方法論與範本打包於 `references/`，不依賴任何專案路徑。
> SKILL.md 給 Claude 看（流程／方法論／護欄）；本 README 給人看（怎麼用）。

## 怎麼用

後面用**一句白話**描述就好，不需要記旗標。skill 會自己認出三件事（PRD 是哪份 / 全新或既有 / 存到哪），並先回述一句給你確認。

- **Claude Code**：對話裡直接講會自動觸發；或用 `/frd-generator <白話描述>` 明確觸發。
- **聊天 App（claude.ai）**：沒有 `/指令`，直接在對話裡描述即可（由 description 自動觸發）。

範例：
```
幫我評估這份 PRD 的工時，既有專案改版
這個需求算一下 FP、產生 FRD
/frd-generator docs/…/PRD_xxx.md     ← 只丟路徑也行，性質會互動問你
```

從白話裡認參數：

| 參數 | 怎麼講都行 | 沒講的話 |
|------|-----------|----------|
| **哪份 PRD** | 檔名／路徑、功能或資料夾名、或直接貼需求內容 | 對不到唯一檔就列候選讓你挑 |
| **全新 or 既有** | 「全新／新專案」→ 新；「既有／CR／改版／加功能」→ 既有 | 沒講就互動詢問 |
| **存到哪** | 「存到 X」「檔名叫 Y」「放同資料夾」 | 預設：PRD 同資料夾、`FRD_工時評估_<功能簡名>_<當日日期>.md`（落檔前會先確認） |

## 兩種模式差異

| | 全新專案 (New) | 既有專案 CR (Enhancement) |
|---|---|---|
| 評估範圍 | 完整系統（PRD 全部功能） | 僅需求文件／User Story 內的增量 |
| 需要 codebase | 否 | **是**（建立 As-Is 現況，附錄 B 逐項 `檔案路徑:行號` 佐證；聊天 App 環境請貼上程式片段） |
| 對應方法 | `references/全新專案_Sonnet_evalute_prompt.md` | `references/既有專案CR_Sonnet_evalute_prompt.md` |

## 輸出內容

One-Page Estimate（核心結論 / 關鍵數據 / 範疇紅線 / 假設與風險）
＋ 附錄 A：FPA 計算明細（IFPUG 三步驟）
＋（既有 CR）附錄 B：既有程式碼佐證。

## 注意事項

- FP 判定、複雜度、工時是報價／排 Sprint 依據，skill 會強制走品質驗證協議並標注出處。
- 需求面決策（估算目的＝完整規模 vs 剩餘工時、範疇邊界等）會標 `⚠️ 待確認`，不代你拍板。
- 工時僅含 SD/PG/IT，不含 PM/SA、UI/UX、VAPT 修補、效能壓測。
- **環境差異**：既有專案的 As-Is 佐證在 Claude Code 可直接讀 repo；在聊天 App（雲端沙箱）需自行貼上程式，否則工時以上限估。
