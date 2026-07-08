"""WhiteSource / Mend provider — 純 Python 跨平台實作（取代 scan.bat / ws.bat / Mend_signing_report.exe）。"""

import asyncio
import io
import json
import os
import shutil
import time
from pathlib import Path

import httpx
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

MEND_API_URL = "https://saas.whitesourcesoftware.com/api/v1.4"

_PROXY_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")


class WhitesourceProvider:
    def __init__(
        self,
        work_dir: str,
        user_key: str,
        agent_jar: str = "wss-unified-agent.jar",
        api_url: str = MEND_API_URL,
        java_command: str = "java",
        proxy_url: str | None = None,
    ):
        self._work_dir = Path(work_dir)
        self._user_key = user_key
        self._agent_jar = agent_jar
        self._api_url = api_url
        self._java = java_command
        self._proxy_url = proxy_url

    def _read_token(self, project_name: str) -> str:
        token_file = self._work_dir / "token.txt"
        if not token_file.exists():
            raise FileNotFoundError(f"token.txt 不存在: {token_file}")
        for line in token_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, token = line.split("=", 1)
            if name.strip() == project_name:
                return token.strip()
        raise KeyError(f"token.txt 找不到專案: {project_name}")

    def _stamp(self, pdf_path: Path) -> Path:
        """在報告 PDF 第 0 頁蓋上時間戳；輸出只含該頁，檔名 YYYYMMDD<原檔名>（忠於原 Mend_signing_report.exe）。"""
        time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        packet = io.BytesIO()
        can = canvas.Canvas(packet, pagesize=letter)
        can.drawString(430, 740, time_str)
        # 原 Mend_signing_report.exe 第二行畫 os.path.dirname(裸檔名)，恆為空字串，
        # 視覺上只有時間。重寫版若畫 pdf_path.parent 會印出 work_dir 絕對路徑（外洩），
        # 故移除此行以忠於原 exe 的實際輸出。
        can.save()
        packet.seek(0)
        stamp = PdfReader(packet)
        src = PdfReader(str(pdf_path))
        writer = PdfWriter()
        writer.add_page(src.pages[0])              # 只輸出第 0 頁（忠於原 exe）
        writer.pages[0].merge_page(stamp.pages[0])  # 在 writer 擁有的頁上合併，避開 deprecation
        out = pdf_path.with_name(time.strftime("%Y%m%d") + pdf_path.name)
        with open(out, "wb") as f:
            writer.write(f)
        return out

    def _parse_scan_txt(self) -> list[dict]:
        scan_file = self._work_dir / "scan.txt"
        if not scan_file.exists():
            raise FileNotFoundError(f"scan.txt 不存在: {scan_file}")
        projects = []
        for line in scan_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, rest = line.split("=", 1)
            parts = [s.strip() for s in rest.split(",")]
            projects.append({
                "name": name.strip(),
                "config": parts[0] if len(parts) > 0 else "",
                "scan_dir": parts[1] if len(parts) > 1 else "",
            })
        return projects

    def list_projects(self) -> list[dict]:
        return self._parse_scan_txt()

    def _find_project(self, name: str) -> dict:
        for p in self._parse_scan_txt():
            if p["name"] == name:
                return p
        raise KeyError(f"scan.txt 找不到專案: {name}")

    async def _run(self, args: list[str], cwd) -> str:
        # 解析執行檔完整路徑：Windows 的 CreateProcess 不會用 PATHEXT 解析，
        # 直接 spawn 裸 "mvn"（實為 mvn.cmd）會 WinError 2；shutil.which 在 Windows
        # 找到 mvn.cmd / java.exe，Linux/Mac 回 /usr/bin/... 一體適用（與 sonarqube 一致）。
        exe = shutil.which(args[0])
        if exe is None:
            raise FileNotFoundError(
                f"找不到可執行檔（{args[0]}）；請確認已安裝且在 PATH 中"
                "（Windows 上 mvn 為 mvn.cmd，需可被 PATHEXT 解析）。"
            )
        args = [exe, *args[1:]]
        env = {k: v for k, v in os.environ.items() if k not in _PROXY_KEYS}
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env,
        )
        out, err = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(
                f"指令失敗 (exit {proc.returncode}): {' '.join(args)}\n"
                f"{err.decode('utf-8', errors='replace').strip()}"
            )
        return out.decode("utf-8", errors="replace")

    async def scan(self, projects: str) -> str:
        """對 scan.txt 列出的每個專案，以 Unified Agent 掃描已備妥的 scan_dir。

        備料（mvn 重建、解壓 WAR 到 scan_dir）屬專案/環境相關判斷，已移出 MCP，由
        上層 skill 在呼叫前完成；本方法只做跨專案一致的「掃這個資料夾」。
        """
        names = [p.strip() for p in projects.split(",") if p.strip()]
        results = []
        for name in names:
            proj = self._find_project(name)
            out = await self._run(
                [self._java, "-jar", str(self._work_dir / self._agent_jar),
                 "-c", proj["config"], "-d", proj["scan_dir"]],
                cwd=self._work_dir,
            )
            results.append(f"[{name}] {out.strip()}")
        return "\n".join(results)

    async def report(self, projects: str) -> list[str]:
        """對每個專案打 Mend getProjectRiskReport 取 PDF 並蓋時間戳；回傳簽章檔路徑清單。"""
        names = [p.strip() for p in projects.split(",") if p.strip()]
        outputs: list[str] = []
        # Mend SaaS 為外部主機，公司網路需走 proxy 才連得到（Unified Agent 亦使用同一
        # proxy）。proxy 由 config 注入（self._proxy_url）；trust_env=False 確保只用這個
        # 明確 proxy、不受環境變數干擾。
        async with httpx.AsyncClient(
            timeout=60.0, verify=False, trust_env=False, proxy=self._proxy_url
        ) as client:
            for name in names:
                token = self._read_token(name)
                payload = json.dumps({
                    "requestType": "getProjectRiskReport",
                    "userKey": self._user_key,
                    "projectToken": token,
                })
                resp = await client.post(
                    self._api_url,
                    headers={"Content-Type": "application/json"},
                    content=payload,
                )
                cd = resp.headers.get("Content-Disposition", "")
                if "filename*=UTF-8" not in cd:
                    raise RuntimeError(f"取報告失敗（{name}）: {resp.text[:500]}")
                filename = cd.split("filename*=UTF-8")[1][2:]  # 去掉開頭兩個單引號
                pdf_path = self._work_dir / filename
                pdf_path.write_bytes(resp.content)
                outputs.append(str(self._stamp(pdf_path)))
        return outputs

    async def alerts(self, projects: str, severities: list[str] | None = None) -> list[dict]:
        """對每個專案打 Mend getProjectAlertsByType (SECURITY_VULNERABILITY)，回傳正規化的逐筆 CVE 清單。

        Args:
            projects: 逗號分隔的專案名稱
            severities: 只保留這些嚴重度（小寫比對 cvss3_severity，缺則退回 severity）；None 表示全部
        Returns:
            每筆 dict：project / cve / severity / cvss3_severity / cvss2_score / cvss3_score /
            library（Maven 座標，無則 filename）/ direct_dependency / fix / cwe / epss / status / url / alert_uuid
        """
        names = [p.strip() for p in projects.split(",") if p.strip()]
        sev_filter = {s.lower() for s in severities} if severities else None
        rows: list[dict] = []
        # 同 report()：Mend SaaS 為外部主機需走 config 注入的 proxy；trust_env=False 不受環境干擾。
        async with httpx.AsyncClient(
            timeout=60.0, verify=False, trust_env=False, proxy=self._proxy_url
        ) as client:
            for name in names:
                token = self._read_token(name)
                payload = json.dumps({
                    "requestType": "getProjectAlertsByType",
                    "userKey": self._user_key,
                    "projectToken": token,
                    "alertType": "SECURITY_VULNERABILITY",
                })
                resp = await client.post(
                    self._api_url,
                    headers={"Content-Type": "application/json"},
                    content=payload,
                )
                data = resp.json()
                if "alerts" not in data:
                    raise RuntimeError(f"取 alert 失敗（{name}）: {resp.text[:500]}")
                for a in data["alerts"]:
                    v = a.get("vulnerability", {})
                    lib = a.get("library", {})
                    sev = (v.get("cvss3_severity") or v.get("severity") or "").lower()
                    if sev_filter is not None and sev not in sev_filter:
                        continue
                    gav = ":".join(
                        x for x in (lib.get("groupId"), lib.get("artifactId"), lib.get("version")) if x
                    ) or lib.get("filename", "")
                    rows.append({
                        "project": name,
                        "cve": v.get("name", ""),
                        "severity": v.get("severity", ""),
                        "cvss3_severity": v.get("cvss3_severity", ""),
                        "cvss2_score": v.get("score"),
                        "cvss3_score": v.get("cvss3_score"),
                        "library": gav,
                        "direct_dependency": a.get("directDependency"),
                        "fix": v.get("fixResolutionText", ""),
                        "cwe": v.get("cweReferences", []),
                        "epss": (v.get("threatAssessment") or {}).get("epssPercentage"),
                        "status": a.get("status", ""),
                        "url": v.get("url", ""),
                        "alert_uuid": a.get("alertUuid", ""),
                    })
        return rows
