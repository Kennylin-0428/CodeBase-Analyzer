"""Codescan MCP Server — 跨平台掃描工具（Checkmarx / SonarQube / WhiteSource）的 MCP 進入點。"""

import json
import os
from pathlib import Path
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from codescan_mcp.config import load_config, AppConfig
from codescan_mcp.http_client import create_client, create_unauthenticated_client
from codescan_mcp.providers.checkmarx import (
    CheckmarxProvider,
    extract_source_type,
    parse_xml_findings,
)
from codescan_mcp.providers.sonarqube import SonarQubeProvider
from codescan_mcp.providers.whitesource import WhitesourceProvider

mcp = FastMCP("codescan-mcp")

# --- 設定與 Provider 的 lazy init ---

_config: AppConfig | None = None
_checkmarx: CheckmarxProvider | None = None
_sonarqube: SonarQubeProvider | None = None
_whitesource: WhitesourceProvider | None = None


def _get_config() -> AppConfig:
    global _config
    if _config is None:
        config_path = os.environ.get(
            "CODESCAN_MCP_CONFIG",
            str(Path(__file__).parent.parent.parent / "config.yaml"),
        )
        _config = load_config(config_path)
    return _config


def _get_checkmarx() -> CheckmarxProvider:
    global _checkmarx
    if _checkmarx is None:
        cfg = _get_config()
        if cfg.checkmarx is None:
            raise RuntimeError(
                "checkmarx 未設定：config.yaml 缺少 checkmarx section（請參考 config.example.yaml）"
            )
        username = os.environ.get("CX_USERNAME")
        password = os.environ.get("CX_PASSWORD")
        missing = [k for k, v in (("CX_USERNAME", username), ("CX_PASSWORD", password)) if not v]
        if missing:
            raise RuntimeError(
                f"checkmarx 未設定：環境變數 {', '.join(missing)} 未傳入 MCP server。"
                " 請於啟動 Claude Code 前 export，或在 MCP server 設定中加 env 欄位。"
            )
        client = create_unauthenticated_client(base_url=cfg.checkmarx.baseUrl)
        _checkmarx = CheckmarxProvider(
            client=client,
            username=username,
            password=password,
            client_id=cfg.checkmarx.clientId,
            client_secret=cfg.checkmarx.clientSecret.get_secret_value(),
            scope=cfg.checkmarx.scope,
        )
    return _checkmarx


def _get_sonarqube() -> SonarQubeProvider:
    global _sonarqube
    if _sonarqube is None:
        cfg = _get_config()
        if cfg.sonarqube is None:
            raise RuntimeError(
                "sonarqube 未設定：config.yaml 缺少 sonarqube section"
                "（請參考 config.example.yaml）"
            )
        raw_token = cfg.sonarqube.token.get_secret_value()
        # client 工廠依 Task 0 結果二擇一（只影響 HTTP auth header，不影響 scan）：
        #   Task 0 = Bearer 200 → create_client（Bearer，下行，預設）
        #   Task 0 = Bearer 401 → 改用 Task 0.5 新增的 create_client_with_basic_auth：
        #       from codescan_mcp.http_client import create_client_with_basic_auth
        #       client = create_client_with_basic_auth(cfg.sonarqube.baseUrl, raw_token)
        client = create_client(
            base_url=cfg.sonarqube.baseUrl,
            token=raw_token,
        )
        _sonarqube = SonarQubeProvider(
            client,
            token=raw_token,   # raw token 給 scan 組 mvn 旗標（與 client header 解耦，見 spec §6.5）
            mvn_command=cfg.sonarqube.mvnCommand,
            poll_interval_s=cfg.sonarqube.pollIntervalSeconds,
        )
    return _sonarqube


