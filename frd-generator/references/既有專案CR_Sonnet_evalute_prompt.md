```
作為一個專業的Presales Consultant / Engineer，請基於我提供的引用資料及上下文，以International Function Point Users Group 
 功能點分析法產出Function Point 跟總工時，參考Executive_Summary_Template.md存成Evaluate.md檔

**引用資料:**
---
[此處引用既有codebase]
---

**上下文:**
---
[此處引用需求文件或貼上您的原始資料，例如會議記錄、訪談文字、功能列表或圖片]
---

**任務:**
1.  Function Point (FP) count and total man-hours. 禁止直接給出最終 FP 總數。請嚴格按照以下 3 個步驟進行推導
   - 步驟 1：盤點資料功能 (Data Functions),請列出所有的 ILF (內部邏輯檔) 與 EIF (外部介面檔)。
     - 規則：忽略單純的 Mapping Table (關聯表) 與 Code Table (靜態下拉選單代碼表)。
     - 輸出格式：表格 (包含：名稱、類型 ILF/EIF、預估 RET 數量、預估 DET 數量、複雜度 Low/Avg/High、FP 點數)。
   - 步驟 2：盤點交易功能 (Transactional Functions)請列出所有的 EI (外部輸入)、EO (外部輸出)、EQ (外部查詢)。
     - 規則：嚴格遵守 Elementary Process (基本流程) 原則。服務於同一前端畫面的連動 API (如：初始化上傳+上傳分片+完成上傳) 必須合併為單一交易，禁止碎裂化計算。
     - 輸出格式：表格 (包含：所屬模組、功能名稱、類型 EI/EO/EQ、引用的 ILF/EIF 數量 (FTR)、預估欄位數 (DET)、複雜度 Low/Avg/High、FP 點數)。
   - 步驟 3：加總與 AI 增效計算,加總步驟 1 與步驟 2 的 Unadjusted Function Points (UFP)。

2.  Scope: Only evaluate the scope within @需求文件_1, @userstory
3.  1 man-day = 8 hours.
4.  簡單 4-6 h/FP，中等 6-8 h/FP，複雜 8-12 h/FP
5.  合併事務：將同一頁面涉及的多支 API 合併為單一業務流程。
6.  排除非功能性 FP：移除如『系統日誌』、『資料庫備份』等不屬於使用者功能的技術性 FP。
7.  存成Evaluate.md
```
