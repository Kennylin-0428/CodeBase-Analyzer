---
name: codebase-analyzer
description: 分析陌生或舊有程式庫，建立可重複使用的程式碼地圖，涵蓋架構、模組、進入點、API、資料儲存、外部整合、相依關係、呼叫鏈與變更影響。當 Codex 需要快速接手程式庫、說明專案結構、追蹤端點、類別、方法、事件或排程工作、評估修改的影響範圍，或建立與更新 `.ai/PROJECT.md`、`.ai/ARCHITECTURE.md`、`.ai/API_MAP.md`、`.ai/DATABASE.md`、`.ai/MODULES.md`、`.ai/DEPENDENCIES.md` 時使用。支援包含 Java/Spring Boot、JavaScript/TypeScript、React、Vue 與 Python 的混合型程式庫。
---

# 程式庫分析器

先建立有來源證據的程式庫地圖，再把地圖作為索引進行精準分析。將產生的地圖視為衍生文件，不要當成唯一事實來源。

## 選擇操作

- **分析整個專案／`/analyze`**：盤點程式庫，建立或更新所有適用的 `.ai/` 文件。
- **分析 API／`/analyze-api <route>`**：從傳輸層進入點開始，追蹤指定路由經過的業務邏輯、持久化操作與外部呼叫。
- **分析類別／`/analyze-class <symbol>`**：說明指定符號的職責、協作者、狀態、呼叫者與測試。
- **追蹤流程／`/trace <symbol-or-event>`**：跨越模組邊界追蹤方法、訊息、排程工作、CLI 指令或事件。
- **分析影響／`/find-impact <symbol-or-file>`**：找出變更可能影響的直接與間接使用者、契約、資料、設定、測試及部署範圍。
- **產生架構／`/architecture`**：建立或更新系統層級的元件與資料流視圖。
- **新人導讀／`/onboard`**：根據程式庫地圖產生精簡的閱讀路徑與開發者入門說明。
- **白話解釋／`/explain [target]`**：根據程式庫證據，以白話說明指定程式碼。

可以使用相同意思的自然語言；斜線指令只是方便記憶，不是必要語法。

## 安全地進行分析

1. 找到程式庫根目錄，並在分析或寫入前讀取所有適用的 `AGENTS.md`。
2. 檢查現有的 `.ai/` 地圖。將它們作為線索重複利用，但必須以目前的原始碼與設定重新驗證。
3. 先以低成本方式盤點，再開啟大量檔案：
   - 優先使用 `rg --files` 與精準的 `rg` 搜尋。
   - 可執行 `scripts/scan_repository.py <root>`，取得具確定性且有上限的 JSON 盤點結果。
   - 排除自動產生、第三方、快取、建置、版本控制及大量二進位內容的目錄。
4. 先讀取套件清單與設定，再閱讀實作細節。辨識語言、框架、模組、可執行進入點、執行拓樸、資料儲存、訊息佇列與外部服務。
5. 追蹤具代表性的垂直流程。沿著宣告與參照雙向追查；不可只依名稱推測呼叫關係。
6. 找出測試、Migration、Schema、API 規格、部署檔案與環境設定，用來確認或推翻推導出的設計。
7. 以程式庫相對路徑的 `path:line` 記錄證據。將不確定性標記為 **已確認**、**推定** 或 **未知**。
8. 除非使用者另外要求實作變更，分析期間不要修改應用程式原始碼。
9. 寫入 `.ai/` 前保留有價值的人工內容並檢查差異。只建立有程式庫證據支持的文件。

只讀取與目前框架相關的 [references/framework-patterns.md](references/framework-patterns.md)。建立 `.ai/` 文件或正式分析報告前，讀取 [references/output-contracts.md](references/output-contracts.md)。

## 追蹤指定目標

如果目標有歧義，先列出完全符合的候選項目。接著視情況依序追蹤：

1. 觸發來源：路由、Consumer、Scheduler、CLI、UI 事件或公開方法。
2. 輸入契約：Request Model、事件 Schema、參數、認證與驗證。
3. 流程協調：Controller／Handler、Service、Use Case、Hook、Middleware 或 Interceptor。
4. 領域邏輯：判斷、狀態轉換、錯誤、重試與 Transaction 邊界。
5. 副作用：資料庫、Cache、檔案系統、Queue、網路 Client、Analytics 或通知。
6. 輸出契約：Response、事件、持久化狀態、UI 狀態與可觀察的失敗。
7. 驗證方式：Unit、Integration、Contract 與 End-to-End 測試。

每一個節點都要回報符號與 `path:line`。證據中斷時就停止，不可捏造後續連結。

## 分析變更影響

從兩個方向建立影響分析結果：

- 直接參照與呼叫者。
- 實作、Override、Dependency Injection 綁定、Reflection 與 Plugin 註冊。
- 公開契約：API Schema、DTO、事件、資料庫 Schema、設定鍵與共用型別。
- 執行範圍：Job、Queue、Cache、Feature Flag、權限、啟動流程、Migration 與部署。
- 編碼預期行為的測試與 Fixture。
- 程式庫內有文件記錄的跨模組或跨服務使用者。

將結果分成 **確定會變更**、**可能會變更** 與 **尚未驗證的外部影響**。區分編譯期耦合與執行期或資料耦合。提出聚焦的驗證建議；當 Dynamic Dispatch、Reflection、Generated Code 或外部使用者限制可見性時，不可宣稱分析完整。

## 維持地圖可維護性

- 保持摘要精簡，以來源連結取代複製程式碼。
- Git 可用時，記錄分析的 Commit SHA 與產生時間。
- 只有在能明顯釐清元件或流程時才使用 Mermaid，並附上文字說明。
- 當來源不再支持舊結論時，移除過期的產生內容。
- 聚焦型請求優先進行局部更新，但也要更新受影響的交叉連結。
- 最後列出待確認問題與分析盲點。

## 驗證結果

完成前：

1. 針對每項重要結論重新執行關鍵搜尋。
2. 確認引用的路徑與行號確實存在。
3. 確認每個發現的進入點、模組、API 群組、資料庫與外部整合至少出現在一份地圖中，否則要明確標示為不在分析範圍。
4. 檢查產生的差異，確認沒有意外修改原始碼。
5. 摘要說明已完成的地圖、尚未確定的內容，以及下一個最有價值的調查項目。