def _get_whitesource() -> WhitesourceProvider:
    global _whitesource
    if _whitesource is None:
        cfg = _get_config()
        if cfg.whitesource is None:
            raise RuntimeError("whitesource 未設定：config.yaml 缺少 whitesource section")
        _whitesource = WhitesourceProvider(
            work_dir=cfg.whitesource.workDir,
            user_key=cfg.whitesource.userKey.get_secret_value(),
            agent_jar=cfg.whitesource.agentJar,
            api_url=cfg.whitesource.apiUrl,
            java_command=cfg.whitesource.javaCommand,
            proxy_url=cfg.proxy.url if cfg.proxy else None,
        )
    return _whitesource


# =====================
# Checkmarx Tools
# =====================


@mcp.tool()
async def checkmarx_list_projects(
    project_name: str | None = None,
    team_id: int | None = None,
) -> str:
    """列出 Checkmarx 專案，可選依名稱或 team 過濾。

    Args:
        project_name: 專案名稱過濾（可選）
        team_id: Team ID 過濾（可選）
    """
    provider = _get_checkmarx()
    projects = await provider.list_projects(project_name=project_name, team_id=team_id)
    lines = []
    for p in projects:
        lines.append(f"- [{p['id']}] {p['name']} (team={p.get('teamId', '?')})")
    return "\n".join(lines) if lines else "查無專案"


@mcp.tool()
async def checkmarx_get_project(project_id: int) -> str:
    """取得 Checkmarx 單一專案詳情，包含掃描來源類型（掃描模式 / 上傳方式）。

    回傳的 sourceType 代表此專案的原始碼來源設定:
    - local: 本地上傳 zip
    - git / svn / sourceControl / sharedFolder: 由 Checkmarx 從遠端拉取

    當需要判斷一個 Checkmarx 專案是用本地 zip 還是 git/svn 等遠端方式掃描時，請使用此 tool。

    Args:
        project_id: 專案 ID
    """
    provider = _get_checkmarx()
    p = await provider.get_project(project_id)
    return (
        f"- id: {p['id']}\n"
        f"- name: {p['name']}\n"
        f"- teamId: {p.get('teamId', '?')}\n"
        f"- isPublic: {p.get('isPublic', '?')}\n"
        f"- createdDate: {p.get('createdDate', '?')}\n"
        f"- sourceType: {extract_source_type(p)}"
    )


@mcp.tool()
async def checkmarx_upload_zip(project_id: int, zip_path: str) -> str:
    """上傳 zip 原始碼到指定 Checkmarx 專案（local 模式）。

    Args:
        project_id: 專案 ID
        zip_path: zip 檔絕對路徑
    """
    provider = _get_checkmarx()
    status = await provider.upload_zip(project_id, zip_path)
    return f"上傳成功 (status={status})"


@mcp.tool()
async def checkmarx_create_scan(
    project_id: int,
    is_incremental: bool = False,
    is_public: bool = True,
    force_scan: bool = True,
    comment: str = "triggered by API",
) -> str:
    """觸發 Checkmarx SAST 掃描。

    Args:
        project_id: 專案 ID
        is_incremental: 是否增量掃描（預設 False）
        is_public: 是否設為 public scan（預設 True）
        force_scan: 強制掃描（預設 True）
        comment: 掃描備註
    """
    provider = _get_checkmarx()
    result = await provider.create_scan(
        project_id,
        is_incremental=is_incremental,
        is_public=is_public,
        force_scan=force_scan,
        comment=comment,
    )
    return f"掃描已觸發: scan_id={result['id']}"


