---
name: whitesource-scan
description: Use when user asks to run code scan, WhiteSource scan, Mend scan, vulnerability scan, or 弱掃 for SmarterHome projects
---

# WhiteSource 弱掃

## Overview

透過 **codescan-mcp** 執行 WhiteSource (Mend) SCA 弱掃並產生風險報告。

> **備料職責分工（重要）**：mvn 重建與解壓 WAR 由本 skill 負責（屬專案/環境相關判斷）；`whitesource_scan` 只對 `scan.txt` 指定的掃描資料夾跑 Unified Agent，**不會自己 build/解壓**——若略過備料步驟，會掃到空目錄。

流程為三階段：
1. **備料（本 skill）**：對每個專案 `mvn clean package -DskipTests` 重建 → 解壓 WAR 使內容落在 scan.txt 的掃描資料夾。
2. `whitesource_scan`：對備妥的掃描資料夾跑 Unified Agent 上傳 inventory。
3. `whitesource_report`：呼叫 Mend `getProjectRiskReport` 取 PDF 並蓋時間戳。

proxy 由工具內部自動處理（不需手動 unset）。

> 前置需求：codescan-mcp 已在 `~/.claude.json` 註冊、`MEND_USER_KEY` 等環境變數已設、本機有 JDK 與 Maven，且 codescan-mcp 的 `config.yaml` 中 `whitesource.workDir` 指向含 `scan.txt`/`token.txt`/`scan-config`/`wss-unified-agent.jar` 的資料夾。

## 路徑參數

使用前先在下表填入你環境的實際位置；執行下方指令時以該值代入 `{參數}`。值須為絕對路徑。

| 參數 | 說明 |
|------|------|
| `{CR_DIR}` | CR 資料夾根目錄（報告目標快速選項來源） |
| `{WS_WORK_DIR}` | whitesource workDir，**必須等於** codescan-mcp `config.yaml` 的 `whitesource.workDir` |

## 可選專案

| 代號 | 說明 |
|------|------|
| sh-web | SmarterHome Web |
| sh-job | SmarterHome Job |
| sh-event | SmarterHome Event |
| sh-bk | SmarterHome Backend |
| sh-article | SmarterHome Article |

> 需確認可掃專案的即時清單時，呼叫 `mcp__codescan-mcp__whitesource_list_projects()`（讀 scan.txt）。

## 任務檢查清單

進入此 skill 時，**必須先使用 TaskCreate 建立以下所有任務**。每個任務開始前標記 `in_progress`，完成後標記 `completed`。

| # | 任務 | 依賴 |
|---|------|------|
| 1 | 向使用者確認掃描專案與報告目標資料夾 | — |
| 2 | 備料：對每個專案 mvn 重建 + 解壓 WAR 到掃描資料夾 | 1 |
| 3 | 呼叫 whitesource_scan 上傳 inventory | 2 |
| 4 | 呼叫 whitesource_report 產生風險報告 | 3 |
| 5 | 移動 PDF 報告到目標資料夾 | 4 |
| 6 | 清理 whitesource 資料夾中的掃描報告與解壓暫存 | 5 |

## 流程

### 1. 向使用者確認掃描專案與報告目標資料夾

使用 AskUserQuestion 詢問：

- **掃描專案**：`multiSelect: true`，從上方可選專案清單載入選項
- **報告目標資料夾**：詢問要將報告移到哪個資料夾，選項包含：
  - 列出 `{CR_DIR}` 下最近的 CR 資料夾作為快速選項
  - 額外加入「其他（自行輸入路徑）」選項

若使用者選擇「其他（自行輸入路徑）」，再以 AskUserQuestion 追問完整資料夾絕對路徑（自由輸入），並驗證該路徑存在；若不存在則再次詢問。最終確認後的路徑作為後續第 5 步的目標資料夾。

### 2. 備料：mvn 重建 + 解壓 WAR 到掃描資料夾

`whitesource_scan` 不會自己 build/解壓，必須先把每個專案的掃描資料夾（scan.txt 的 col2）備妥。
路徑一律從 scan.txt 讀取（**不要寫死**）：col1=config、col2=掃描資料夾、col3=war。

