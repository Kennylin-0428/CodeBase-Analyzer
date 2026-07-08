---
name: checkmarx-fix
description: Use when fixing Checkmarx Critical/High SAST findings for SmarterHome projects (web/job/event/backend/article), 修弱掃漏洞, 修 SAST finding, 修 Checkmarx 漏洞
---

# Checkmarx Critical/High 弱點修復流程

## Overview

針對 SmarterHome 系列 Checkmarx scan 中標 **Critical 或 High** 的 finding，從 develop 開分支、套修法、上傳重掃、驗證，直到 active Critical+High = 0。每筆 finding 嘗試上限 3 次；超過標「難以修復」交人工處理。

修復順序：**Critical 優先**，再處理 High。修法 pattern 不分嚴重度，皆查知識庫 [[checkmarx-fix-sanitizer-patterns]]。

**修法 pattern 與 Checkmarx sanitizer 認可規則** 全部寫在知識庫 [[checkmarx-fix-sanitizer-patterns]]，本 skill 只記流程。

## 路徑參數

使用前先在下表填入你環境的實際位置；執行下方指令時以該值代入 `{參數}`。值須為絕對路徑（會直接傳給 MCP tool，`~` 不會展開）。

| 參數 | 說明 |
|------|------|
| `{COMPRESS_SRC}` | 原始碼壓縮腳本 compress_src.py 的完整路徑 |
| `{ZIP_OUT_DIR}` | compress_src.py 的 zip 輸出根目錄 |
| `{CODESCAN_MCP_DIR}` | codescan-mcp repo 位置（含 `.venv`） |
| `{POLL_DIR}` | 共用 checkmarx-scan skill 的 poll_scan.py / poll_report.py 所在目錄（通常為 `~/.claude/skills/checkmarx-scan`） |

## 任務檢查清單

進入此 skill 時用 TaskCreate 建立。每步開始前 `in_progress`、完成後 `completed`：

| # | 任務 | 依賴 |
|---|------|------|
| 1 | 取得 baseline scan_id（`checkmarx_list_scans last=1` 或使用者提供） | — |
| 2 | 從 develop 開 fix branch（`fix/checkmarx-{scan_id}`） | 1 |
| 3 | create XML report → download → `parse_xml_report` 對 Critical 與 High 各呼叫一次、合併 | 1 |
| 4 | 讀 code 盤點每筆 finding 的 source/sink；遇歧義先問使用者 | 3 |
| 5 | 對每筆 finding 套修法（Critical 優先，查 [[checkmarx-fix-sanitizer-patterns]]） | 4 |
| 6 | mvn compile 驗證 + commit | 5 |
| 7 | `compress_src.py` + `upload_zip` + `create_scan` + 背景 `poll_scan.py` | 6 |
| 8 | download 新 XML + 對 Critical 與 High 分別 parse + 比對 baseline（過濾 state=0/2/3） | 7 |
| 9 | 對仍 flag 的 finding：retry（每筆最多 3 次，回到 5） | 8 |
| 10 | 產 fix-summary 表、留檔 XML、難以修復清單（若有） | 9 |
| 11 | 把本輪結果寫進 [[checkmarx-fix-sanitizer-patterns]] 結果追蹤；若有新 pattern 或難以修復案例，更新對應段落 | 10 |

## 流程

### 1. 取 baseline scan_id

```python
mcp__codescan-mcp__checkmarx_list_scans(project_id=<id>, last=1, scan_status="Finished")
```

`project_id` 對照 [[checkmarx-scan]] 的專案表（sh-web=21701、sh-job=21948、sh-event=21408、sh-backend=21651、sh-article=21926）。OWASP 專案修法相同但 query 不同，視需要選 standard 或 OWASP project_id。

### 2. 開 fix branch

```bash
cd <project> && git fetch origin develop && git checkout -b fix/checkmarx-<scan_id> origin/develop
```

### 3. 取 baseline finding

```python
mcp__codescan-mcp__checkmarx_create_report(scan_id, "XML")
mcp__codescan-mcp__checkmarx_get_report_status(report_id)  # 等 Created
mcp__codescan-mcp__checkmarx_download_report(report_id, "<project>/docs/codescan/<project>_checkmarx_<scan_id>.xml")
# Critical 與 High 各呼叫一次再合併（parse_xml_report 一次只接受單一 severity）
critical = mcp__codescan-mcp__checkmarx_parse_xml_report(xml_path, severity="Critical")
high = mcp__codescan-mcp__checkmarx_parse_xml_report(xml_path, severity="High")
baseline = critical + high  # Critical 在前，方便優先處理
```

過濾 `state in (0, 2, 3)` 的 finding 才是 active baseline。`get_scan_statistics` 的「嚴重」/「高」欄位若不顯示 Critical 表示這個 instance 預設沒啟用 Critical 等級，仍呼叫一次保險（沒 finding 就空陣列）。

### 4. 盤點 finding

對每筆 finding：
- Read source/sink 檔案上下文（前後 ±20 行）
- 看 `pathNodes` 路徑是否經過 VO 中介、conditional branch
- **歧義處理**：若是 Reflected XSS 對應欄位的 DB 內容格式不確定（純文字 vs HTML），**必須先問使用者**，不要自行假設

### 5. 套修法

**修復順序：Critical 先全部處理完，再進 High**（避免 Critical 找到的修法波及 High 重複動）。

