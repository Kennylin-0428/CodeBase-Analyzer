import time
import pytest
import httpx
import respx

from codescan_mcp.providers.checkmarx import (
    CheckmarxProvider,
    extract_source_type,
    parse_xml_findings,
)


BASE = "https://cx.test.com"


@pytest.fixture
def provider():
    client = httpx.AsyncClient(base_url=BASE, verify=False)
    return CheckmarxProvider(
        client=client,
        username="test-user",
        password="test-pass",
        client_id="test-client",
        client_secret="test-secret",
        scope="sast_rest_api",
    )


class TestCheckmarxToken:
    """Token 管理。"""

    @respx.mock
    async def test_ensure_token_fetches_on_first_call(self, provider):
        route = respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200,
                json={"access_token": "abc123", "expires_in": 3600, "token_type": "Bearer"},
            )
        )

        token = await provider._ensure_token()
        assert token == "abc123"
        assert route.call_count == 1

        # 驗證 form 內容
        request = route.calls[0].request
        body = request.content.decode()
        assert "username=test-user" in body
        assert "grant_type=password" in body
        assert "scope=sast_rest_api" in body

    @respx.mock
    async def test_ensure_token_reuses_cached(self, provider):
        route = respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200,
                json={"access_token": "abc123", "expires_in": 3600, "token_type": "Bearer"},
            )
        )

        await provider._ensure_token()
        await provider._ensure_token()
        await provider._ensure_token()

        assert route.call_count == 1

    @respx.mock
    async def test_ensure_token_refreshes_when_near_expiry(self, provider, monkeypatch):
        route = respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            side_effect=[
                httpx.Response(200, json={"access_token": "first", "expires_in": 100, "token_type": "Bearer"}),
                httpx.Response(200, json={"access_token": "second", "expires_in": 3600, "token_type": "Bearer"}),
            ]
        )

        # 假時間：t=1000 拿到 first token（expire 在 1100），refresh threshold 在 1040
        current = [1000.0]
        monkeypatch.setattr("codescan_mcp.providers.checkmarx.time.time", lambda: current[0])

        token1 = await provider._ensure_token()
        assert token1 == "first"

        # 推進到 1041（< 1100 但 > 1040），預期 refresh
        current[0] = 1041.0
        token2 = await provider._ensure_token()
        assert token2 == "second"
        assert route.call_count == 2


class TestCheckmarxRequest:
    """_request 共用 header 注入。"""

    @respx.mock
    async def test_request_sends_auth_and_accept_headers(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200,
                json={"access_token": "tok", "expires_in": 3600, "token_type": "Bearer"},
            )
        )
        api_route = respx.get(f"{BASE}/cxrestapi/projects/1").mock(
            return_value=httpx.Response(200, json={"id": 1, "name": "demo"})
        )

        resp = await provider._request("GET", "/cxrestapi/projects/1")
        assert resp.status_code == 200

        sent = api_route.calls[0].request
        assert sent.headers["Authorization"] == "Bearer tok"
        assert sent.headers["Accept"] == "application/json;v=1.0"

    @respx.mock
    async def test_request_retries_on_401(self, provider):
        auth = respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            side_effect=[
                httpx.Response(200, json={"access_token": "old", "expires_in": 3600, "token_type": "Bearer"}),
                httpx.Response(200, json={"access_token": "new", "expires_in": 3600, "token_type": "Bearer"}),
            ]
        )
        api = respx.get(f"{BASE}/cxrestapi/projects/1").mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(200, json={"id": 1, "name": "demo"}),
            ]
        )

        resp = await provider._request("GET", "/cxrestapi/projects/1")
        assert resp.status_code == 200
        assert auth.call_count == 2  # 第一次 + retry 重拿
        assert api.call_count == 2

        # 第二次 API call 應帶 new token
        retry_request = api.calls[1].request
        assert retry_request.headers["Authorization"] == "Bearer new"

    @respx.mock
    async def test_request_does_not_retry_on_500(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200,
                json={"access_token": "tok", "expires_in": 3600, "token_type": "Bearer"},
            )
        )
        api = respx.get(f"{BASE}/cxrestapi/projects/1").mock(
            return_value=httpx.Response(500, text="boom")
        )

        with pytest.raises(httpx.HTTPStatusError):
            await provider._request("GET", "/cxrestapi/projects/1")

        assert api.call_count == 1  # 沒 retry


