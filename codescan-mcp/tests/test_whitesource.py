import io
import json
from pathlib import Path

import httpx
import pytest
import respx
from pypdf import PdfReader
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from codescan_mcp.providers.whitesource import WhitesourceProvider

API = "https://saas.whitesourcesoftware.com/api/v1.4"


def _make_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawString(72, 72, "dummy risk report")
    c.save()
    return buf.getvalue()


def _provider(tmp_path) -> WhitesourceProvider:
    (tmp_path / "token.txt").write_text("sh-web=PTOKEN-WEB\nsh-job=PTOKEN-JOB\n", encoding="utf-8")
    return WhitesourceProvider(work_dir=str(tmp_path), user_key="UK-123", api_url=API)


def test_read_token(tmp_path):
    p = _provider(tmp_path)
    assert p._read_token("sh-job") == "PTOKEN-JOB"
    with pytest.raises(KeyError):
        p._read_token("not-exist")


def test_stamp_outputs_dated_valid_pdf(tmp_path):
    src = tmp_path / "Report.pdf"
    src.write_bytes(_make_pdf())
    p = _provider(tmp_path)
    out = p._stamp(src)
    assert out.name.endswith("Report.pdf") and out.name[:8].isdigit()  # YYYYMMDD 前綴
    assert len(PdfReader(str(out)).pages) == 1                         # 仍為有效 PDF


def test_stamp_draws_time_not_path(tmp_path):
    """簽章只蓋時間、不蓋路徑（忠於原 Mend_signing_report.exe：其 dirname 來自裸檔名恆為空）。"""
    work = tmp_path / "PATHMARKER"
    work.mkdir()
    src = work / "Report.pdf"
    src.write_bytes(_make_pdf())
    p = WhitesourceProvider(work_dir=str(work), user_key="UK")
    out = p._stamp(src)
    text = "".join((page.extract_text() or "") for page in PdfReader(str(out)).pages)
    assert "dummy" in text            # 證明文字抽取有效（_make_pdf 畫的內容）
    assert "PATHMARKER" not in text   # 簽章不得含 work_dir 路徑片段


@respx.mock
async def test_report_calls_mend_and_writes_stamped(tmp_path):
    route = respx.post(API).mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Disposition": "attachment; filename*=UTF-8''SH-web_risk.pdf"},
            content=_make_pdf(),
        )
    )
    p = _provider(tmp_path)
    outputs = await p.report("sh-web")
    assert route.called
    sent = json.loads(route.calls.last.request.content)
    assert sent == {"requestType": "getProjectRiskReport", "userKey": "UK-123", "projectToken": "PTOKEN-WEB"}
    assert len(outputs) == 1
    out = Path(outputs[0])
    assert out.exists() and out.name.endswith("SH-web_risk.pdf") and out.name[:8].isdigit()


@respx.mock
async def test_report_raises_on_error_response(tmp_path):
    respx.post(API).mock(return_value=httpx.Response(200, json={"errorMessage": "bad token"}))
    p = _provider(tmp_path)
    with pytest.raises(RuntimeError, match="取報告失敗"):
        await p.report("sh-web")


# 樣本結構取自實打 getProjectAlertsByType（v1.4）的真實回應
_ALERTS_SAMPLE = {
    "alerts": [
        {
            "vulnerability": {
                "name": "CVE-2026-41844", "type": "CVE",
                "severity": "medium", "score": 4.2,
                "cvss3_severity": "high", "cvss3_score": 7.5,
                "url": "https://www.mend.io/vulnerability-database/CVE-2026-41844",
                "fixResolutionText": "Upgrade to version org.springframework:spring-webmvc:6.2.19",
                "topFix": {"fixResolution": "org.springframework:spring-webmvc:6.2.19"},
                "cweReferences": ["CWE-601"],
                "threatAssessment": {"epssPercentage": 0.134},
            },
            "library": {
                "groupId": "org.springframework", "artifactId": "spring-webmvc",
                "version": "7.0.7", "filename": "spring-webmvc-7.0.7.jar", "type": "Java",
            },
            "directDependency": False, "status": "OPEN", "alertUuid": "uuid-1",
        },
        {
            "vulnerability": {
                "name": "CVE-LOW-1", "severity": "low",
                "cvss3_severity": "low", "cvss3_score": 2.0,
                "url": "", "fixResolutionText": "", "cweReferences": [],
            },
            "library": {"filename": "foo.jar"},
            "status": "OPEN", "alertUuid": "uuid-2",
        },
    ]
}


