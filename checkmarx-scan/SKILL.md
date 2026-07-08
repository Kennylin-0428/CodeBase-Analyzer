---
name: checkmarx-scan
description: Use when user asks to run Checkmarx scan, SAST scan, 靜態掃描, 程式碼安全掃描, or 黑掃 for SmarterHome projects (web/job/event/backend/article)
---

# Checkmarx SAST 掃描

## Overview

對 SmarterHome 系列專案（每專案有標準 + OWASP 兩個 Checkmarx project）執行完整 SAST 掃描流程：壓縮原始碼 → 上傳 zip → 觸發 scan → 等掃描完成 → 下載 PDF 報告。

序列執行所有選中的 project_id，失敗的單一專案會被跳過，不中止整批；最終 summary 一次列出。

## 路徑參數

使用前先在下表填入你環境的實際位置；執行下方指令時以該值代入 `{參數}`（與 `{today_str}`、`{target_dir}` 同為文件層佔位）。值須為絕對路徑（會直接傳給 MCP tool，`~` 不會展開）。

| 參數 | 說明 |
|------|------|
| `{CR_DIR}` | CR 資料夾根目錄（報告目標快速選項來源） |
| `{COMPRESS_SRC}` | 原始碼壓縮腳本 compress_src.py 的完整路徑 |
| `{ZIP_OUT_DIR}` | compress_src.py 的 zip 輸出根目錄 |
| `{CODESCAN_MCP_DIR}` | codescan-mcp repo 位置（含 `.venv`） |
| `{POLL_DIR}` | poll_scan.py / poll_report.py 所在目錄（本 skill 安裝位置，通常為 `~/.claude/skills/checkmarx-scan`） |

## 可選專案與對照

| 簡稱 | zip 檔名 | 標準專案 (id) | OWASP 專案 (id) |
|------|---------|--------------|----------------|
| sh-web | smarterhome-web-src.zip | SmarterHome-web (21701) | SmarterHome-web-OWASP (21702) |
| sh-job | smarterhome-job-src.zip | SmarterHome-job (21948) | SmarterHome-job-OWASP (21949) |
| sh-event | smarterhome-event-src.zip | SmarterHome-event (21408) | SmarterHome-event-OWASP (21494) |
| sh-backend | smarterhome-backend-src.zip | SmarterHome-backend (21651) | SmarterHome-backend-OWASP (21652) |
| sh-article | smarterhome-article-src.zip | SmarterHome-article (21926) | SmarterHome-article-OWASP (21927) |

## 任務檢查清單

進入此 skill 時，**必須先用 TaskCreate 建立以下任務**。每步開始前 `in_progress`、完成後 `completed`。

| # | 任務 | 依賴 |
|---|------|------|
| 1 | 詢問掃描專案（multiSelect）與報告目標資料夾 | — |
| 2 | 跑 compress_src.py 產出今天日期 zip | 1 |
| 3 | 對選中專案的 standard + OWASP project_id pre-flight（zip 存在、sourceType==local） | 1 |
| 4 | 序列執行：upload → create_scan → 背景 poll_scan.py | 2,3 |
| 5 | 對 Finished 的 scan：create_report → poll_report.py → download_report | 4 |
| 6 | 印出 summary（success / pre_flight_skipped / scan_failed / report_failed） | 5 |

## 流程

### 1. 詢問掃描專案與報告目標資料夾

用 AskUserQuestion 兩問：

- **掃描專案**：`multiSelect: true`，選項從上方對照表第一欄取（sh-web / sh-job / sh-event / sh-backend / sh-article）
- **報告目標資料夾**：列 `{CR_DIR}` 下最近的 CR 資料夾作為快速選項，加上「其他（自行輸入路徑）」。
  - 若選自行輸入，再以 AskUserQuestion 追問完整絕對路徑（free-form）並驗證該路徑存在；不存在則重問。

把使用者選的簡稱清單存為 `selected_projects`（list of str），目標資料夾存為 `target_dir`。

### 2. 壓縮原始碼

無條件對所有 5 個 SmarterHome 專案做壓縮（成本低、確保 zip 是最新版）：

```bash
python "{COMPRESS_SRC}"
```

驗證輸出含「[輸出目錄] ...\codescan\checkmarx\YYYYMMDD」。記下今天日期 `YYYYMMDD = today_str`。

zip 路徑模板：`{ZIP_OUT_DIR}/{today_str}/{對照表的 zip 檔名}`

### 3. Pre-flight 驗證

對每個 `selected_projects` 簡稱：