class TestCheckmarxListProjects:
    """列出專案。"""

    @respx.mock
    async def test_list_projects(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/projects").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {"id": 1, "name": "alpha", "teamId": "2"},
                    {"id": 2, "name": "beta", "teamId": "2"},
                ],
            )
        )

        result = await provider.list_projects()
        assert len(result) == 2
        assert result[0]["name"] == "alpha"

    @respx.mock
    async def test_list_projects_with_filters(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.get(f"{BASE}/cxrestapi/projects").mock(
            return_value=httpx.Response(200, json=[])
        )

        await provider.list_projects(project_name="my-app", team_id=5)
        sent_url = str(route.calls[0].request.url)
        assert "projectName=my-app" in sent_url
        assert "teamId=5" in sent_url


class TestCheckmarxGetProject:
    """取得單一專案詳情。"""

    @respx.mock
    async def test_get_project(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/projects/21701").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 21701,
                    "name": "SmarterHome-web",
                    "teamId": "2",
                    "isPublic": True,
                },
            )
        )

        proj = await provider.get_project(21701)
        assert proj["name"] == "SmarterHome-web"
        assert proj["isPublic"] is True


class TestExtractSourceType:
    """從 project 詳情的 links 解析掃描來源類型（local / git / svn / sharedFolder）。"""

    def test_extract_local(self):
        proj = {
            "links": [
                {"rel": "self", "uri": "/projects/1"},
                {"type": "local", "rel": "source", "uri": None},
            ]
        }
        assert extract_source_type(proj) == "local"

    def test_extract_from_source_settings_link_v1(self):
        # Accept: application/json;v=1.0 回傳格式，欄位是單一物件 sourceSettingsLink
        proj = {
            "id": 21701,
            "name": "SmarterHome-web",
            "sourceSettingsLink": {"type": "local", "rel": "source", "uri": None},
        }
        assert extract_source_type(proj) == "local"

    def test_extract_git(self):
        proj = {
            "links": [
                {"type": "git", "rel": "source", "uri": "https://example/repo.git"},
            ]
        }
        assert extract_source_type(proj) == "git"

    def test_returns_unknown_when_no_source_link(self):
        proj = {"links": [{"rel": "self", "uri": "/projects/1"}]}
        assert extract_source_type(proj) == "?"

    def test_returns_unknown_when_links_missing(self):
        assert extract_source_type({}) == "?"


class TestCheckmarxUploadZip:
    """上傳 zip 原始碼（local 模式）。"""

    @respx.mock
    async def test_upload_zip(self, provider, tmp_path):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        zip_path = tmp_path / "src.zip"
        zip_path.write_bytes(b"PK\x03\x04dummy")

        route = respx.post(
            f"{BASE}/cxrestapi/projects/21701/sourceCode/attachments"
        ).mock(return_value=httpx.Response(204))

        status = await provider.upload_zip(21701, str(zip_path))
        assert status == 204
        assert route.call_count == 1

    async def test_upload_zip_file_not_found(self, provider):
        with pytest.raises(FileNotFoundError):
            await provider.upload_zip(21701, "C:/no/such/file.zip")