```bash
WS="{WS_WORK_DIR}"   # = codescan-mcp config.yaml 的 whitesource.workDir
for code in <選取的專案代號，以空白分隔>; do
  rest=$(grep -E "^${code}=" "$WS/scan.txt" | head -1); rest=${rest#*=}
  IFS=',' read -r config scan_dir war <<< "$rest"
  pom=$(cygpath -m "$(dirname "$(dirname "$(cygpath -u "$war")")")/pom.xml")  # <proj>/pom.xml（先轉 unix 再 dirname）
  unzip_to=$(dirname "$(dirname "$(cygpath -u "$scan_dir")")")  # = temp/<name>，解到此處的 WEB-INF\lib 即 scan_dir
  mvn -f "$pom" clean package -DskipTests                       # 重建（whitesource 用 -DskipTests）
  rm -rf "$unzip_to"; mkdir -p "$unzip_to"
  python -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" \
    "$(cygpath -m "$war")" "$(cygpath -m "$unzip_to")"
done
```

- 解壓目標 `unzip_to` 由 col2（掃描資料夾）往上兩層反推，確保解出的 `WEB-INF\lib` 正好等於 `whitesource_scan` 會掃的目錄（避開 workDir 路徑不一致問題）。
- Windows 路徑用 `cygpath -m`（正斜線）餵給 mvn / python；`cygpath -u` 給 bash 的 rm/mkdir。
- 任一專案 mvn 或解壓失敗就停下回報，**不要帶著空目錄往下跑**。

### 3. 執行掃描（whitesource_scan）

```
mcp__codescan-mcp__whitesource_scan(projects="<逗號分隔的專案代號>")
```

- proxy 由工具內部自動 unset，**不需**手動處理。
- 工具只對 scan.txt 的掃描資料夾跑 `java -jar wss-unified-agent.jar`（build/解壓已在第 2 步完成）。
- 確認回傳每個專案的 agent 輸出含成功訊息（如 `Process finished with exit code SUCCESS (0)`）。失敗會以例外回報。

### 4. 產生風險報告（whitesource_report）

```
mcp__codescan-mcp__whitesource_report(projects="<逗號分隔的專案代號>")
```

- 工具呼叫 Mend `getProjectRiskReport` 取得每個專案的 PDF，並在第 0 頁蓋上時間戳，輸出檔名為 `YYYYMMDD<原檔名>`（落在 codescan-mcp 設定的 `whitesource.workDir`）。
- 回傳格式為 `已產生簽章報告:` 後接每個簽章 PDF 的**絕對路徑**（逐行）。**記下這些路徑供第 5 步移動。**

### 5. 移動 PDF 報告

把第 4 步回傳的每個簽章 PDF 路徑移動到第 1 步確認的目標資料夾：

```bash
mv "<whitesource_report 回傳的 PDF 絕對路徑>" "<目標資料夾絕對路徑>/"
```

- 直接用工具回傳的路徑，不要自行 glob。
- 路徑請使用 forward slash 形式（Git Bash 環境）。

### 6. 清理 whitesource 資料夾中的掃描報告與解壓暫存

移動完成後，刪除 workDir 下殘留的報告 PDF（含未蓋章的原始下載檔與任何未移動的簽章檔）：

```bash
rm -f {WS_WORK_DIR}/*-risk.pdf {WS_WORK_DIR}/[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*-risk.pdf
```

第 2 步解壓的暫存目錄（各專案的 `temp/<name>`）可一併清掉；用第 2 步反推出的 `unzip_to` 路徑刪除，不要 glob 整個 `temp`：

```bash
rm -rf "$unzip_to"   # 第 2 步每個專案算出的解壓目標
```

## Common Mistakes

| 錯誤 | 解決 |
|------|------|
| 找不到 codescan-mcp 工具 | 確認 codescan-mcp 已在 `~/.claude.json` 註冊且已重啟 Claude Code |
| 第 2 步 mvn / java not found | 本機需安裝 JDK 與 Maven 並在 PATH（備料的 mvn、掃描的 java 都需要） |
| 掃描結果 inventory 為 0 / 掃到空目錄 | 多為跳過第 2 步備料，或 `unzip_to` 反推錯：確認解壓目標 = scan.txt col2 往上兩層，且解出的 `WEB-INF\lib` 等於 col2 |
| whitesource 未設定 | codescan-mcp 的 `config.yaml` 缺 `whitesource` section 或 `workDir` 不含 jar/scan.txt/token.txt |
| 取報告失敗 | 多為 `token.txt` 缺該專案的 projectToken，或 `MEND_USER_KEY` 未設 |
| 移動錯誤的 PDF | 用 whitesource_report 回傳的精確路徑，不要靠 glob 猜 |