@respx.mock
async def test_alerts_parses_cve_list(tmp_path):
    route = respx.post(API).mock(return_value=httpx.Response(200, json=_ALERTS_SAMPLE))
    p = _provider(tmp_path)
    rows = await p.alerts("sh-web")
    sent = json.loads(route.calls.last.request.content)
    assert sent["requestType"] == "getProjectAlertsByType"
    assert sent["alertType"] == "SECURITY_VULNERABILITY"
    assert sent["projectToken"] == "PTOKEN-WEB"
    assert len(rows) == 2
    r0 = rows[0]
    assert r0["cve"] == "CVE-2026-41844"
    assert r0["library"] == "org.springframework:spring-webmvc:7.0.7"   # Maven 座標
    assert r0["cvss3_severity"] == "high" and r0["cvss3_score"] == 7.5
    assert "6.2.19" in r0["fix"]
    assert r0["cwe"] == ["CWE-601"] and r0["epss"] == 0.134
    assert rows[1]["library"] == "foo.jar"   # 無 Maven 座標時退回 filename


@respx.mock
async def test_alerts_severity_filter(tmp_path):
    respx.post(API).mock(return_value=httpx.Response(200, json=_ALERTS_SAMPLE))
    p = _provider(tmp_path)
    rows = await p.alerts("sh-web", severities=["high"])
    assert [r["cve"] for r in rows] == ["CVE-2026-41844"]   # 只留 cvss3_severity=high


@respx.mock
async def test_alerts_raises_on_error_response(tmp_path):
    respx.post(API).mock(return_value=httpx.Response(200, json={"errorMessage": "bad token"}))
    p = _provider(tmp_path)
    with pytest.raises(RuntimeError, match="取 alert 失敗"):
        await p.alerts("sh-web")


async def test_report_uses_configured_proxy(tmp_path, monkeypatch):
    """Mend SaaS 為外部主機，report() 必須透過設定的 proxy 連線。"""
    from codescan_mcp.providers import whitesource as ws

    (tmp_path / "token.txt").write_text("sh-web=PTOKEN-WEB\n", encoding="utf-8")
    captured = {}

    class _FakeResp:
        headers = {"Content-Disposition": "attachment; filename*=UTF-8''R.pdf"}
        content = _make_pdf()

    class _FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, *a, **k):
            return _FakeResp()

    monkeypatch.setattr(ws.httpx, "AsyncClient", _FakeClient)
    p = WhitesourceProvider(
        work_dir=str(tmp_path), user_key="UK", proxy_url="http://fwgate.pcdc.com.tw:8080"
    )
    await p.report("sh-web")
    assert captured.get("proxy") == "http://fwgate.pcdc.com.tw:8080"


def test_stamp_outputs_only_first_page(tmp_path):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.drawString(72, 72, "page 1"); c.showPage()
    c.drawString(72, 72, "page 2"); c.showPage()
    c.save()
    src = tmp_path / "Multi.pdf"
    src.write_bytes(buf.getvalue())
    out = _provider(tmp_path)._stamp(src)
    assert len(PdfReader(str(out)).pages) == 1   # 忠於原 exe：只輸出第 0 頁


def test_list_projects(tmp_path):
    (tmp_path / "scan.txt").write_text(
        "# comment\nsh-web=cfg,scandir\nsh-job=cfg2,scandir2\n", encoding="utf-8"
    )
    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK")
    projects = p.list_projects()
    assert [x["name"] for x in projects] == ["sh-web", "sh-job"]
    assert projects[0] == {"name": "sh-web", "config": "cfg", "scan_dir": "scandir"}