class TestCheckmarxCreateScan:
    """觸發掃描。"""

    @respx.mock
    async def test_create_scan(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.post(f"{BASE}/cxrestapi/sast/scans").mock(
            return_value=httpx.Response(201, json={"id": 271043, "projectId": 21701})
        )

        result = await provider.create_scan(21701)
        assert result["id"] == 271043

        import json
        body = json.loads(route.calls[0].request.content)
        assert body["projectId"] == 21701
        assert body["isIncremental"] is False
        assert body["isPublic"] is True
        assert body["forceScan"] is True
        assert body["comment"] == "triggered by API"

    @respx.mock
    async def test_create_scan_with_options(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.post(f"{BASE}/cxrestapi/sast/scans").mock(
            return_value=httpx.Response(201, json={"id": 1})
        )

        await provider.create_scan(
            21701,
            is_incremental=True,
            is_public=False,
            force_scan=False,
            comment="custom",
        )
        import json
        body = json.loads(route.calls[0].request.content)
        assert body["isIncremental"] is True
        assert body["isPublic"] is False
        assert body["forceScan"] is False
        assert body["comment"] == "custom"


class TestCheckmarxListScans:
    """列出掃描歷史。"""

    @respx.mock
    async def test_list_scans_by_project(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.get(f"{BASE}/cxrestapi/sast/scans").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": 271045,
                        "project": {"id": 21701, "name": "SmarterHome-web"},
                        "status": {"name": "Finished"},
                        "dateAndTime": {"startedOn": "2026-05-01T10:00:00", "finishedOn": "2026-05-01T10:30:00"},
                    },
                    {
                        "id": 271043,
                        "project": {"id": 21701, "name": "SmarterHome-web"},
                        "status": {"name": "Finished"},
                        "dateAndTime": {"startedOn": "2026-04-30T10:00:00", "finishedOn": "2026-04-30T10:30:00"},
                    },
                ],
            )
        )

        scans = await provider.list_scans(project_id=21701, last=2)
        assert len(scans) == 2
        assert scans[0]["id"] == 271045

        sent_url = str(route.calls[0].request.url)
        assert "projectId=21701" in sent_url
        assert "last=2" in sent_url

    @respx.mock
    async def test_list_scans_with_status_filter(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.get(f"{BASE}/cxrestapi/sast/scans").mock(
            return_value=httpx.Response(200, json=[])
        )

        await provider.list_scans(project_id=21701, scan_status="Finished")
        sent_url = str(route.calls[0].request.url)
        assert "projectId=21701" in sent_url
        assert "scanStatus=Finished" in sent_url

    @respx.mock
    async def test_list_scans_no_filters(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.get(f"{BASE}/cxrestapi/sast/scans").mock(
            return_value=httpx.Response(200, json=[])
        )

        await provider.list_scans()
        sent_url = str(route.calls[0].request.url)
        # 無 filter 時不應帶 query string
        assert "?" not in sent_url


class TestCheckmarxGetScan:
    """查詢掃描狀態。"""

    @respx.mock
    async def test_get_scan(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/sast/scans/271043").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 271043,
                    "status": {"id": 7, "name": "Finished"},
                    "dateAndTime": {"startedOn": "2026-04-30T10:00:00", "finishedOn": "2026-04-30T10:30:00"},
                },
            )
        )

        scan = await provider.get_scan(271043)
        assert scan["status"]["name"] == "Finished"


class TestCheckmarxGetScanQueue:
    """查詢 scan queue 進度。"""

    @respx.mock
    async def test_get_scan_queue(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/sast/scansQueue/271043").mock(
            return_value=httpx.Response(
                200,
                json={"id": 271043, "stage": {"value": "Scanning"}, "totalPercent": 45},
            )
        )

        result = await provider.get_scan_queue(271043)
        assert result["stage"]["value"] == "Scanning"
        assert result["totalPercent"] == 45

    @respx.mock
    async def test_get_scan_queue_returns_queue_released_on_404(self, provider):
        """404 只代表 queue 條目被釋放（離開排程佇列），不等於成功完成；
        終止狀態需另以 get_scan 確認，故回傳專屬信號 queue_released。"""
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/sast/scansQueue/271043").mock(
            return_value=httpx.Response(404)
        )

        result = await provider.get_scan_queue(271043)
        assert result == {"queue_released": True}


