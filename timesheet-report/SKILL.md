---
name: timesheet-report
description: 產生指定日期或日期區間的工時「匯入格式」CSV（entry_date,category_code,...，存到 D:\timesheet，可直接匯入工時系統）。當使用者說「回報工時」「工時回報」「產 7/10 的 timesheet」「補上週工時」「產生 7/1~7/9 的工時」等帶日期或區間的工時需求時使用。從 Outlook 行事曆抓區間內會議（排除已取消），並用寄件備份的 Weekly report 推斷非會議工作、補滿每日 8 小時。注意：「只處理今天、存桌面月檔」的舊流程請用 timesheet skill，不是這個。
---

# 工時回報 CSV（指定日期／區間）

被叫用時，請照以下流程：

## 0. 輸出格式（工時系統「匯入」格式）

- 欄位（第一列為標題列）：`entry_date,category_code,project_name,work_content_name,bu_code,hours,note,task_name`
  - `task_name`＝專案任務，**選填**：填該專案底下的任務名稱；留空即不指定（本流程一律留空，欄位保留）。
- `entry_date`：`YYYY-MM-DD`（`2026/07/02` 斜線格式系統也收，Excel 自動改斜線無妨）。
- `category_code`：`CHANGE`＝直接歸屬(Change)、`RUN`＝直接歸屬(Run)、`INDIRECT`＝間接投入。
- `project_name`：系統中所屬部門（或全域）的專案名稱；`work_content_name`：該分類下的工作內容名稱——兩者合法值見步驟 3、4 對照表，不要自創。
- **INDIRECT 的 note 必填**；CHANGE/RUN 的 note 建議也填，方便日後回顧。
- `hours`：0.5 的倍數（單日單列最大 24），整數不寫小數（寫 `1` 不寫 `1.0`）。
- 欄位內容含逗號時整欄用雙引號包住；檔案 **UTF-8（切勿 Big5）**、最大 1MB。
- 列順序：日期舊到新（同匯入範本 `timesheet_import_template.csv`），同日內依會議時間排。
- 對照參考：`timesheet_2026-07-01_2026-07-09.csv` 這類 11 欄檔是系統**匯出**的報告格式，只拿來學分類，不作為輸出格式。欄位對應：工作分類↔category_code（中文↔代碼如上）、專案↔project_name、專案任務名稱↔task_name、工作內容↔work_content_name、備註↔note、工時↔hours、BU↔bu_code。

## 1. 解析日期

- 支援單日或區間；相對詞先換算成絕對日期（今天、昨天、本週=本週一到今天、上週=上週一~上週五）。
- 只針對平日產列；區間內的週六日預設略過（若那天真有會議，照列並在對話中提醒）。

## 2. 執行 helper 抓資料

```
powershell -ExecutionPolicy Bypass -File "%USERPROFILE%\.claude\skills\timesheet-report\assets\timesheet-helper.ps1" -StartDate 2026-07-06 -EndDate 2026-07-10
```

- 單日就 StartDate、EndDate 給同一天。
- 只處理「今天」時加 `-NoWeeklyReport -ScanMail`（當天不會有涵蓋今天的 weekly report，改掃郵件主旨當線索，見下）。
- 回傳 JSON 含 `error` → 據實回報錯誤，**不要編造資料、不要寫檔**。
- `appointments` 已排除已取消會議；`cancelled_meetings` 是被排除的清單，整理時提一句讓使用者知道。
- `all_day=true` 的整天事件（假日/請假/OOO）不產列，在對話中列出來問使用者。
- `weekly_reports` 是寄件備份中主旨符合 weekly 樣式的信（抓取窗＝區間前 4 天到區間後 7 天），內文為累積式狀態報告，供步驟 4 推斷非會議工作。預設樣式涵蓋課內常見主旨（開頭比對、大小寫不拘、空白/底線互通）：`Weekly report`、`ToDoList_weekly`、`Week_Todolist`、`todo list`、`Portal Todolist`；其他樣式可用 `-WeeklySubjectPattern` 傳自訂 regex。
- `-ScanMail`：加掃「收件匣＋寄件備份」的郵件**主旨**（抓取窗＝區間前 `-MailBeforeDays` 天（預設 3）到區間迄日；只抓主旨與寄/收件人，不含內文），回傳 `inbox_mails`／`sent_mails`，供步驟 4 在 weekly report 未涵蓋的日子推斷工作。區間模式先正常跑，若 `weekly_reports` 沒涵蓋部分日子，再補跑一次加 `-ScanMail`。

## 3. 會議 → 工時列

一場會議產一列，不合併同類；hours = `duration_min` 換算小時後以 **0.5 為單位無條件進位**（75 分→1.5、105 分→2）。note 填會議主旨（可適度濃縮）。

