# codescan-mcp

Checkmarx SAST、Mend（WhiteSource）SCA、SonarQube 程式碼品質三合一 MCP Server。

透過 [MCP protocol](https://modelcontextprotocol.io/) 提供 23 個工具，讓 Claude Code 直接驅動：

- **Checkmarx CxSAST** — 上傳原始碼壓縮包、觸發掃描、輪詢進度、下載並解析 XML 報告
- **Mend（WhiteSource）SCA** — 對已備妥的掃描資料夾執行 `wss-unified-agent.jar`（跨平台純 Python 實作）、取得 PDF 風險報告並加蓋時間戳、列出逐筆 CVE 漏洞清單（掃描前的 mvn 重建/解壓 WAR 由呼叫端備妥，見下）
- **SonarQube** — 以 Maven 觸發掃描、查詢 measures / issues / quality gate、比對兩次掃描差異

專注於程式碼掃描場景，可獨立部署。

## 需求

| 元件 | 版本需求 | 說明 |
|------|---------|------|
| Python | ≥ 3.12 | venv + mcp\[cli\] + httpx |
| JDK | 任意（11+ 建議） | SonarQube（Maven）與 Mend（`java -jar` 執行 Unified Agent）皆需要 |
| Maven | ≥ 3.8 | SonarQube scan subprocess 呼叫；Mend 掃描前的備料（mvn 重建）由呼叫端執行，亦需 Maven |
| `wss-unified-agent.jar` | 最新版 | Mend SCA 掃描，**需自行下載**（見下） |

> **下載 wss-unified-agent.jar**：見 [Mend 官方文件 — Downloading the Unified Agent](https://docs.mend.io/legacy-sca/latest/getting-started-with-the-unified-agent#GettingStartedwiththeUnifiedAgent-DownloadingtheUnifiedAgent)，下載後放到 `whitesource-bin/wss-unified-agent.jar`（已加入 `.gitignore`，不進版控）。

## 安裝

```bash
git clone <repo-url> codescan-mcp
cd codescan-mcp

# 建立虛擬環境（公司網路需帶 proxy）
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
# source .venv/bin/activate     # macOS/Linux

pip install -e . --proxy http://fwgate.pcdc.com.tw:8080
# 若無需 proxy，省略 --proxy 參數
```

## 設定

### 1. 複製設定範本

```bash
cp config.example.yaml config.yaml
```

`config.yaml` 已加入 `.gitignore`，**不會進版控**。

### 2. 填入設定值

編輯 `config.yaml`，或透過環境變數（`${ENV_VAR}` 語法，server 啟動時展開）：

| 環境變數 | 對應功能 |
|---------|---------|
| `CX_USERNAME` | Checkmarx 登入帳號，需帶 `PCS\` 網域前綴（例：`PCS\luluwlwang`）；由 server.py 直接讀 `os.environ` |
| `CX_PASSWORD` | Checkmarx 登入密碼 |
| `CX_CLIENT_SECRET` | Checkmarx OAuth2 client secret（CxSAST 8.6+ 固定值，見下方說明） |
| `SONARQUBE_TOKEN` | SonarQube PAT（`sqp_...` 格式） |
| `MEND_USER_KEY` | Mend（WhiteSource）User Key |

`config.yaml` 範例：

```yaml
checkmarx:
  baseUrl: "https://<your-checkmarx-host>"
  clientId: "resource_owner_client"
  clientSecret: "${CX_CLIENT_SECRET}"
  scope: "sast_rest_api"

sonarqube:
  baseUrl: "http://<your-sonarqube-host>:9000"
  token: "${SONARQUBE_TOKEN}"

whitesource:
  workDir: "C:\\Users\\<you>\\workspace\\utils\\codescan-mcp\\whitesource-bin"
  userKey: "${MEND_USER_KEY}"
  agentJar: "wss-unified-agent.jar"
  apiUrl: "https://saas.whitesourcesoftware.com/api/v1.4"
```

> **`CX_CLIENT_SECRET` 取值**：CxSAST 8.6+ 標準安裝使用 OAuth2 Resource Owner Password Grant，`resource_owner_client` 的 `client_secret` 為官方文件指定的固定值 `014DF517-39D1-4453-B7B3-9930C563627C`（不是機密，真正的機密是 `CX_USERNAME` / `CX_PASSWORD`）。來源：[Checkmarx Documentation — Using the CxSAST (REST) API (v8.6.0 and up)](https://docs.checkmarx.com/en/34965-278101-using-the-cxsast--rest--api--v8-6-0-and-up-.html) 的 `Authentication → Step 1` 段。若公司 instance admin 自行 rotate 過此值，需從 CxSAST 主機 `Identity Server` 設定撈取。

## whitesource 範本設定

`whitesource-bin/` 下有三類範本檔，需複製並填入真值（真值檔已加入 `.gitignore`）：

### scan.txt

```bash
cp whitesource-bin/scan.txt.template whitesource-bin/scan.txt
```

格式：`名稱=config路徑,掃描資料夾,war/jar路徑`（三欄），將 `<WHITESOURCE_DIR>` 替換為 `whitesource-bin/` 的絕對路徑，`<PROJECT_DIR>` 替換為專案根目錄。

- **config路徑**（col1）：Unified Agent 設定檔（`-c`），含 apiKey / projectToken / projectName。← MCP 掃描階段讀
- **掃描資料夾**（col2）：Unified Agent 實際掃描的目錄（`-d`），通常是 WAR 解開後的 `WEB-INF/lib`。← MCP 掃描階段讀
- **war/jar路徑**（col3）：要重建並解壓的成品。← **MCP 掃描階段不讀**，供呼叫端備料用

> **備料責任**：`mvn` 重建與解壓 WAR（使內容落在 col2）由呼叫端（如 `whitesource-scan` skill）在呼叫 `whitesource_scan` 前完成；MCP 的 `scan` 只對 col2 跑 Unified Agent。

範例（sh-web 行）：
```
sh-web=C:\...\whitesource-bin\scan-config\wss-SH-web.config,C:\...\whitesource-bin\temp\SmarterHome-web\WEB-INF\lib,C:\...\smarterhome-web\target\SmarterHome-web.war
```

### token.txt

```bash
cp whitesource-bin/token.txt.template whitesource-bin/token.txt
```

格式：`名稱=projectToken`，將各行 `<YOUR_API_TOKEN>` 替換為對應專案在 Mend SaaS 的 Project Token。

### scan-config/*.config

```bash
cp whitesource-bin/scan-config/wss-EXAMPLE.config.template whitesource-bin/scan-config/wss-<PROJECT>.config
```

至少需填入（`apiKey` / `productName` / `projectToken` 皆可在 [Mend SaaS → Admin → Integration](https://saas.whitesourcesoftware.com/Wss/WSS.html#!adminOrganization_integration) 頁取得，該頁同時列出 API Key、Product Tokens、Project Tokens）：
- `apiKey=<ORG_API_KEY>` — Integration 頁的 **API Key**（Organization 層級）
- `productName=<PRODUCT_TOKEN>` — Integration 頁 **Product Tokens** 的 **Token** 欄（注意：填 Token 值，非 Product 名稱）
- `projectToken=<PROJECT_TOKEN>` — Integration 頁 **Project Tokens**（與 token.txt 同值）
- `projectName=<PROJECT_NAME>`

## 在 Claude Code 中使用

在 `~/.claude.json` 的 `mcpServers` 區塊中新增（**非** `~/.mcp.json`）：

```json
{
  "mcpServers": {
    "codescan-mcp": {
      "command": "C:\\Users\\<you>\\workspace\\utils\\codescan-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "codescan_mcp.server"],
      "cwd": "C:\\Users\\<you>\\workspace\\utils\\codescan-mcp",
      "env": {
        "SONARQUBE_TOKEN": "<sqp_...>",
        "CX_USERNAME": "PCS\\<username>",
        "CX_PASSWORD": "<password>",
        "CX_CLIENT_SECRET": "<client_secret>",
        "MEND_USER_KEY": "<user_key>"
      }
    }
  }
}
```

> `<...>` 佔位符需替換為實際值；token/password 請勿寫入版控。
>
> `CX_USERNAME` 需帶 `PCS\` 網域前綴；JSON 字串中反斜線要寫成 `\\`，即填 `"PCS\\luluwlwang"`，實際展開後為 `PCS\luluwlwang`。

### 手動驗證

```bash
source .venv/Scripts/activate
python -m codescan_mcp.server
```

server 啟動後等待 stdin 輸入（MCP stdio transport），`Ctrl+C` 結束。

### 執行測試

```bash
source .venv/Scripts/activate
python -m pytest -v
```

105 個測試，全數應通過。
