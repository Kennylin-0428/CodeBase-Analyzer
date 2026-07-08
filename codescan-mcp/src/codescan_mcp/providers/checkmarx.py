"""Checkmarx SAST REST API Provider。"""

import time
import xml.etree.ElementTree as ET
from pathlib import Path
import httpx


_REFRESH_BUFFER_SECONDS = 60

# CxSAST SeverityIndex (穩定不受 locale 影響) 對應的英文 severity 名稱。
# Critical (index=4) 是部分 CxSAST 客製預設的最高級，標準預設只到 High。
_SEVERITY_INDEX_TO_NAME = {
    "0": "Information",
    "1": "Low",
    "2": "Medium",
    "3": "High",
    "4": "Critical",
}
_SEVERITY_NAME_TO_INDEX = {v: k for k, v in _SEVERITY_INDEX_TO_NAME.items()}


def parse_xml_findings(
    xml_path: str,
    severity: str | None = None,
    full_path: bool = False,
) -> list[dict]:
    """Stream-parse CxSAST XML 報告，回傳 finding metadata 清單。

    用於避開 client 端載入完整 PDF/XML 所造成的 context 撐爆。串流逐筆解析，
    不一次把整棵 DOM 載進記憶體；snippet 內容不收進回傳，要修漏洞時改 Read codebase。

    過濾與輸出皆以 SeverityIndex 為準（穩定數字，不受 locale 影響），對外 severity
    欄位統一正規化為英文 (Information/Low/Medium/High)。CxSAST 在繁中 instance 上
    的 Severity 屬性會是「高風險/中風險/低風險/提示」，直接拿字串比對會失敗。

    pathNodes 預設只保留 source（首節點）+ sink（末節點），因為 CxSAST 流經路徑
    可能達 50+ 節點，全收會撐爆 context。修漏洞只需要源頭和危險操作位置；要看
    完整流程時傳 full_path=True。

    XML schema（CxSAST 9.x）：
        <CxXMLResults>
          <Query name=".." Severity=".." SeverityIndex=".." cweId=".." Categories="..">
            <Result FileName=".." Line=".." Severity=".." SeverityIndex=".." Status=".." DeepLink="..">
              <Path>
                <PathNode>
                  <FileName/> <Line/> <Column/> <Name/> <Type/>
                  <Snippet>...</Snippet>   <-- 跳過
                </PathNode>
              </Path>
            </Result>
          </Query>
        </CxXMLResults>

    Args:
        xml_path: 報告 XML 檔的絕對路徑
        severity: 過濾條件（Information / Low / Medium / High），None 表示全部
        full_path: True 時保留完整 pathNodes，預設 False 只回 source + sink

    Returns:
        finding 清單，每筆含 queryName, cweId, severity, categories, fileName, line,
        status, deepLink, pathNodes（不含 snippet）, pathNodeCount（原始節點總數）
    """
    path = Path(xml_path)
    if not path.is_file():
        raise FileNotFoundError(f"XML 報告不存在: {xml_path}")

    target_index: str | None = None
    if severity is not None:
        target_index = _SEVERITY_NAME_TO_INDEX.get(severity)
        if target_index is None:
            raise ValueError(
                f"未知的 severity: {severity!r}，"
                f"合法值為 {list(_SEVERITY_NAME_TO_INDEX)}"
            )

    findings: list[dict] = []
    current_query: dict | None = None
    current_finding: dict | None = None
    current_node: dict | None = None
    in_snippet = False

    for event, elem in ET.iterparse(str(path), events=("start", "end")):
        tag = elem.tag

        if event == "start":
            if tag == "Query":
                current_query = {
                    "queryName": elem.get("name", ""),
                    "queryId": elem.get("id", ""),
                    "cweId": elem.get("cweId", ""),
                    "severityIndex": elem.get("SeverityIndex", ""),
                    "categories": elem.get("Categories", elem.get("categories", "")),
                }
            elif tag == "Result" and current_query is not None:
                # Result 自帶的 SeverityIndex 優先，沒有才退回 Query 的
                sev_index = elem.get("SeverityIndex") or current_query["severityIndex"]
                current_finding = {
                    "queryName": current_query["queryName"],
                    "queryId": current_query["queryId"],
                    "cweId": current_query["cweId"],
                    "categories": current_query["categories"],
                    "severity": _SEVERITY_INDEX_TO_NAME.get(sev_index, sev_index),
                    "severityIndex": sev_index,
                    "fileName": elem.get("FileName", ""),
                    "line": _parse_int(elem.get("Line")),
                    "column": _parse_int(elem.get("Column")),
                    "status": elem.get("Status", ""),
                    "state": elem.get("state", ""),
                    "deepLink": elem.get("DeepLink", ""),
                    "pathNodes": [],
                }
            elif tag == "PathNode" and current_finding is not None:
                current_node = {}
            elif tag == "Snippet":
                in_snippet = True

        elif event == "end":
            if tag == "Snippet":
                in_snippet = False
                elem.clear()
            elif tag == "PathNode" and current_node is not None and current_finding is not None:
                current_finding["pathNodes"].append(current_node)
                current_node = None
                elem.clear()
            elif tag == "Result" and current_finding is not None:
                if target_index is None or current_finding["severityIndex"] == target_index:
                    nodes = current_finding["pathNodes"]
                    current_finding["pathNodeCount"] = len(nodes)
                    if not full_path and len(nodes) > 2:
                        # 只保留 source（首）+ sink（末）
                        current_finding["pathNodes"] = [nodes[0], nodes[-1]]
                    findings.append(current_finding)
                current_finding = None
                elem.clear()
            elif tag == "Query":
                current_query = None
                elem.clear()
            elif current_node is not None and not in_snippet:
                # PathNode 的子元素：FileName / Line / Column / Name / Type
                if tag == "FileName":
                    current_node["fileName"] = (elem.text or "").strip()
                elif tag == "Line":
                    current_node["line"] = _parse_int(elem.text)
                elif tag == "Column":
                    current_node["column"] = _parse_int(elem.text)
                elif tag == "Name":
                    current_node["name"] = (elem.text or "").strip()
                elif tag == "Type":
                    current_node["type"] = (elem.text or "").strip()

    return findings


