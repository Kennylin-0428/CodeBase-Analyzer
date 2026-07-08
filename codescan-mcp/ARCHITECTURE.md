# Architecture — codescan-mcp

## 系統架構

```
┌──────────────────────────────────────────┐
│  Skills（流程編排層）                       │
│  checkmarx-scan / whitesource-scan / ... │
└──────────────┬───────────────────────────┘
               │ 呼叫 MCP tools
┌──────────────▼───────────────────────────┐
│  codescan-mcp（Python MCP Server）        │
│  ┌──────────────┬──────────┬───────────┐ │
│  │  Checkmarx   │SonarQube │WhiteSource│ │
│  │  (SAST)      │(quality) │ (SCA)     │ │
│  ├──────────────┴──────────┴───────────┤ │
│  │  HTTP Client (Bearer / OAuth2)      │ │
│  └─────────────────────────────────────┘ │
└──────────────────────────────────────────┘
```

## 目錄結構

```
codescan-mcp/
├── pyproject.toml              # 依賴與建置設定
├── config.yaml                 # 實際設定（.gitignore 排除）
├── config.example.yaml         # 設定範本
├── CLAUDE.md                   # Claude Code 開發指引
├── ARCHITECTURE.md             # 本檔案
├── docs/
│   └── mend_signing_report.py  # 逆向還原 Mend_signing_report.exe（僅供參考）
├── whitesource-bin/
│   ├── wss-unified-agent.jar   # Mend Unified Agent（.gitignore 排除，需自行下載）
│   ├── scan.txt                # 掃描目標清單（.gitignore 排除）
│   ├── token.txt               # 各專案 projectToken（.gitignore 排除）
│   ├── scan.txt.template       # 範本
│   ├── token.txt.template      # 範本
│   └── scan-config/
│       ├── *.config            # 各專案 Unified Agent 設定（.gitignore 排除）
│       └── wss-EXAMPLE.config.template  # 範本
├── src/codescan_mcp/
│   ├── server.py               # MCP 進入點（FastMCP + stdio）
│   ├── config.py               # Pydantic 設定載入
│   ├── http_client.py          # httpx AsyncClient 工廠
│   └── providers/
│       ├── checkmarx.py        # Checkmarx CxSAST REST API（OAuth2 password grant）
│       ├── sonarqube.py        # SonarQube Community REST API + mvn 觸發掃描
│       └── whitesource.py      # WhiteSource/Mend SCA（純 Python，取代 bat/exe）
└── tests/                      # pytest 測試（94 個）
```

## 模組職責

### server.py — MCP 進入點
- 建立 `FastMCP("codescan-mcp")` instance
- 用 `@mcp.tool()` 註冊全部 22 個 tool
- Lazy init config 和各 provider（首次 tool call 時初始化）
- 透過 stdio transport 與 Claude Code 通訊

### config.py — 設定管理
- `AppConfig`（Pydantic BaseModel）：頂層設定，包含各 provider config
- `load_config(path)`：讀取 YAML → 展開 `${ENV_VAR}` → 驗證 → 回傳 AppConfig
- Token 欄位使用 `SecretStr`，防止意外 log 洩漏

### http_client.py — HTTP Client 工廠
- `create_client(base_url, token, proxy_url=None)` → `httpx.AsyncClient`，注入 `Authorization: Bearer <token>`（SonarQube）
- `create_unauthenticated_client(base_url, proxy_url=None)` → headers 為空，認證由 provider 動態處理（Checkmarx OAuth2 取 token）
- 硬編 `timeout=30.0`、`verify=False`（公司內部憑證）；所有 HTTP 呼叫一律 `trust_env=False`（不吃環境 proxy）

### providers/checkmarx.py — Checkmarx CxSAST
- `CheckmarxProvider` 封裝 CxSAST REST API
- 認證：OAuth2 password grant（`username`/`password` 由 `os.environ` 讀取，`clientId`/`clientSecret`/`scope` 走 config）；token 取得後 cache
- 12 個 tool：list_projects / get_project / upload_zip / create_scan / list_scans / get_scan / get_scan_queue / get_scan_statistics / create_report / get_report_status / download_report / parse_xml_report