**MyVideo 拆兩個專案（2026-07-15 定義，適用步驟 3 與步驟 4）**：PM 提出的產品需求（短劇、MyVideo TV、舊小網TV綁定、event直播、交易流程…）→ project `MyVideo`、BU `新科技事業-MyVideo`；**非 PM 提出、屬內部技術優化** → project `MyVideo-Enhancement`、BU `電信本業`（例：Portal 容器化／SpringBoot 改寫、API 安全機制、WhiteSource／Tomcat 高風險修正、舊小網下線轉導／SSO、憑證更換自動化）。**RUN 一律掛 `MyVideo`**——上版、報修/客訴、問題排查即使內容源自優化工作（如 Tomcat 升級正式作業上版）也掛 `MyVideo`／`新科技事業-MyVideo`。

| 會議特徵（主旨） | category_code | project_name | work_content_name | bu_code |
|---|---|---|---|---|
| stand up / 課會 / 部會 / 處會 / 部門會議 / 部門技術會議 / PT週會 / code review / SDD / all-hands / 績效評核 | INDIRECT | 會議(處/部/課會..) | 請詳述於備註 | Back Office-ITG |
| 機器人專案相關（robot / 津日 / 麥克風 / 收音 / 聲學 / speaker），note 前綴「機器人專案-」 | CHANGE | 機器人專案 | 專案會議 | 電信本業 |
| ExaCC 平台導入等 Oracle/DB 平台專案會議 | CHANGE | Oracle資料庫授權減量專案 | 專案會議 | 電信本業 |
| 攻城精英（菁英）修煉、其簡報/回饋 | INDIRECT | 全員溝通會/攻城精英修煉 | 請詳述於備註 | Back Office-ITG |
| Java CoE / CoE 分享會 / AI協作 | INDIRECT | CoE/FA/AI協作 | 請詳述於備註 | Back Office-ITG |
| 面試（如「Java 全端工程師 面試 - OOO (CoE)」，2026-07-16 確認） | INDIRECT | CoE/FA/AI協作 | 請詳述於備註 | Back Office-ITG |
| 數據競賽 / Jamie有約 / 工作社團 / 黑客節 等創新活動 | INDIRECT | 創新科技活動 (Jamie有約、工作社團、創新挑戰日、黑客節、數據競賽、海外參訪、克卜勒小組、TeamBuilding...等) | 請詳述於備註 | Back Office-ITG |
| 短劇 / MyVideo TV / 舊小網TV綁定 / event直播 等 PM 產品需求會議 | CHANGE | MyVideo | 需求討論（固定例會如 BR週會、專案例會用「專案會議」） | 新科技事業-MyVideo |
| Portal 容器化 / SpringBoot 改寫 / API 安全機制 / 憑證更換自動化 等內部優化主題會議 | CHANGE | MyVideo-Enhancement | 需求討論 | 電信本業 |

- **TPM Sync Meeting 不單獨產列**：時數（0.5）併入同日「MyVideo BR週會」列（BR週會 +0.5）。使用者 2026/6/10、6/24 兩次皆如此調整。
- **時間重疊的會議**：分開列、各算完整長度，一併計入當日 8 小時內（不因重疊扣時數、不需提醒使用者調整）。
- **新出現、無法判斷歸類的會議**：照主旨猜一個最接近的，在對話中標「⚠ 歸類待確認」；使用者確認後把新規則**補進上表**（編輯本 SKILL.md）。

## 4. 非會議工時（補到每日 8 小時）

每日目標總工時 = **8**；剩餘 = 8 − 當日會議時數合計。

- **請假**：使用者告知請假時（例「6/3 請假下午 4 小時」），該日目標 = 8 − 請假時數；**落在請假時段內的會議不計、不產列**（在對話中列出被排除的會議讓使用者核對即可）；請假本身不產列（走 HR 系統，timesheet 只填實際工作時數）。
- **教育訓練不算 timesheet**：訓練課程（行事曆主旨含「課程」「訓練」等）不產列；**全天訓練日整天不產列**，該日其他會議也視為未參加不計（在對話中列出讓使用者核對）。半天訓練則該日目標 = 8 − 訓練時數。

- **過去日期**：從 `weekly_reports` 內文的「進行中／已完成」項目推斷該日實際在做的工作，把剩餘時數分配成 1~4 列（單列 0.5~3.5 小時）。常見對應：