@mcp.tool()
async def checkmarx_list_scans(
    project_id: int | None = None,
    last: int | None = None,
    scan_status: str | None = None,
) -> str:
    """列出 Checkmarx 掃描歷史，可依 project / 數量 / 狀態過濾。回傳依 id 由新到舊。

    要找某專案最新一筆掃描時，搭配 project_id + last=1 使用。

    Args:
        project_id: 專案 ID 過濾（可選）
        last: 取最近 N 筆（可選）
        scan_status: 狀態過濾，合法值 New / PreScan / Queued / Scanning / PostScan / Finished / Canceled / Failed（可選）
    """
    provider = _get_checkmarx()
    scans = await provider.list_scans(
        project_id=project_id, last=last, scan_status=scan_status
    )
    if not scans:
        return "查無掃描記錄"
    lines = []
    for s in scans:
        scan_id = s.get("id", "?")
        status = s.get("status", {}).get("name", "?")
        started = s.get("dateAndTime", {}).get("startedOn", "?")
        finished = s.get("dateAndTime", {}).get("finishedOn", "?")
        proj = s.get("project", {})
        proj_label = f"project={proj.get('id', '?')}({proj.get('name', '?')})"
        lines.append(
            f"- [{scan_id}] {status} | {proj_label} | 開始: {started} | 結束: {finished}"
        )
    return "\n".join(lines)


@mcp.tool()
async def checkmarx_get_scan(scan_id: int) -> str:
    """查詢 Checkmarx 掃描的狀態（適用於進行中或結束）。

    Args:
        scan_id: 掃描 ID
    """
    provider = _get_checkmarx()
    s = await provider.get_scan(scan_id)
    status_name = s.get("status", {}).get("name", "?")
    started = s.get("dateAndTime", {}).get("startedOn", "?")
    finished = s.get("dateAndTime", {}).get("finishedOn", "?")
    return f"狀態: {status_name}, 開始: {started}, 結束: {finished}"


@mcp.tool()
async def checkmarx_get_scan_queue(scan_id: int) -> str:
    """查詢 Checkmarx 掃描的進度（適用於進行中）。掃描已結束時 queue 條目被釋放，回傳結束訊息。

    Args:
        scan_id: 掃描 ID
    """
    provider = _get_checkmarx()
    q = await provider.get_scan_queue(scan_id)
    if q.get("queue_released"):
        return "狀態: queue 已釋放（離開排程佇列，終止狀態請改用 checkmarx_get_scan）"
    stage = q.get("stage", {}).get("value", "?")
    percent = q.get("totalPercent", "?")
    return f"狀態: {stage}, 進度: {percent}%"


@mcp.tool()
async def checkmarx_parse_xml_report(
    xml_path: str,
    severity: str | None = None,
    full_path: bool = False,
) -> str:
    """Stream-parse 本地的 CxSAST XML 報告檔，依 severity 過濾後回 JSON。

    用於避開 PDF 解析撐爆 context 的問題。前置作業：先用 checkmarx_create_report
    (report_type="XML") + checkmarx_download_report 把報告下載到本地，再餵此 tool。

    回傳的 finding 含 queryName、cweId、severity、檔名、行號、status、deepLink、
    pathNodes（預設只留 source + sink）、pathNodeCount（原始節點總數），不含 code
    snippet。要看完整 source-to-sink 流程時傳 full_path=True。

    Args:
        xml_path: XML 報告檔的絕對路徑
        severity: 過濾條件（Information / Low / Medium / High），None 表示全部
        full_path: True 時保留完整 pathNodes，預設 False 只回 source + sink
    """
    findings = parse_xml_findings(
        xml_path, severity=severity, full_path=full_path
    )
    if not findings:
        return "查無符合條件的 finding"
    import json
    return json.dumps(findings, ensure_ascii=False, indent=2)


@mcp.tool()
async def checkmarx_get_scan_statistics(scan_id: int) -> str:
    """取得 Checkmarx 掃描結果的高/中/低風險統計。

    Args:
        scan_id: 掃描 ID
    """
    provider = _get_checkmarx()
    s = await provider.get_scan_statistics(scan_id)
    return (
        f"高: {s.get('highSeverity', 0)}, "
        f"中: {s.get('mediumSeverity', 0)}, "
        f"低: {s.get('lowSeverity', 0)}, "
        f"資訊: {s.get('infoSeverity', 0)}"
    )


