# codescan-mcp

## 專案概述
Checkmarx SAST、Mend（WhiteSource）SCA、SonarQube 品質三合一 MCP Server。
從 work-mcp 拆出，透過 MCP protocol 提供 22 個 tool，讓 Claude Code Skills 直接驅動掃描流程。

## 關鍵決定

### whitesource 純 Python 化
- 原有 `scan.bat` / `ws.bat` / `Mend_signing_report.exe` 全部以 Python 重寫（`providers/whitesource.py`）
- 逆向還原 `Mend_signing_report.exe` 的原始碼已歸檔至 `docs/mend_signing_report.py`（PyInstaller 打包 Python 3.12，以 pyinstxtractor-ng + xdis 反組譯還原）
- `_stamp()` 行為忠於原 exe：reportlab 畫時間戳字串到 PDF 第 0 頁，**輸出只含第 0 頁**（其餘頁丟棄）
- 無任何密碼學/數位簽章；「簽名」只是把時間字串「畫」在 PDF 上的浮水印式戳記

### whitesource scan `-DskipTests` vs SonarQube `-Dmaven.test.skip=true`
- whitesource scan subprocess 呼叫 `wss-unified-agent.jar` 不涉及 Maven，無此問題
- SonarQube scan 透過 Maven 觸發，**固定用 `-Dmaven.test.skip=true`**（`providers/sonarqube.py` `_build_mvn_args`）
  - `-Dmaven.test.skip=true`：跳過編譯 + 執行 test code，首次掃描不會因 test 編譯失敗
  - `-DskipTests`：只跳過執行，仍會編譯 test code → 首次掃描會失敗（**請勿使用**）
  - 可用 `extra_args` 覆寫預設行為

### subprocess / httpx proxy 一律 unset
- 公司網路有 proxy，但 Checkmarx / SonarQube / Mend API 皆在內網或不需 proxy
- `http_client.py`：`httpx.AsyncClient(trust_env=False)` — 不讀環境變數 proxy
- whitesource subprocess（`wss-unified-agent.jar`）：啟動前 `unset HTTP_PROXY HTTPS_PROXY`

### 機密零落地
- `config.yaml`、`whitesource-bin/scan.txt`、`whitesource-bin/token.txt`、`whitesource-bin/scan-config/*.config`、`.jar`、`.exe` 均在 `.gitignore`，不進版控
- Token 欄位型別 `SecretStr`，防止 `repr()` / `str()` 意外洩漏
- SonarQube token 在 log / 例外訊息前以 `_mask_tokens` 遮罩（`sqp_`/`squ_`/`sqa_` → `***`）
- README / ARCHITECTURE / CLAUDE.md 中的 token 一律用 `<...>` 佔位

### SonarQube hotspots 403 容錯
- Project Analysis Token 對 hotspots 端點回 403；拋 typed `SonarQubeForbiddenError`
- `summary` 只 except 它並標 `hotspots_unavailable=true`（不容錯 401/500）

### Checkmarx 認證
- OAuth2 password grant：`username`/`password` 由 `os.environ` 讀取（`CX_USERNAME`/`CX_PASSWORD`）
- `clientId`/`clientSecret`/`scope` 走 `config.yaml`；token 取得後 cache 至 provider instance

## 開發指引

### 執行測試
```bash
source .venv/Scripts/activate
python -m pytest -v
```

### 啟動 MCP server（手動驗證）
```bash
source .venv/Scripts/activate
python -m codescan_mcp.server
```

### 新增 Provider 步驟
1. 在 `src/codescan_mcp/providers/` 建立新檔案
2. 寫測試（`tests/test_<provider>.py`）
3. 在 `server.py` 中 import 並用 `@mcp.tool()` 註冊 tools
4. 需要 HTTP 存取時，使用 `http_client.create_client()` 或 `create_unauthenticated_client()` 建立統一的 httpx client

### 注意事項
- pip install 需帶 proxy：`--proxy http://fwgate.pcdc.com.tw:8080`
- whitesource subprocess 呼叫前須 `unset HTTP_PROXY HTTPS_PROXY`（否則 jar 會嘗試走 proxy 連不到內部 Mend SaaS）
- SonarQube scan 用 `-Dmaven.test.skip=true`（**非** `-DskipTests`）
- Checkmarx token 在 cache 後不再重新取得，server 重啟才會更新