1. **檢查 zip 是否存在**：拼出 zip 路徑，`ls` 驗證。
   - 不存在 → 對應的 standard + OWASP 兩個 project_id 都加入 `pre_flight_skipped`（理由 `zip 缺失`）。**跳過該簡稱**。
2. **驗證 sourceType**：對 standard + OWASP 兩個 project_id 各呼叫一次 `mcp__codescan-mcp__checkmarx_get_project`，要求回傳含 `sourceType: local`。
   - 非 local（含 `?` 未知）→ 該 project_id 加入 `pre_flight_skipped`（理由 `sourceType={value}`）。
   - `local` → 該 project_id 加入待掃清單 `to_scan`（list of `{project_id, name, zip_path}`）。

### 4. 序列執行 scan

對 `to_scan` 中每個項目（**逐一**，不要平行）：

1. `mcp__codescan-mcp__checkmarx_upload_zip(project_id, zip_path)` — 預期回 `上傳成功 (status=204)`。
2. `mcp__codescan-mcp__checkmarx_create_scan(project_id)` — 取得 `scan_id`。
3. **背景啟動 poll_scan.py**：

```bash
cd "{CODESCAN_MCP_DIR}" && source .venv/Scripts/activate && python "{POLL_DIR}/poll_scan.py" <scan_id>
```

用 `Bash run_in_background=true` 啟動，等待 task notification。

收到通知後（poll_scan 在 queue 釋放時會再用 `checkmarx_get_scan` 確認真正終止狀態，exit 0 才代表真的 Finished）：
- exit code = 0 → 進入第 5 步（記下 `scan_id` 進 `to_report`）
- exit code = 1 → Failed / Canceled / Deleted，確定失敗 → 加入 `scan_failed`
- exit code = 3 → poll_scan 連續 3 次連不到 Cx（網路/DNS 中斷等）而放棄；掃描本身可能仍在跑 → 加入 `scan_failed`，並備註可稍後用 `checkmarx_get_scan` 複查、必要時重跑該 project
- 其他非 0（如 usage error）→ 加入 `scan_failed`（含 project_id、scan_id、exit code）

> **注意**：必須等該專案的 poll 結束才開始下一個專案的 upload；不要同時開兩個 poll。

### 5. 報告產生與下載

對 `to_report` 中每個 `(project_id, name, scan_id)`：

1. `mcp__codescan-mcp__checkmarx_create_report(scan_id, "PDF")` — 取得 `report_id`。
2. **前景 poll_report.py**：

```bash
cd "{CODESCAN_MCP_DIR}" && source .venv/Scripts/activate && python "{POLL_DIR}/poll_report.py" <report_id>
```

- exit code = 0 → 繼續下載
- exit code != 0 → 加入 `report_failed`，跳過下載

3. `mcp__codescan-mcp__checkmarx_download_report(report_id, save_path)`：
   - `save_path = "{target_dir}/{name}-checkmarx.pdf"`（`name` 取自 Checkmarx 上的精確專案名，例如 `SmarterHome-web` 或 `SmarterHome-web-OWASP`）

### 6. 印 Summary

最後用 markdown table 印四桶結果：

| 桶 | 內容 |
|---|---|
| `success` | project_id、name、報告路徑 |
| `pre_flight_skipped` | project_id、name、原因 |
| `scan_failed` | project_id、name、scan_id、exit code |
| `report_failed` | project_id、name、scan_id、report_id 或 timeout |

若四桶皆空（使用者沒選任何專案）也要明確說明。

## Common Mistakes

| 錯誤 | 解決 |
|------|------|
| 同時跑多個 poll_scan.py | 序列執行：等前一個 task notification 後再啟動下一個 |
| compress 跑完忘了等 zip 才開始 pre-flight | compress 是同步的，跑完才下一步即可 |
| OWASP 專案漏掃 | 每個簡稱要展開為 standard + OWASP 兩個 project_id |
| 報告路徑用錯名 | 檔名前綴用 Checkmarx 精確名（含 `-OWASP` 後綴），不要用簡稱 |
| poll_scan 非 0 exit 仍嘗試下載報告 | 只有 exit 0（poll_scan 已用 get_scan 確認 Finished）才進入第 5 步；1=非 Finished 終止、3=連續 3 次連不到 Cx 放棄 |

## 資源限制

- 5 個專案全選 = 10 個 scan，依 web 個案約 15 分鐘推估，總時間 2.5–3 小時
- poll_scan 不限制合法排隊時間（Cx 佇列壅塞時排隊可能 >1 小時，實測曾達約 80 分鐘），只在「連續 3 次連不到 Cx」時放棄（exit 3），避免網路中斷時整夜空轉
- 中間沒有斷點續跑；中斷後重跑整批（Cx 端冪等，不破壞資料）