@mcp.tool()
async def checkmarx_create_report(scan_id: int, report_type: str = "PDF") -> str:
    """註冊 Checkmarx 掃描報告產生。

    Args:
        scan_id: 掃描 ID
        report_type: 報告格式（PDF / RTF / CSV / XML）
    """
    provider = _get_checkmarx()
    result = await provider.create_report(scan_id, report_type=report_type)
    return f"報告已註冊: report_id={result['reportId']}"


@mcp.tool()
async def checkmarx_get_report_status(report_id: int) -> str:
    """查詢 Checkmarx 報告產生狀態（InProcess / Created / Failed）。

    Args:
        report_id: 報告 ID
    """
    provider = _get_checkmarx()
    s = await provider.get_report_status(report_id)
    return f"狀態: {s.get('status', {}).get('value', '?')}"


@mcp.tool()
async def checkmarx_download_report(report_id: int, save_path: str) -> str:
    """下載 Checkmarx 報告至本地路徑。

    Args:
        report_id: 報告 ID
        save_path: 儲存的絕對路徑
    """
    provider = _get_checkmarx()
    result = await provider.download_report(report_id, save_path)
    return f"已下載至: {result}"


# =====================
# SonarQube Tools
# =====================


@mcp.tool()
async def sonarqube_scan(
    project_path: Annotated[str, Field(description="被掃描的 Maven 專案在本機的絕對路徑（含 pom.xml）")],
    project_key: Annotated[str, Field(description='SonarQube 上的專案 key，例如 "madp4"')],
    skip_tests: Annotated[bool, Field(description="是否跳過 test code 編譯（預設 True，用 -Dmaven.test.skip=true 避免首次掃描因 test 編譯失敗）")] = True,
    wait: Annotated[bool, Field(description="是否阻塞等到 server 分析完成再回傳（預設 True）")] = True,
    timeout_s: Annotated[int, Field(description="等待 server 分析的逾時秒數（預設 1800）")] = 1800,
    sources: Annotated[str, Field(description="原始碼目錄（預設 src/main/java）")] = "src/main/java",
    java_binaries: Annotated[str, Field(description="編譯後的 class 目錄（預設 target/classes）")] = "target/classes",
    source_encoding: Annotated[str, Field(description="原始碼編碼（預設 UTF-8）")] = "UTF-8",
    extra_args: Annotated[list[str] | None, Field(description="附加給 mvn 的旗標，原樣接在指令尾端")] = None,
) -> str:
    """觸發一次 SonarQube 程式碼掃描：對指定 Maven 專案執行 `mvn clean package sonar:sonar`，
    上傳分析結果到 SonarQube server，預設阻塞等到 server 分析完成。

    何時用：使用者想「掃描/分析程式碼品質」「跑 SonarQube」「更新 SonarQube 報告」時。
    掃完通常接著用 sonarqube_summary 看結果。
    （SonarQube＝程式碼品質/靜態分析；若是 SAST 弱點掃描請改用 checkmarx_* 工具。）"""
    result = await _get_sonarqube().scan(
        project_path=project_path, project_key=project_key,
        skip_tests=skip_tests, wait=wait, timeout_s=timeout_s,
        sources=sources, java_binaries=java_binaries,
        source_encoding=source_encoding, extra_args=extra_args,
    )
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_task_status(
    task_id: Annotated[str, Field(description="SonarQube 背景分析工作的 id（從 scan 結果或 mvn log 取得）")],
) -> str:
    """用 task id 查一筆 SonarQube 背景分析工作的處理狀態（SUCCESS / IN_PROGRESS / FAILED / CANCELED）。

    何時用：除錯——某次分析卡住、或想單獨查某個 task 時。一般觸發掃描請直接用 sonarqube_scan（已內含輪詢等待）。"""
    result = await _get_sonarqube().task_status(task_id)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_measures(
    project_key: Annotated[str, Field(description='SonarQube 專案 key，例如 "madp4"')],
    metrics: Annotated[list[str] | None, Field(description='要查的指標 key 清單（如 ["bugs","coverage","ncloc"]）；None 時取 18 個常用指標')] = None,
) -> str:
    """查 SonarQube 專案的量化指標數字：bug / vulnerability / code smell 數、coverage 覆蓋率、
    重複率、程式碼行數 ncloc、技術債 sqale_index、各項 rating 等。

    何時用：使用者只要特定指標數字（「coverage 多少」「幾個 bug」「技術債多少」）時。
    想要含 issue 分組的整體品質概況請改用 sonarqube_summary。"""
    result = await _get_sonarqube().measures(project_key, metrics=metrics)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_issues(
    project_key: Annotated[str, Field(description='SonarQube 專案 key，例如 "madp4"')],
    severities: Annotated[list[str] | None, Field(description='依嚴重度篩選（如 ["BLOCKER","CRITICAL","MAJOR"]）；None 表示全部')] = None,
    types: Annotated[list[str] | None, Field(description='依類型篩選（如 ["BUG","VULNERABILITY","CODE_SMELL"]）；None 表示全部')] = None,
    resolved: Annotated[bool, Field(description="是否包含已解決的 issue（預設 False，只看未解決）")] = False,
    save_to: Annotated[str | None, Field(description="把結果另存成 JSON 的路徑（之後可給 sonarqube_diff 做掃描前後比對）；None 表示不存檔")] = None,
) -> str:
    """列出 SonarQube 專案的實際 issue 清單——逐筆的 bug / vulnerability / code smell，
    含規則、嚴重度、檔案位置；自動分頁（上限 10000 筆），可依 severity / type 篩選、save_to 存檔。

    何時用：使用者想看「有哪些 issue / bug / code smell」「列出所有 critical 問題」「匯出 issue 清單」時。
    只要數量摘要、不需逐筆清單，請改用 sonarqube_summary。"""
    result = await _get_sonarqube().issues(
        project_key, severities=severities, types=types,
        resolved=resolved, save_to=save_to,
    )
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_quality_gate(
    project_key: Annotated[str, Field(description='SonarQube 專案 key，例如 "madp4"')],
) -> str:
    """查 SonarQube 專案的 Quality Gate（品質門檻）是否通過，以及未通過時是哪些條件不合格。

    何時用：使用者問「品質有沒有過」「Quality Gate 過了嗎」「這版能不能 release / 合不合格」時。"""
    result = await _get_sonarqube().quality_gate(project_key)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_summary(
    project_key: Annotated[str, Field(description='SonarQube 專案 key，例如 "madp4"')],
    severities: Annotated[list[str] | None, Field(description='只統計這些嚴重度的 issue（如 ["BLOCKER","CRITICAL"]）；None 表示全部')] = None,
    save_to: Annotated[str | None, Field(description="把完整摘要另存成 JSON 的路徑；None 表示不存檔")] = None,
) -> str:
    """取得 SonarQube 專案的整體程式碼品質概況——一次彙整指標摘要（bug、弱點、code smell 數量）、
    issue 依規則與檔案分組統計、以及 Quality Gate 狀態。

    何時用：使用者想「看程式碼品質」「這專案有哪些問題」「SonarQube 概況/報告」「品質如何」時，
    這是 SonarQube 品質檢視的首選入口；比起分別呼叫 measures / issues / quality_gate，這個一次拿齊。
    （SonarQube＝程式碼品質；SAST 弱點掃描請用 checkmarx_*。）"""
    result = await _get_sonarqube().summary(
        project_key, severities=severities, save_to=save_to,
    )
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
async def sonarqube_diff(
    current_path: Annotated[str, Field(description="這次（較新）的 issues JSON 路徑，sonarqube_issues 用 save_to 存的")],
    baseline_path: Annotated[str, Field(description="基準（較舊）的 issues JSON 路徑")],
) -> str:
    """比對兩份 issues JSON（先前用 sonarqube_issues 的 save_to 存的），找出新增與已修復的 issue
    （以 rule + 檔案 + 行 + 訊息 為比對 key）。

    何時用：使用者想知道「這次掃描比上次多/少了哪些問題」「有沒有引入新問題 / regression」「修掉了哪些 issue」時。"""
    result = await _get_sonarqube().diff(current_path, baseline_path)
    return json.dumps(result, ensure_ascii=False, indent=2)