def _parse_int(s: str | None) -> int | None:
    if s is None:
        return None
    try:
        return int(s)
    except (ValueError, TypeError):
        return None


def extract_source_type(project: dict) -> str:
    """從 GET /projects/{id} 的回傳解析掃描來源類型。

    Checkmarx 兩種回傳格式都處理:
    - Accept v=1.0: 頂層 sourceSettingsLink 為單一物件 {type, rel, uri}
    - Accept v=2.x: links 陣列內 rel=="source" 的條目

    type 可能為 local / git / svn / sharedFolder / sourceControl 等。找不到時回傳 "?"。
    """
    ssl = project.get("sourceSettingsLink")
    if isinstance(ssl, dict) and ssl.get("rel") == "source":
        return ssl.get("type") or "?"
    for link in project.get("links", []) or []:
        if link.get("rel") == "source":
            return link.get("type") or "?"
    return "?"


class CheckmarxProvider:
    """Checkmarx SAST REST API 封裝（含 OAuth2 password grant token cache）。"""

    def __init__(
        self,
        client: httpx.AsyncClient,
        username: str,
        password: str,
        client_id: str,
        client_secret: str,
        scope: str = "sast_rest_api",
    ):
        self._client = client
        self._username = username
        self._password = password
        self._client_id = client_id
        self._client_secret = client_secret
        self._scope = scope
        self._token: str | None = None
        self._token_expires_at: float | None = None

    async def _ensure_token(self) -> str:
        if self._token and self._token_expires_at:
            if time.time() < self._token_expires_at - _REFRESH_BUFFER_SECONDS:
                return self._token

        resp = await self._client.post(
            "/CxRestAPI/auth/identity/connect/token",
            data={
                "username": self._username,
                "password": self._password,
                "grant_type": "password",
                "scope": self._scope,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
        )
        resp.raise_for_status()
        body = resp.json()
        self._token = body["access_token"]
        self._token_expires_at = time.time() + body["expires_in"]
        return self._token

    async def _request(
        self,
        method: str,
        url: str,
        *,
        expected_404: bool = False,
        **kwargs,
    ) -> httpx.Response:
        """統一呼叫：補 Authorization + Accept header、處理 401 retry、可選擇允許 404。"""
        headers = kwargs.pop("headers", {}) or {}
        headers.setdefault("Accept", "application/json;v=1.0")

        token = await self._ensure_token()
        headers["Authorization"] = f"Bearer {token}"
        resp = await self._client.request(method, url, headers=headers, **kwargs)

        if resp.status_code == 401:
            # token 在 server 端被 invalidate，清 cache 重拿一次
            self._token = None
            self._token_expires_at = None
            token = await self._ensure_token()
            headers["Authorization"] = f"Bearer {token}"
            resp = await self._client.request(method, url, headers=headers, **kwargs)

        if expected_404 and resp.status_code == 404:
            return resp

        resp.raise_for_status()
        return resp

    async def list_projects(
        self,
        project_name: str | None = None,
        team_id: int | None = None,
    ) -> list[dict]:
        params: dict = {}
        if project_name:
            params["projectName"] = project_name
        if team_id is not None:
            params["teamId"] = team_id
        resp = await self._request("GET", "/cxrestapi/projects", params=params or None)
        return resp.json()

    async def get_project(self, project_id: int) -> dict:
        resp = await self._request("GET", f"/cxrestapi/projects/{project_id}")
        return resp.json()

    async def upload_zip(self, project_id: int, zip_path: str) -> int:
        """上傳 zip 原始碼，回傳 HTTP status（成功通常為 204）。"""
        path = Path(zip_path)
        if not path.is_file():
            raise FileNotFoundError(f"zip 檔不存在: {zip_path}")

        with path.open("rb") as f:
            # 必須讀進記憶體（不能傳 file handle）— _request 401 retry 會重送一次 body
            files = {"zippedSource": (path.name, f.read(), "application/zip")}

        # multipart 不能塞 Content-Type，httpx 會自動帶 boundary
        resp = await self._request(
            "POST",
            f"/cxrestapi/projects/{project_id}/sourceCode/attachments",
            files=files,
        )
        return resp.status_code

    async def create_scan(
        self,
        project_id: int,
        is_incremental: bool = False,
        is_public: bool = True,
        force_scan: bool = True,
        comment: str = "triggered by API",
    ) -> dict:
        payload = {
            "projectId": project_id,
            "isIncremental": is_incremental,
            "isPublic": is_public,
            "forceScan": force_scan,
            "comment": comment,
        }
        resp = await self._request(
            "POST",
            "/cxrestapi/sast/scans",
            json=payload,
            headers={"Content-Type": "application/json;v=1.0"},
        )
        return resp.json()

    async def list_scans(
        self,
        project_id: int | None = None,
        last: int | None = None,
        scan_status: str | None = None,
    ) -> list[dict]:
        """列出掃描歷史，可依 project / 數量 / 狀態過濾。回傳依 id 由新到舊。

        scan_status 合法值: New / PreScan / Queued / Scanning / PostScan
        / Finished / Canceled / Failed
        """
        params: dict = {}
        if project_id is not None:
            params["projectId"] = project_id
        if last is not None:
            params["last"] = last
        if scan_status is not None:
            params["scanStatus"] = scan_status
        resp = await self._request("GET", "/cxrestapi/sast/scans", params=params or None)
        return resp.json()

    async def get_scan(self, scan_id: int) -> dict:
        resp = await self._request("GET", f"/cxrestapi/sast/scans/{scan_id}")
        return resp.json()

    async def get_scan_statistics(self, scan_id: int) -> dict:
        resp = await self._request(
            "GET",
            f"/cxrestapi/sast/scans/{scan_id}/resultsStatistics",
        )
        return resp.json()

    async def create_report(self, scan_id: int, report_type: str = "PDF") -> dict:
        """report_type: PDF / RTF / CSV / XML"""
        payload = {"reportType": report_type, "scanId": scan_id}
        resp = await self._request(
            "POST",
            "/cxrestapi/reports/sastScan",
            json=payload,
            headers={"Content-Type": "application/json;v=1.0"},
        )
        return resp.json()

    async def get_report_status(self, report_id: int) -> dict:
        resp = await self._request(
            "GET",
            f"/cxrestapi/reports/sastScan/{report_id}/status",
        )
        return resp.json()

    async def get_scan_queue(self, scan_id: int) -> dict:
        """查詢掃描排程進度。

        404 代表 queue 條目已被釋放（掃描離開排程佇列），但**不等於成功完成**：
        Finished / Failed / Canceled / Deleted 都會離開佇列。故僅回專屬信號
        {'queue_released': True}，真正終止狀態請以 get_scan 確認。
        """
        resp = await self._request(
            "GET",
            f"/cxrestapi/sast/scansQueue/{scan_id}",
            expected_404=True,
        )
        if resp.status_code == 404:
            return {"queue_released": True}
        return resp.json()

    async def download_report(self, report_id: int, save_path: str) -> str:
        """下載報告 PDF/RTF/CSV/XML，串流寫入指定路徑。

        注意：此方法不走 _request，因此沒有 401 自動 retry。token 過期時會直接拋 HTTPStatusError。
        實務上 _ensure_token 的 60 秒 buffer 足以避免此情況；若需更穩健可由 caller 重試。
        """
        token = await self._ensure_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "*/*",  # 不要送 application/json
        }
        async with self._client.stream(
            "GET",
            f"/cxrestapi/reports/sastScan/{report_id}",
            headers=headers,
        ) as resp:
            resp.raise_for_status()
            with open(save_path, "wb") as f:
                async for chunk in resp.aiter_bytes(chunk_size=8192):
                    f.write(chunk)
        return save_path