| Weekly report 內容特徵 | category_code | project_name | work_content_name | bu_code |
|---|---|---|---|---|
| 內部優化 coding（SpringBoot 改寫、容器化開發、API 安全機制、WhiteSource/Tomcat 高風險修正與測試、舊小網下線轉導） | CHANGE | MyVideo-Enhancement | 系統開發(PG) | 電信本業 |
| PM 產品需求 coding（短劇、MyVideo TV、舊小網TV綁定套版…） | CHANGE | MyVideo | 系統開發(PG) | 新科技事業-MyVideo |
| 上版/更版/正式作業及驗證（高風險修正上版、Tomcat 升級正式作業、憑證更換上版…） | RUN | MyVideo | 程式上版(含Sanity Test) | 新科技事業-MyVideo |
| SIT/UAT 測試執行、配合測試 | CHANGE | 依拆分原則（MyVideo TV 等產品→MyVideo；API 安全機制等優化→MyVideo-Enhancement） | 系統整合測試(SIT&UAT)，含測試案例撰寫 | 隨 project |
| 需求討論／問題釐清（短劇需求・時程・規格、SIT 問題釐清→MyVideo；容器化・憑證自動化等優化主題→MyVideo-Enhancement） | CHANGE | 依拆分原則 | 需求討論 | 隨 project |
| 客訴 / 報修 / log 排查 / 問題處理 | RUN | MyVideo | 報修/客訴/問題處理 | 新科技事業-MyVideo |
| TPM 代理 / PM 事務 | CHANGE | MyVideo | 專案與產品管理(PM) | 新科技事業-MyVideo |
| 架構規劃 / 系統設計 / 技術評估（容器化規劃、SSO 設計調整等，多屬內部優化） | CHANGE | MyVideo-Enhancement | 系統分析設計(SA&SD) | 電信本業 |
| AI 協作 skill／內部 AI 工具開發優化 | INDIRECT | CoE/FA/AI協作 | 請詳述於備註 | Back Office-ITG |

  推斷產生的列，在對話中註明依據（哪封 Weekly report 的哪個項目），讓使用者能快速核對修改。
- **SIT 的區分**：實際「執行/配合測試」用「系統整合測試(SIT&UAT)，含測試案例撰寫」（名稱中的「，」是全形逗號、屬名稱一部分，不需 CSV 雙引號）；「問題釐清/討論」維持「需求討論」。
- **同日多筆上版作業可合併成一列**（RUN/程式上版），備註用全形逗號「，」串接（例 2026-06-23「Googlehome高風險項目修正上版，Nginx高風險更新googlehome/banner上版作業」）。
- **備註風格**：精簡、去掉括號內細節補充（使用者會刪掉如「(UED figma)」「devType」「第二輪」等字樣），設計/開發階段用語照實（設計類寫「設計調整」配 SA&SD）。
- **今天（或 weekly report 未涵蓋的日子）**：第一次寫檔**只寫會議列**（會議是行事曆上的事實）。寫檔後**先問使用者「今天要填幾小時？」**——預設 8，有請假/半天訓練等就會少於 8；確認目標後剩餘 = 目標 − 會議時數合計。接著用 `-ScanMail` 回傳的 `inbox_mails`／`sent_mails`（近三天郵件主旨）在**對話中提出補滿剩餘時數的「建議列」**——附歸類、建議時數、依據（哪封信的主旨），**不可未經確認直接寫進 CSV**（郵件只是線索，不代表本人實際投入）。寄件備份是本人發出的信，通常比收件匣更能代表本人投入，兩者都看。使用者確認或修改建議後，用步驟 5 的補登流程把確認的列加進該日期的檔。
- 某平日**完全沒會議也推不出工作**（可能請假）：不硬補 8 小時，把該日列出來問使用者。

## 5. 對話輸出與寫檔

- 對話中用 code block 給完整 CSV（含標題列），附**每日小計與總計**；哪天 ≠ 8 小時要標示。
- 檔案**固定**存 `D:\timesheet\`；資料夾不存在就先自動建立（不用問使用者）：

```
powershell -NoProfile -Command "New-Item -ItemType Directory -Force D:\timesheet | Out-Null"
```

- 檔名：區間 `timesheet_<start>_<end>.csv`、單日 `timesheet_<date>.csv`。
- **同日期重跑要覆蓋不重複**：目標檔已存在時先 Read，移除與本次日期重複的列（比對第一欄 entry_date），其餘保留，合併後整檔寫回。
- **補登/修改既有日期**：使用者後續要補某天的工作或改時數時（例「今天下午還有做短劇需求 2 小時」），先找該日期的既有檔——優先單日檔 `timesheet_<date>.csv`，沒有再找檔名區間涵蓋該日期的檔——Read 後只動該日期的列（新增或取代，比對 entry_date），其他列原樣保留，整檔寫回並重做 BOM 轉換。找不到任何既有檔就視為第一次產出。
- Write 完後把檔案轉成 **UTF-8 with BOM**（Excel 的「CSV UTF-8」即帶 BOM，系統接受；重點是**不可**存成 Big5）：

```
powershell -NoProfile -Command "$p='D:\timesheet\<檔名>.csv'; $c=[System.IO.File]::ReadAllText($p,[System.Text.Encoding]::UTF8); [System.IO.File]::WriteAllText($p,$c,(New-Object System.Text.UTF8Encoding $true))"
```

- 存完在對話中告知完整路徑。
- **使用者要求合併**多個檔／多個日期時：讀入全部列，同日期以較新產出（或使用者指定）為準，日期舊到新排序，輸出成一個區間檔（檔名用合併後的起迄日），並附總計。

## 注意

- 產出定位是**草稿**：使用者確認過會自行手動微調實際時數，時數照規則算即可（會議照行事曆長度、進位規則），不必為了精確度反覆追問。
- 只讀 Outlook（行事曆、寄件備份），不要寄信、不要修改 Outlook 內容。
- 規則有異動（新專案、新會議歸類、新工作內容對應）時，直接更新本檔的對照表，讓規則長在 skill 裡。