# =====================
# WhiteSource Tools
# =====================


@mcp.tool()
async def whitesource_list_projects() -> str:
    """列出 WhiteSource/Mend 可掃描的專案清單（讀 scan.txt）。"""
    projects = _get_whitesource().list_projects()
    return "\n".join(f"- {p['name']}" for p in projects) or "無可掃描專案"


@mcp.tool()
async def whitesource_scan(projects: str) -> str:
    """執行 WhiteSource/Mend SCA 弱掃：對 scan.txt 指定的 scan_dir 跑 Unified Agent。自動 unset proxy。

    掃描前的備料（mvn 重建、解壓 WAR 取出 lib）需由上層 skill 先完成；本工具只負責「掃資料夾」。

    Args:
        projects: 逗號分隔的專案名稱，例如 "sh-web,sh-job"
    """
    return await _get_whitesource().scan(projects)


@mcp.tool()
async def whitesource_report(projects: str) -> str:
    """產生 Mend 風險報告 PDF 並蓋上時間戳（取代舊 Mend_signing_report.exe）。

    Args:
        projects: 逗號分隔的專案名稱，例如 "sh-web,sh-job"
    """
    paths = await _get_whitesource().report(projects)
    return "已產生簽章報告:\n" + "\n".join(paths)


@mcp.tool()
async def whitesource_alerts(
    projects: str,
    severities: list[str] | None = None,
    save_to: str | None = None,
) -> str:
    """取得 WhiteSource/Mend 專案的逐筆 CVE 安全漏洞清單（getProjectAlertsByType, SECURITY_VULNERABILITY）。

    每筆含 CVE / 受影響 library（Maven 座標）/ 嚴重度 / CVSS3 分數 / 修復版本 / 直接或間接依賴。

    Args:
        projects: 逗號分隔的專案名稱，例如 "sh-web,sh-job"
        severities: 只保留這些嚴重度（如 ["high","critical"]，比對 cvss3_severity）；None 表示全部
        save_to: 把完整清單另存 JSON 的絕對路徑；None 表示不存檔
    """
    rows = await _get_whitesource().alerts(projects, severities)
    if not rows:
        return "無符合條件的 CVE 漏洞 alert"
    by_sev: dict[str, int] = {}
    for r in rows:
        key = (r.get("cvss3_severity") or r.get("severity") or "unknown").lower()
        by_sev[key] = by_sev.get(key, 0) + 1
    order = ["critical", "high", "medium", "low"]
    parts = [f"{s} {by_sev[s]}" for s in order if s in by_sev]
    parts += [f"{k} {v}" for k, v in by_sev.items() if k not in order]
    lines = [f"共 {len(rows)} 筆 CVE（{' / '.join(parts)}）"]
    for r in rows:
        sev = r.get("cvss3_severity") or r.get("severity") or "?"
        fix = r.get("fix") or "(無修復資訊)"
        direct = "direct" if r.get("direct_dependency") else "transitive"
        lines.append(f"- [{sev} {r.get('cvss3_score')}] {r['cve']}  {r['library']} ({direct}) → {fix}")
    out = "\n".join(lines)
    if save_to:
        Path(save_to).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        out += f"\n\n完整清單已存：{save_to}"
    return out


# =====================
# Entry point
# =====================

if __name__ == "__main__":
    mcp.run(transport="stdio")