def test_parse_keeps_scan_dir_when_legacy_war_column_present(tmp_path):
    """既有三欄 scan.txt（config,scan_dir,war）仍可用：MCP 只取 config+scan_dir，忽略 war 欄
    （war 欄由上層 skill 備料用）。"""
    (tmp_path / "scan.txt").write_text("sh-web=cfg,scandir,/some/x.war\n", encoding="utf-8")
    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK")
    assert p.list_projects()[0] == {"name": "sh-web", "config": "cfg", "scan_dir": "scandir"}


async def test_run_strips_proxy_and_raises(tmp_path, monkeypatch):
    import sys
    monkeypatch.setenv("HTTP_PROXY", "http://should-be-stripped:8080")
    monkeypatch.setenv("HTTPS_PROXY", "http://should-be-stripped:8080")
    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK")
    out = await p._run(
        [sys.executable, "-c",
         "import os; print('HTTP_PROXY' in os.environ or 'HTTPS_PROXY' in os.environ)"],
        cwd=tmp_path,
    )
    assert "False" in out                      # _run 已移除 proxy 環境變數
    with pytest.raises(RuntimeError):           # 非 0 returncode 拋 RuntimeError
        await p._run([sys.executable, "-c", "import sys; sys.exit(3)"], cwd=tmp_path)


async def test_run_resolves_command_via_which(tmp_path, monkeypatch):
    """_run 必須用 shutil.which 解析裸命令：Windows CreateProcess 不會用 PATHEXT
    解析，直接 spawn 裸 "mvn"（實為 mvn.cmd）會 WinError 2。"""
    from codescan_mcp.providers import whitesource as ws

    monkeypatch.setattr(
        ws.shutil, "which",
        lambda cmd: "/resolved/" + cmd if cmd == "faketool" else None,
    )
    captured = {}

    class _FakeProc:
        returncode = 0

        async def communicate(self):
            return (b"out", b"")

    async def fake_exec(*args, **kwargs):
        captured["args"] = args
        return _FakeProc()

    monkeypatch.setattr(ws.asyncio, "create_subprocess_exec", fake_exec)
    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK")
    await p._run(["faketool", "-x"], cwd=tmp_path)
    assert captured["args"][0] == "/resolved/faketool"   # 已解析為完整路徑，非裸名


async def test_run_raises_when_command_not_found(tmp_path, monkeypatch):
    from codescan_mcp.providers import whitesource as ws

    monkeypatch.setattr(ws.shutil, "which", lambda cmd: None)
    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK")
    with pytest.raises(FileNotFoundError, match="找不到"):
        await p._run(["nonexistent-cmd"], cwd=tmp_path)


async def test_scan_runs_agent_on_prepared_dir(tmp_path, monkeypatch):
    """scan 只對已備妥的資料夾跑 Unified Agent；build/解壓已移出 MCP（改由 skill 負責）。"""
    cfg = tmp_path / "scan-config" / "wss-SH-web.config"
    cfg.parent.mkdir()
    cfg.write_text("apiKey=x", encoding="utf-8")
    scan_dir = tmp_path / "temp" / "SmarterHome-web" / "WEB-INF" / "lib"
    scan_dir.mkdir(parents=True)
    (tmp_path / "scan.txt").write_text(f"sh-web={cfg},{scan_dir}\n", encoding="utf-8")

    p = WhitesourceProvider(work_dir=str(tmp_path), user_key="UK", agent_jar="agent.jar")
    calls = []

    async def fake_run(args, cwd):
        calls.append((list(args), str(cwd)))
        return "ok"

    monkeypatch.setattr(p, "_run", fake_run)
    out = await p.scan("sh-web")

    assert len(calls) == 1                                       # 只跑 agent，不再 mvn build
    agent_call = calls[0][0]
    assert agent_call[0] == p._java and "-jar" in agent_call     # java -jar agent
    assert str(tmp_path / "agent.jar") in agent_call             # 指向 work_dir 下的 jar
    assert "-c" in agent_call and str(cfg) in agent_call         # -c config
    assert "-d" in agent_call and str(scan_dir) in agent_call    # -d scan_dir
    assert "sh-web" in out
