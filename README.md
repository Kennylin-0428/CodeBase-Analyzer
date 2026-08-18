# Codebase Analyzer

`codebase-analyzer` 是一個給 Codex 使用的程式庫分析 skill。它會先從原始碼、設定、測試與部署檔案建立可追溯的程式碼地圖，再用這份地圖協助理解架構、追蹤 API 與事件流程，或評估程式碼變更的影響範圍。

這個 skill 的核心原則是：**每一項重要結論都應回到程式庫中的實際證據**。產生的 `.ai/` 文件是方便重複使用的索引，不是原始碼的替代品。

## 適合用在什麼情境

- 快速接手陌生或舊有專案
- 盤點系統架構、模組、進入點與相依關係
- 追蹤指定 API、類別、方法、事件、排程或 CLI 流程
- 找出資料庫、快取、Queue 與外部服務的使用位置
- 評估修改檔案、符號或公開契約的影響範圍
- 產生新人導讀與建議閱讀順序
- 建立或更新可長期維護的 `.ai/` 程式碼地圖

目前提供 Java／Spring Boot、JavaScript／TypeScript、React、Vue 與 Python 的探索模式，也能從通用的 Manifest、容器、部署與 API 契約檔案取得線索。

## 安裝

將整個目錄放進 Codex 的 skills 目錄，並保留以下結構：

```text
~/.codex/skills/codebase-analyzer/
├── SKILL.md
├── agents/
├── references/
└── scripts/
```

Windows 預設位置通常是：

```text
%USERPROFILE%\.codex\skills\codebase-analyzer
```

安裝完成後開啟新的 Codex 工作階段，即可用 `$codebase-analyzer` 明確指定此 skill。Codex 也可以根據請求內容自動選用它。

## 快速開始

在要分析的程式庫中啟動 Codex，然後用自然語言描述需求：

```text
使用 $codebase-analyzer 分析這個專案，建立可重複使用的程式碼地圖。
```

也可以進行聚焦分析：

```text
使用 $codebase-analyzer 追蹤 POST /orders 從 Controller 到資料庫的完整流程。

使用 $codebase-analyzer 說明 OrderService 的職責、呼叫者、相依項目與測試。

使用 $codebase-analyzer 評估修改 src/domain/order.ts 可能影響哪些 API、事件與測試。

使用 $codebase-analyzer 幫新進工程師整理這個專案的閱讀順序。
```

`/analyze`、`/analyze-api`、`/analyze-class`、`/trace`、`/find-impact`、`/architecture`、`/onboard` 與 `/explain` 是方便記憶的操作名稱，不要求使用者一定要輸入斜線指令。

## 支援的分析操作

| 操作 | 用途 |
| --- | --- |
| 分析整個專案 | 盤點程式庫，建立或更新所有適用的 `.ai/` 文件 |
| 分析 API | 從路由或事件入口追蹤業務邏輯、持久化與外部呼叫 |
| 分析類別 | 說明指定符號的職責、協作者、狀態、呼叫者與測試 |
| 追蹤流程 | 跨模組追蹤方法、訊息、排程、CLI 或 UI 事件 |
| 分析影響 | 分類直接影響、可能影響與尚未驗證的外部影響 |
| 產生架構 | 建立系統元件、相依方向與代表性資料流視圖 |
| 新人導讀 | 整理專案背景、啟動方式、結構與建議閱讀順序 |
| 白話解釋 | 根據原始碼證據解釋指定程式碼或流程 |

## 產出內容

完整分析會依程式庫中實際存在的證據，建立適用的文件：

| 文件 | 內容 |
| --- | --- |
| `.ai/PROJECT.md` | 專案目的、技術棧、建置與執行方式、進入點、閱讀順序 |
| `.ai/ARCHITECTURE.md` | 執行單元、元件職責、相依方向、資料流與跨領域機制 |
| `.ai/API_MAP.md` | HTTP、GraphQL、RPC、Consumer、排程與 CLI 的操作地圖 |
| `.ai/DATABASE.md` | Database、Schema、Migration、ORM、Transaction 與 Cache |
| `.ai/MODULES.md` | 各模組的職責、公開介面、相依關係、資料與測試 |
| `.ai/DEPENDENCIES.md` | 內部相依、Runtime Library、外部系統與動態載入關係 |

不存在或沒有足夠證據的章節會被省略。分析結論會標記為 **已確認**、**推定** 或 **未知**，並使用 `path:line` 指向來源。

## Repository Scanner

[`scripts/scan_repository.py`](scripts/scan_repository.py) 是一個選用的 Python 3 輔助工具。它會用固定且有上限的方式盤點檔案類型、Manifest、框架線索與可能的程式進入點，輸出 JSON 供後續分析使用。

```bash
python scripts/scan_repository.py /path/to/repository
```

Windows 若沒有 `python` 指令，可以使用 Python Launcher：

```powershell
py -3 scripts\scan_repository.py C:\path\to\repository
```

將結果寫入檔案：

```bash
python scripts/scan_repository.py /path/to/repository \
  --output inventory.json \
  --max-files 50000 \
  --max-bytes 1000000
```

主要參數：

| 參數 | 預設值 | 說明 |
| --- | ---: | --- |
| `root` | `.` | 要盤點的程式庫根目錄 |
| `--output` | 標準輸出 | 將 JSON 寫入指定檔案 |
| `--max-files` | `50000` | 最多走訪的檔案數 |
| `--max-bytes` | `1000000` | 超過此大小的檔案不掃描內容 |

掃描結果中的候選項目只是字串比對線索，可能出現誤判；skill 仍會回到原始碼、設定與測試驗證，不會把掃描結果直接當成結論。工具會略過版本控制、第三方套件、快取、建置產物及常見的產生目錄。

## 分析方法

1. 讀取適用的 `AGENTS.md` 與現有 `.ai/` 文件。
2. 先盤點 Manifest、設定、目錄與進入點，再開啟實作細節。
3. 沿宣告與參照雙向追蹤代表性的垂直流程。
4. 使用測試、Migration、Schema、API 規格與部署檔案交叉驗證。
5. 以程式庫相對路徑和行號記錄證據，清楚標示未知與分析盲點。
6. 寫入 `.ai/` 文件前保留人工內容並檢查差異。

除非使用者另外要求，skill 在分析期間不會修改應用程式原始碼。

## 專案結構

```text
.
├── SKILL.md                         # Skill 的主要行為與分析流程
├── agents/
│   └── openai.yaml                  # 顯示名稱、簡介與預設提示詞
├── references/
│   ├── framework-patterns.md        # 各框架的探索線索
│   └── output-contracts.md          # .ai 文件與聚焦報告的輸出規格
└── scripts/
    └── scan_repository.py           # 有上限且可重現的程式庫盤點工具
```

## 限制

- Reflection、Dependency Injection、Plugin、Generated Code 與 Dynamic Loading 可能讓靜態分析無法還原完整關係。
- 外部服務或其他程式庫中的使用者若不在目前工作區，會被列為尚未驗證的外部影響。
- 掃描器只提供候選線索，不是 AST 或 Runtime Tracing 工具。
- 產生的程式碼地圖可能隨原始碼改動而過期，重要結論仍應重新驗證。

## 維護方式

- 修改核心分析行為時，更新 [`SKILL.md`](SKILL.md)。
- 新增框架探索規則時，更新 [`references/framework-patterns.md`](references/framework-patterns.md)。
- 調整 `.ai/` 文件格式時，更新 [`references/output-contracts.md`](references/output-contracts.md)。
- 修改掃描器後，至少執行 `--help` 與一次小型程式庫掃描，確認輸出仍是合法 JSON。
