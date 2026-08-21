# 🛡️ 軟體系統威脅建模檢核表 (Software Threat Modeling Checklist)

> **適用階段：** 系統設計 (System Design) / 架構審查 (Architecture Review)
> **適用對象：** 一般 Web/Mobile App、API 服務、後端系統
> **參考標準：** OWASP Top 10 & STRIDE Framework

---

## 🏗️ 第一部分：架構與邊界 (Architecture & Boundaries)
*在討論 STRIDE 之前，請對照資料流圖 (DFD) 確認以下基礎架構。*



- [ ] **A1. 外部實體 (External Entities):** 是否識別出所有會與系統互動的角色？(一般使用者、管理員、第三方支付 API、外部排程系統)。
- [ ] **A2. 資料流向 (Data Flows):** 是否畫出了 HTTP Request/Response、資料庫查詢、檔案上傳/下載的路徑？
- [ ] **A3. 信任邊界 (Trust Boundaries):** 是否清楚標示出「不可信區域 (網際網路/瀏覽器)」與「可信區域 (後端伺服器/內網)」的分界線？
- [ ] **A4. 資料儲存 (Data Stores):** 是否列出所有資料落地點？(SQL DB, Redis Cache, S3 Bucket, Log Files)。

---

## 🕵️ 第二部分：STRIDE 威脅分析
*針對圖上的每一個元件與資料流，逐一詢問以下攻擊發生的可能性。*

### 1. S (Spoofing) - 偽造與假冒 (身分認證 Authentication)
*駭客：「我可以假裝成別人嗎？」*

- [ ] **S1. 身分冒用:** 攻擊者能否暴力破解密碼？(是否有密碼複雜度要求、鎖定機制？)
- [ ] **S2. Session 劫持:** JWT 或 Session ID 是否透過安全的方式 (HTTPS Only, Secure Cookie) 傳輸？是否容易被 XSS 竊取？
- [ ] **S3. 偽造來源:** 我們的 API 是否信任任何來源的呼叫？(是否有檢查 Referer, CORS, 或 API Key？)

### 2. T (Tampering) - 竄改 (完整性 Integrity)
*駭客：「我可以偷偷修改資料嗎？」*

- [ ] **T1. 參數竄改:** 攻擊者修改 URL 參數 (如 `price=100` 改 `price=0`)，後端是否有再次驗證？
- [ ] **T2. 注入攻擊 (Injection):** 輸入框是否防範了 SQL Injection (使用參數化查詢) 或 XSS (輸出編碼)？
- [ ] **T3. 封包重放 (Replay Attack):** 攻擊者攔截並重送「轉帳請求」，系統會執行兩次嗎？(是否有 Nonce 或 Idempotency Key 機制？)
- [ ] **T4. 依賴套件竄改:** 我們引用的 Third-party Library 是否有已知漏洞？(是否有做 SCA 掃描？)

### 3. R (Repudiation) - 抵賴 (不可否認性 Non-Repudiation)
*駭客：「你可以證明這是我做的嗎？」*

- [ ] **R1. 稽核日誌 (Audit Logs):** 關鍵操作（刪除資料、權限變更、登入失敗）是否有留下記錄？
- [ ] **R2. 日誌保護:** 攻擊者（或內鬼）是否有權限刪除或修改 Log 檔案？
- [ ] **R3. 交易簽章:** 對於高風險交易，是否有數位簽章或不可否認的存證機制？

### 4. I (Information Disclosure) - 資訊洩漏 (機密性 Confidentiality)
*駭客：「我可以看到不該看的東西嗎？」*

- [ ] **I1. 傳輸加密:** 所有敏感資料（密碼、個資、Token）在傳輸中是否全程使用 TLS/HTTPS？
- [ ] **I2. 靜態加密:** 資料庫中的敏感欄位（身分證、信用卡號）是否已加密儲存？
- [ ] **I3. 錯誤訊息:** 當系統報錯 (500 Error) 時，是否會洩漏 Stack Trace、資料庫結構或程式碼路徑？
- [ ] **I4. 過度撈取 (Over-fetching):** API 是否回傳了前端不需要的敏感欄位 (如密碼 Hash、內部 ID)？

### 5. D (Denial of Service) - 阻斷服務 (可用性 Availability)
*駭客：「我可以讓系統當機嗎？」*

- [ ] **D1. 流量限制 (Rate Limiting):** API 是否有針對單一 IP 或 User 設定請求上限？(防止暴力刷頻)。
- [ ] **D2. 資源耗盡:** 攻擊者上傳 10GB 的超大檔案或超長字串，是否會塞爆記憶體或硬碟？
- [ ] **D3. 慢速攻擊:** 系統是否有設定合理的 Timeout，防止連線被長時間佔用 (Slowloris 攻擊)？

### 6. E (Elevation of Privilege) - 權限提升 (授權 Authorization)
*駭客：「我可以變成管理員嗎？」*

- [ ] **E1. IDOR (越權存取):** 一般使用者把 URL 的 `id=123` 改成 `id=1`，是否能看到別人的資料？(水平越權)
- [ ] **E2. 角色控管 (RBAC):** 是否有檢查「誰」在執行這個 API？(防止一般使用者呼叫管理員 API - 垂直越權)。
- [ ] **E3. 預設帳號:** 系統部署後，是否移除了預設的 Admin 帳號或測試帳號？

---

## 📝 第三部分：行動方案 (Action Plan)
*針對上述勾選「無防護」的項目，擬定對策。*

> **人工研判**（真偽把關，reviewer 確認）：待修復／待確認／可能誤判(false positive／by-design)／風險接受。
> **處置方式**（研判為待修復後怎麼修）：修復／緩解／移轉／接受。

| 發現的威脅 (ID) | 風險等級 (H/M/L) | 人工研判 | 研判理由 | 處置方式 | 評級理由 | 預計緩解措施 (Mitigation) | 備註 | 負責人 | Jira Ticket |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| *範例: I3* | *Medium* | *待修復* | *確認無全域 handler* | *修復* | *錯誤回應洩漏 × 中* | *設定 Global Exception Handler，統一回傳制式錯誤訊息* | *低優先* | *Backend Lead* | *TICKET-001* |
| *範例: D2* | *Low* | *可能誤判* | *查無上傳端點，本次不適用* | *接受* | *無上傳端點 × 低* | *補 maxUploadSize 為縱深防禦* | *非阻斷* | *DevTeam* | *TICKET-002* |
| *範例: E1* | *High* | *待修復* | *IDOR 實證可水平越權* | *修復* | *水平越權 × 高* | *在 GetOrderById API 加入 CurrentUser 檢查邏輯* | *優先* | *DevTeam* | *TICKET-003* |