依 CWE 套對應 pattern，全部見 [[checkmarx-fix-sanitizer-patterns]]：
- CWE-22 / CWE-36 Path Traversal
- CWE-918 SSRF（直接流 vs 跨 VO 流分流）
- CWE-79 Reflected XSS（純文字 vs HTML 分流）

### 6. 編譯驗證 + commit

```bash
mvn compile  # 只驗 syntax，不代表 Checkmarx 認可 sanitization
git add <files>
git commit -m "Fix: Checkmarx 弱掃修正 (scan <baseline_scan_id> - N 筆 Critical/M 筆 High)"
```

每輪 retry 一個 commit，message 註明第幾輪。

### 7. 重掃

```bash
python "{COMPRESS_SRC}"
```

```python
mcp__codescan-mcp__checkmarx_upload_zip(<project_id>, "{ZIP_OUT_DIR}/<YYYYMMDD>/<project>-src.zip")
mcp__codescan-mcp__checkmarx_create_scan(<project_id>, comment="fix/checkmarx-<scan_id>-high - 第 N 輪")
```

背景輪詢（5/10/20/40 分鐘退避，共用 checkmarx-scan skill 的 poll script）：

```bash
cd "{CODESCAN_MCP_DIR}" && source .venv/Scripts/activate && python "{POLL_DIR}/poll_scan.py" <new_scan_id>
```

用 `Bash run_in_background=true` 啟動，等待 task notification。

### 8. 比對 baseline

收到 poll 結束通知後：
1. `checkmarx_create_report XML` → `download_report`
2. `parse_xml_report severity="Critical"` 與 `severity="High"` 各跑一次合併
3. 過濾 `state in (0, 2, 3)` 取 active finding
4. 與 baseline finding 比對：
   - 不在新清單 → 已修復
   - 仍在 → 進入 retry

`get_scan_statistics` 會排除 state=1/4，數字可能比 XML parser 少；以 **XML parser + state 過濾** 為準。

### 9. Retry（每筆 ≤ 3 次）

對仍 flag 的 finding 回到第 5 步。**每次只改一個 hypothesis**，方便歸因哪個變化有效。

第 3 次仍未過 → 標「難以修復」：
- 寫 `<project>/docs/codescan/<scan_id>-difficult.md`，列出該 finding 的 sourceflow + 嘗試過方法 + 建議人工處理方向
- 不阻塞其他 finding 的進度

### 10. 產出

- **fix-summary 表格**（在使用者回覆內或寫成 markdown）：所有 baseline finding 的處理方式 + 嘗試次數 + 最終 state
- **XML 留檔**：每次 scan 一份在 `<project>/docs/codescan/`
- **branch + commits**：`fix/checkmarx-<baseline_scan_id>`，每輪一個 commit
- **難以修復清單**（若有）

### 11. 紀錄到 Knowledge Base

直接 Edit `~/.claude/knowledge-base/entries/checkmarx-fix-sanitizer-patterns.md`：

1. **更新 frontmatter `updated`** 為今天日期
2. **「結果追蹤」段加一筆**：
   ```
   - YYYY-MM-DD <project> scan <baseline_scan_id>：N 筆 Critical / M 筆 High，X 輪內全清（branch `fix/checkmarx-<baseline_scan_id>`）
   ```
   若有「難以修復」案例，補一句說明無法消除的 finding 數與類型
3. **若本輪發現新 pattern**（既有 KB 沒涵蓋的修法、Checkmarx 認可規則例外）：
   - 在「Sanitizer 認可規則」表或對應 CWE 段落補一行
   - 在「根因」段補一條（若是新的 taint analyzer 行為）
   - **重大新規則**：跑 [[knowledge-base]] 寫入流程兩段確認，避免直接污染條目
4. **若新 project 首次驗證**：更新「結果追蹤」第 2 行的「pattern 已驗證適用範圍」清單

不需要 commit 知識庫（個人 vault），但可選擇性同步 auto memory 的 `kb-ref-*.md` 描述如果有大改。

## Common Mistakes

| 錯誤 | 解決 |
|------|------|
| 修法直覺寫，沒查 [[checkmarx-fix-sanitizer-patterns]] | 先查再動手；自定 sanitizer 通常不被認 |
| 一次嘗試多個變化 | 一次只改一個 hypothesis，方便歸因 |
| `mvn compile` 通過就以為修好 | compile 只驗 syntax，必須重掃才知道 Checkmarx 是否認可 |
| 比對 baseline 用 statistics 數字 | 改用 XML parser + state=0/2/3 過濾 |
| Reflected XSS 直接改 escapeXml=true 沒問 DB 內容 | HTML 內容會破 UI；必須先問使用者 |
| 修完一輪所有 finding 等下一輪重掃才動下一筆 | 同一輪修完所有 finding 再一次重掃，省 scan 次數 |
| 同時跑多個 poll_scan.py | 序列執行，等前一個 task notification 後再啟動下一個 |

## 工具

- `mcp__codescan-mcp__checkmarx_list_scans` 取 baseline
- `mcp__codescan-mcp__checkmarx_create_report` / `get_report_status` / `download_report`
- `mcp__codescan-mcp__checkmarx_parse_xml_report(severity, full_path)`
- `mcp__codescan-mcp__checkmarx_upload_zip` / `create_scan`
- `mcp__codescan-mcp__checkmarx_get_scan_statistics`（參考用，比對請以 XML 為準）
- `python {COMPRESS_SRC}`
- `{POLL_DIR}/poll_scan.py` / `poll_report.py`（共用）