class TestCheckmarxGetScanStatistics:
    """掃描結果高/中/低風險統計。"""

    @respx.mock
    async def test_get_scan_statistics(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/sast/scans/271043/resultsStatistics").mock(
            return_value=httpx.Response(
                200,
                json={
                    "highSeverity": 3,
                    "mediumSeverity": 12,
                    "lowSeverity": 45,
                    "infoSeverity": 2,
                },
            )
        )

        stats = await provider.get_scan_statistics(271043)
        assert stats["highSeverity"] == 3
        assert stats["mediumSeverity"] == 12


class TestCheckmarxCreateReport:
    """註冊產生報告。"""

    @respx.mock
    async def test_create_report(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        route = respx.post(f"{BASE}/cxrestapi/reports/sastScan").mock(
            return_value=httpx.Response(202, json={"reportId": 95271})
        )

        result = await provider.create_report(271043, report_type="PDF")
        assert result["reportId"] == 95271

        import json
        body = json.loads(route.calls[0].request.content)
        assert body["scanId"] == 271043
        assert body["reportType"] == "PDF"


class TestCheckmarxGetReportStatus:
    """查詢報告狀態。"""

    @respx.mock
    async def test_get_report_status(self, provider):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        respx.get(f"{BASE}/cxrestapi/reports/sastScan/95271/status").mock(
            return_value=httpx.Response(200, json={"status": {"id": 2, "value": "Created"}})
        )

        result = await provider.get_report_status(95271)
        assert result["status"]["value"] == "Created"


class TestCheckmarxDownloadReport:
    """下載報告。"""

    @respx.mock
    async def test_download_report(self, provider, tmp_path):
        respx.post(f"{BASE}/CxRestAPI/auth/identity/connect/token").mock(
            return_value=httpx.Response(
                200, json={"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}
            )
        )
        pdf_bytes = b"%PDF-1.4\n%fake pdf body\n%%EOF"
        respx.get(f"{BASE}/cxrestapi/reports/sastScan/95271").mock(
            return_value=httpx.Response(200, content=pdf_bytes)
        )

        save_path = tmp_path / "report.pdf"
        result = await provider.download_report(95271, str(save_path))
        assert result == str(save_path)
        assert save_path.read_bytes() == pdf_bytes


SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<CxXMLResults>
  <Query id="789" name="Reflected_XSS_All_Clients" cweId="79" Severity="High" Categories="OWASP A7" SeverityIndex="3">
    <Result FileName="src/main/webapp/WEB-INF/jsp/productContent.jsp" Status="Recurrent" Line="85" Column="20" Severity="High" SeverityIndex="3" state="0" DeepLink="https://cx/v?id=1">
      <Path ResultId="r1" PathId="p1" SimilarityId="s1">
        <PathNode>
          <FileName>src/main/webapp/WEB-INF/jsp/productContent.jsp</FileName>
          <Line>85</Line>
          <Column>20</Column>
          <Name>getIntroduction</Name>
          <Type>Source</Type>
          <Snippet><Line><Number>85</Number><Code>${productContent.introduction}</Code></Line></Snippet>
        </PathNode>
        <PathNode>
          <FileName>src/main/webapp/WEB-INF/jsp/productContent.jsp</FileName>
          <Line>85</Line>
          <Column>40</Column>
          <Name>c:out</Name>
          <Type>Sink</Type>
          <Snippet><Line><Number>85</Number><Code>noisy code that should not appear</Code></Line></Snippet>
        </PathNode>
      </Path>
    </Result>
  </Query>
  <Query id="111" name="Generic_Issue" cweId="0" Severity="Medium" Categories="" SeverityIndex="2">
    <Result FileName="x.java" Status="New" Line="1" Severity="Medium" SeverityIndex="2" state="0">
      <Path ResultId="r2" PathId="p2">
        <PathNode>
          <FileName>x.java</FileName>
          <Line>1</Line>
          <Column>1</Column>
          <Name>x</Name>
          <Type>Source</Type>
        </PathNode>
      </Path>
    </Result>
  </Query>
</CxXMLResults>
"""

# 模擬繁中 locale 的 CxSAST：Severity 屬性是中文，但 SeverityIndex 是穩定數字
SAMPLE_XML_ZH = """<?xml version="1.0" encoding="utf-8"?>
<CxXMLResults>
  <Query id="1658" name="Relative_Path_Traversal" cweId="23" Severity="高風險" SeverityIndex="3">
    <Result FileName="CSCController.java" Status="新的" Line="84" Severity="高風險" SeverityIndex="3" state="0">
      <Path ResultId="r1" PathId="p1">
        <PathNode><FileName>CSCController.java</FileName><Line>84</Line><Column>70</Column><Name>uploadFile</Name><Type/></PathNode>
      </Path>
    </Result>
  </Query>
  <Query id="222" name="Some_Medium" cweId="0" Severity="中風險" SeverityIndex="2">
    <Result FileName="m.java" Status="新的" Line="1" Severity="中風險" SeverityIndex="2" state="0">
      <Path ResultId="r2" PathId="p2">
        <PathNode><FileName>m.java</FileName><Line>1</Line><Column>1</Column><Name>m</Name><Type/></PathNode>
      </Path>
    </Result>
  </Query>
</CxXMLResults>
"""


class TestParseXmlFindings:
    """Stream-parse CxSAST XML 報告並依 severity 過濾。"""

    def test_filter_by_severity_high(self, tmp_path):
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(SAMPLE_XML, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="High")
        assert len(findings) == 1
        f = findings[0]
        assert f["queryName"] == "Reflected_XSS_All_Clients"
        assert f["cweId"] == "79"
        assert f["severity"] == "High"
        assert f["categories"] == "OWASP A7"
        assert f["fileName"] == "src/main/webapp/WEB-INF/jsp/productContent.jsp"
        assert f["line"] == 85
        assert f["status"] == "Recurrent"
        assert f["deepLink"] == "https://cx/v?id=1"

    def test_path_nodes_extracted_without_snippet(self, tmp_path):
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(SAMPLE_XML, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="High")
        nodes = findings[0]["pathNodes"]
        assert len(nodes) == 2
        assert nodes[0] == {
            "fileName": "src/main/webapp/WEB-INF/jsp/productContent.jsp",
            "line": 85,
            "column": 20,
            "name": "getIntroduction",
            "type": "Source",
        }
        assert nodes[1]["type"] == "Sink"
        # snippet 不應被收進來（修漏洞用 codebase Read，不靠 snippet）
        for node in nodes:
            assert "snippet" not in node
            assert "code" not in node

    def test_no_filter_returns_all_findings(self, tmp_path):
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(SAMPLE_XML, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path))
        severities = sorted(f["severity"] for f in findings)
        assert severities == ["High", "Medium"]

    def test_filter_medium(self, tmp_path):
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(SAMPLE_XML, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="Medium")
        assert len(findings) == 1
        assert findings[0]["queryName"] == "Generic_Issue"

    def test_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            parse_xml_findings(str(tmp_path / "no-such.xml"))

    def test_chinese_locale_filter_high(self, tmp_path):
        """繁中 locale 的 CxSAST: Severity='高風險' 也要能用 severity='High' 過濾。"""
        xml_path = tmp_path / "report-zh.xml"
        xml_path.write_text(SAMPLE_XML_ZH, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="High")
        assert len(findings) == 1
        f = findings[0]
        assert f["queryName"] == "Relative_Path_Traversal"
        # 對外 severity 欄位應正規化為英文
        assert f["severity"] == "High"

    def test_chinese_locale_filter_medium(self, tmp_path):
        xml_path = tmp_path / "report-zh.xml"
        xml_path.write_text(SAMPLE_XML_ZH, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="Medium")
        assert len(findings) == 1
        assert findings[0]["queryName"] == "Some_Medium"
        assert findings[0]["severity"] == "Medium"

    def test_critical_severity_index_4(self, tmp_path):
        """SeverityIndex=4 應對應 Critical（部分 CxSAST 客製預設有此等級）。"""
        critical_xml = """<?xml version="1.0" encoding="utf-8"?>
<CxXMLResults>
  <Query id="999" name="Critical_Issue" cweId="0" Severity="嚴重" SeverityIndex="4">
    <Result FileName="c.java" Status="新的" Line="1" Severity="嚴重" SeverityIndex="4" state="0">
      <Path ResultId="r" PathId="1">
        <PathNode><FileName>c.java</FileName><Line>1</Line><Column>1</Column><Name>x</Name><Type/></PathNode>
      </Path>
    </Result>
  </Query>
</CxXMLResults>
"""
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(critical_xml, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="Critical")
        assert len(findings) == 1
        assert findings[0]["severity"] == "Critical"
        assert findings[0]["severityIndex"] == "4"

    def test_default_trims_path_to_source_and_sink(self, tmp_path):
        """預設只留 source（首節點）+ sink（末節點），避開長 path 撐爆 context。"""
        # 建一個 5 節點的 path
        long_xml = """<?xml version="1.0" encoding="utf-8"?>
<CxXMLResults>
  <Query id="1" name="Q" cweId="0" Severity="High" SeverityIndex="3">
    <Result FileName="a.java" Line="1" Severity="High" SeverityIndex="3" Status="New" state="0">
      <Path ResultId="r" PathId="1">
        <PathNode><FileName>a.java</FileName><Line>1</Line><Column>1</Column><Name>src</Name><Type>Source</Type></PathNode>
        <PathNode><FileName>a.java</FileName><Line>2</Line><Column>1</Column><Name>mid1</Name><Type/></PathNode>
        <PathNode><FileName>a.java</FileName><Line>3</Line><Column>1</Column><Name>mid2</Name><Type/></PathNode>
        <PathNode><FileName>a.java</FileName><Line>4</Line><Column>1</Column><Name>mid3</Name><Type/></PathNode>
        <PathNode><FileName>a.java</FileName><Line>5</Line><Column>1</Column><Name>sink</Name><Type>Sink</Type></PathNode>
      </Path>
    </Result>
  </Query>
</CxXMLResults>
"""
        xml_path = tmp_path / "long.xml"
        xml_path.write_text(long_xml, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path))
        nodes = findings[0]["pathNodes"]
        assert len(nodes) == 2
        assert nodes[0]["name"] == "src"
        assert nodes[1]["name"] == "sink"
        # 仍保留中間節點數的線索，方便決定要不要再開 verbose
        assert findings[0]["pathNodeCount"] == 5

    def test_full_path_returns_all_nodes(self, tmp_path):
        long_xml = """<?xml version="1.0" encoding="utf-8"?>
<CxXMLResults>
  <Query id="1" name="Q" cweId="0" Severity="High" SeverityIndex="3">
    <Result FileName="a.java" Line="1" Severity="High" SeverityIndex="3" Status="New" state="0">
      <Path ResultId="r" PathId="1">
        <PathNode><FileName>a.java</FileName><Line>1</Line><Column>1</Column><Name>src</Name><Type>Source</Type></PathNode>
        <PathNode><FileName>a.java</FileName><Line>2</Line><Column>1</Column><Name>mid1</Name><Type/></PathNode>
        <PathNode><FileName>a.java</FileName><Line>3</Line><Column>1</Column><Name>sink</Name><Type>Sink</Type></PathNode>
      </Path>
    </Result>
  </Query>
</CxXMLResults>
"""
        xml_path = tmp_path / "long.xml"
        xml_path.write_text(long_xml, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), full_path=True)
        nodes = findings[0]["pathNodes"]
        assert len(nodes) == 3
        assert [n["name"] for n in nodes] == ["src", "mid1", "sink"]
        assert findings[0]["pathNodeCount"] == 3

    def test_default_trim_keeps_short_paths_intact(self, tmp_path):
        """節點數 <= 2 時不需 trim，全部保留。"""
        xml_path = tmp_path / "report.xml"
        xml_path.write_text(SAMPLE_XML, encoding="utf-8")

        findings = parse_xml_findings(str(xml_path), severity="High")
        # SAMPLE_XML 的 High finding 有 2 個 PathNode，不應被 trim 成 0
        assert len(findings[0]["pathNodes"]) == 2
        assert findings[0]["pathNodeCount"] == 2