### providers/sonarqube.py — SonarQube 品質掃描
- `SonarQubeProvider` 封裝 SonarQube Community REST API + mvn 觸發
- 掃描：`mvn sonar:sonar -Dmaven.test.skip=true`（**非** `-DskipTests`，後者仍編 test code）
- 認證：HTTP 查詢走 Bearer；mvn `-Dsonar.token` 與 HTTP auth 解耦
- hotspots 端點 403 容錯：拋 `SonarQubeForbiddenError`，summary 標 `hotspots_unavailable=true`
- token 寫入 log 前以 `_mask_tokens` 遮罩（`sqp_`/`squ_`/`sqa_`）
- 7 個 tool：scan / task_status / measures / issues / quality_gate / summary / diff

### providers/whitesource.py — Mend SCA
- `WhitesourceProvider` 純 Python 實作，取代原 bat/exe 工具鏈（逆向還原原始碼見 `docs/mend_signing_report.py`）
- `list_projects()`：解析 `scan.txt` 回傳專案清單
- `scan(projects)`：解壓 WAR/JAR → 呼叫 `wss-unified-agent.jar`（subprocess，一律 unset proxy）
- `report(projects)`：打 Mend REST API v1.4 `getProjectRiskReport` 取回 PDF → `_stamp()` 蓋時間戳（reportlab 畫字串到第 0 頁，輸出只含第 0 頁，忠於原 exe 行為）
- 3 個 tool：list_projects / scan / report

## 資料流

### Checkmarx SAST 完整流程
```
Claude Code → MCP stdio → server.py
  → checkmarx_upload_zip(project_id, zip_path)
    → CheckmarxProvider._ensure_token()   # OAuth2 password grant 取 token
    → httpx POST /cxrestapi/projects/{id}/sourceCode/attachments
  → checkmarx_create_scan(project_id)
    → httpx POST /cxrestapi/sast/scans
  → checkmarx_get_scan(scan_id)           # 輪詢進度
  → checkmarx_create_report(scan_id)
    → httpx POST /cxrestapi/reports/sastScan
  → checkmarx_download_report(report_id)
    → httpx GET /cxrestapi/reports/sastScan/{id}
  → checkmarx_parse_xml_report(xml_path)
    → parse_xml_findings() 解析弱點清單
  → 回傳結構化弱點摘要
```

### SonarQube 掃描與報告
```
Claude Code → MCP stdio → server.py
  → sonarqube_scan(project_key, source_dir)
    → SonarQubeProvider.scan()
      → subprocess: mvn sonar:sonar -Dmaven.test.skip=true
      → 輪詢 CE task（httpx GET /api/ce/task）
  → sonarqube_summary(project_key)
    → measures() + issues() + quality_gate()
    → 彙整為可讀摘要字串
  → sonarqube_diff(issues_before, issues_after)
    → 比對兩次 JSON，輸出新增/消除清單
```

### Mend SCA 掃描與報告
```
Claude Code → MCP stdio → server.py
  → whitesource_scan(projects)
    → WhitesourceProvider.scan()
      → zipfile 解壓 WAR/JAR
      → subprocess: java -jar wss-unified-agent.jar -c <config> ...
        （unset HTTP_PROXY/HTTPS_PROXY）
  → whitesource_report(projects)
    → WhitesourceProvider.report()
      → httpx POST saas.whitesourcesoftware.com/api/v1.4 getProjectRiskReport
      → _stamp(): reportlab 畫時間戳 → pypdf 疊到第 0 頁 → 輸出 YYYYMMDD<檔名>.pdf
```

## Claude Code 註冊

MCP server 在 `~/.claude.json` 的 `mcpServers` 中註冊（**非** `~/.mcp.json`）。`env` 區塊提供各 provider 所需的環境變數：`config.yaml` 的 `${ENV_VAR}` 會展開 `SONARQUBE_TOKEN` 和 `MEND_USER_KEY`，而 `CX_USERNAME`/`CX_PASSWORD` 由 server.py 直接讀 `os.environ`：

```json
{
  "mcpServers": {
    "codescan-mcp": {
      "command": "C:\\Users\\<you>\\workspace\\utils\\codescan-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "codescan_mcp.server"],
      "cwd": "C:\\Users\\<you>\\workspace\\utils\\codescan-mcp",
      "env": {
        "SONARQUBE_TOKEN": "<sqp_...>",
        "CX_USERNAME": "<user>",
        "CX_PASSWORD": "<password>",
        "CX_CLIENT_SECRET": "<client_secret>",
        "MEND_USER_KEY": "<user_key>"
      }
    }
  }
}
```

（實際 token 值請勿提交進版控；上方僅為結構示意。）
