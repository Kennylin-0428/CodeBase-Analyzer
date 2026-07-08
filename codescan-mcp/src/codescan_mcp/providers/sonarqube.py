"""SonarQube Community Server Provider — REST API + mvn 觸發掃描。"""

import asyncio
import datetime
import json
import pathlib
import re
import shutil
import time
from collections import Counter

import httpx

# httpx ReadTimeout 重試的退避秒數（具名常數，避免與 _poll_s 輪詢間隔混淆）
_TIMEOUT_RETRY_DELAY_S = 5

_TASK_ID_PATTERN = re.compile(r"task\?id=([a-f0-9-]{36})")

# SonarQube token：sqp_（project analysis）/ squ_（user）/ sqa_（global analysis）
_TOKEN_MASK_RE = re.compile(r"sq[apu]_[0-9a-zA-Z]+")


def _parse_task_id_from_log(log: str) -> str | None:
    m = _TASK_ID_PATTERN.search(log)
    return m.group(1) if m else None


def _mask_tokens(text: str) -> str:
    """把 SonarQube token 遮成 ***，用於寫 log / 組例外訊息 / 回傳前。"""
    return _TOKEN_MASK_RE.sub("***", text)


_DEFAULT_METRICS = [
    "bugs", "vulnerabilities", "code_smells", "security_hotspots",
    "coverage", "duplicated_lines_density", "ncloc", "sqale_index",
    "reliability_rating", "security_rating", "sqale_rating",
    "security_review_rating", "lines", "statements", "classes",
    "files", "functions", "comment_lines_density",
]


class SonarQubeError(Exception):
    """SonarQube provider 通用例外基底。"""


class SonarQubeAuthError(SonarQubeError):      # 401
    pass


class SonarQubeForbiddenError(SonarQubeError):  # 403
    pass


class SonarQubeNotFoundError(SonarQubeError):   # 404
    pass


class SonarQubeTaskFailedError(SonarQubeError):
    pass


class SonarQubeScanError(SonarQubeError):
    pass


class SonarQubeProvider:
    """SonarQube REST API + mvn 觸發 wrapper。"""

    def __init__(
        self,
        client: httpx.AsyncClient,
        token: str,
        mvn_command: str = "mvn",
        poll_interval_s: int = 5,
    ) -> None:
        self._client = client
        self._token = token   # raw token：scan 組 mvn 旗標用，與 client 的 auth header 解耦
        self._mvn = mvn_command
        self._poll_s = poll_interval_s

    async def _http(self, method: str, path: str, **kwargs) -> dict:
        """統一呼叫包裝：注入錯誤翻譯 + retry once on timeout。"""
        try:
            r = await self._client.request(method, path, **kwargs)
        except httpx.ReadTimeout:
            await asyncio.sleep(_TIMEOUT_RETRY_DELAY_S)
            r = await self._client.request(method, path, **kwargs)

        if r.status_code == 401:
            raise SonarQubeAuthError(
                "SonarQube 401：token 無效或過期。請檢查環境變數 SONARQUBE_TOKEN。"
            )
        if r.status_code == 403:
            raise SonarQubeForbiddenError(f"SonarQube 403 {method} {path}（權限不足）")
        if r.status_code == 404:
            params = kwargs.get("params", {})
            resource_key = (
                params.get("component")
                or params.get("componentKeys")
                or params.get("projectKey")
            )
            suffix = f" ({next(k for k in ('component', 'componentKeys', 'projectKey') if params.get(k))}={resource_key})" if resource_key else ""
            raise SonarQubeNotFoundError(f"SonarQube 404 {method} {path}{suffix}")
        if r.status_code >= 400:
            raise SonarQubeError(
                f"SonarQube {r.status_code} {method} {path}: {r.text[:200]}"
            )
        if r.headers.get("content-type", "").startswith("application/json"):
            return r.json()
        return {"raw": r.text}

    async def task_status(self, task_id: str) -> dict:
        """查 `/api/ce/task?id=<task_id>`，回傳 task 物件本身（已去 task 外層）。"""
        r = await self._http("GET", "/api/ce/task", params={"id": task_id})
        return r["task"]

    async def measures(
        self,
        project_key: str,
        metrics: list[str] | None = None,
    ) -> dict:
        return await self._http(
            "GET", "/api/measures/component",
            params={
                "component": project_key,
                "metricKeys": ",".join(metrics or _DEFAULT_METRICS),
            },
        )

    async def quality_gate(self, project_key: str) -> dict:
        return await self._http(
            "GET", "/api/qualitygates/project_status",
            params={"projectKey": project_key},
        )

    async def issues(
        self,
        project_key: str,
        severities: list[str] | None = None,
        types: list[str] | None = None,
        resolved: bool = False,
        save_to: str | None = None,
    ) -> dict:
        params: dict = {
            "componentKeys": project_key,
            "resolved": "true" if resolved else "false",
            "ps": 500,
        }
        if severities:
            params["severities"] = ",".join(severities)
        if types:
            params["types"] = ",".join(types)

        items: list = []
        total = 0
        page = 1
        while True:
            params["p"] = page
            r = await self._http("GET", "/api/issues/search", params=params)
            total = r.get("total", 0)
            chunk = r.get("issues", [])
            items.extend(chunk)
            if not chunk or len(items) >= total or len(items) >= 10000:
                break
            page += 1

        truncated = len(items) >= 10000 and total > 10000

        saved_to = None
        if save_to:
            p = pathlib.Path(save_to)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(
                json.dumps(
                    {"issues": items, "total": total, "fetched_count": len(items)},
                    ensure_ascii=False, indent=2,
                ),
                encoding="utf-8",
            )
            saved_to = str(p)

        return {
            "issues": items,
            "fetched_count": len(items),
            "total": total,
            "truncated": truncated,
            "saved_to": saved_to,
        }

    async def summary(
        self,
        project_key: str,
        severities: list[str] | None = None,
        save_to: str | None = None,
    ) -> dict:
        # 並行抓 3 個來源（measures/issues/QG）；hotspots 之後序列抓並容錯 403
        measures_r, issues_r, qg_r = await asyncio.gather(
            self.measures(project_key),
            self.issues(project_key, severities=severities),
            self.quality_gate(project_key),
        )

        hotspots_unavailable = False
        try:
            await self._http(
                "GET", "/api/hotspots/search",
                params={"projectKey": project_key, "ps": 500, "p": 1},
            )
        except SonarQubeForbiddenError:
            # 只容錯 403（權限不足，Project Analysis Token 打 hotspots 會 403）；
            # 401 / 404 / 500 等仍往外拋，不靜默吞（spec §7）
            hotspots_unavailable = True

        measures_map = {
            m["metric"]: m.get("value", "")
            for m in measures_r.get("component", {}).get("measures", [])
        }

        issues_items = issues_r["issues"]
        by_rule_counter: Counter = Counter()
        rule_meta: dict[str, dict] = {}
        for x in issues_items:
            rule = x["rule"]
            by_rule_counter[rule] += 1
            rule_meta.setdefault(rule, {"severity": x.get("severity"), "type": x.get("type")})
        by_rule = [
            {"rule": r, "count": c, **rule_meta[r]}
            for r, c in by_rule_counter.most_common()
        ]

        by_file_counter: Counter = Counter(
            x.get("component", "").split(":", 1)[-1] for x in issues_items
        )
        by_file_top = [{"file": f, "count": c} for f, c in by_file_counter.most_common(20)]

        by_sev: Counter = Counter(x.get("severity", "?") for x in issues_items)

        result = {
            "measures": measures_map,
            "quality_gate": qg_r.get("projectStatus", {}),
            "issues_by_rule": by_rule,
            "issues_by_file_top": by_file_top,
            "issues_by_severity": dict(by_sev),
            "issues_total": issues_r["total"],
            "hotspots_unavailable": hotspots_unavailable,
            "saved_to": None,
        }

        if save_to:
            p = pathlib.Path(save_to)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            result["saved_to"] = str(p)

        return result

    async def diff(self, current_path: str, baseline_path: str) -> dict:
        def load(p: str) -> list[dict]:
            return json.loads(pathlib.Path(p).read_text(encoding="utf-8")).get("issues", [])

        def fingerprint(x: dict) -> tuple:
            return (x.get("rule"), x.get("component"), x.get("line"), x.get("message"))

        baseline_items = load(baseline_path)
        current_items = load(current_path)

        baseline_fp = {fingerprint(x): x for x in baseline_items}
        current_fp = {fingerprint(x): x for x in current_items}

        new_set = current_fp.keys() - baseline_fp.keys()
        resolved_set = baseline_fp.keys() - current_fp.keys()
        unchanged_set = current_fp.keys() & baseline_fp.keys()

        return {
            "new": [current_fp[k] for k in new_set],
            "resolved": [baseline_fp[k] for k in resolved_set],
            "unchanged_count": len(unchanged_set),
            "baseline_total": len(baseline_items),
            "current_total": len(current_items),
        }

    async def _wait_for_task(self, task_id: str, timeout_s: int, dashboard_url: str) -> dict:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            task = await self.task_status(task_id)
            status = task.get("status")
            if status in ("SUCCESS", "FAILED", "CANCELED"):
                return task
            await asyncio.sleep(self._poll_s)
        raise asyncio.TimeoutError(
            f"task {task_id} did not finish within {timeout_s}s。"
            f"可到 SonarQube UI 查看：{dashboard_url}"
        )

    async def scan(
        self,
        project_path: str,
        project_key: str,
        skip_tests: bool = True,
        wait: bool = True,
        timeout_s: int = 1800,
        sources: str = "src/main/java",
        java_binaries: str = "target/classes",
        source_encoding: str = "UTF-8",
        extra_args: list[str] | None = None,
    ) -> dict:
        log_dir = pathlib.Path(project_path) / "sonar-report"
        log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        log_path = log_dir / f"scan-{ts}.log"

        base_url = str(self._client.base_url).rstrip("/")
        # 直接用建構式注入的 raw token，不從 client header 反解
        # （Basic 模式 header 無 "Bearer " 前綴，反解會得空字串讓 scan 靜默壞掉）。
        token = self._token

        args = self._build_mvn_args(
            project_key=project_key,
            base_url=base_url,
            token=token,
            skip_tests=skip_tests,
            sources=sources,
            java_binaries=java_binaries,
            source_encoding=source_encoding,
            extra_args=extra_args,
        )

        # 解析 mvn 執行檔的完整路徑：Windows 的 CreateProcess 不會用 PATHEXT 解析，
        # 直接 spawn 裸 "mvn" 會 WinError 2；shutil.which 會找到 mvn.cmd（並相容 Linux 的 mvn）。
        mvn_exe = shutil.which(self._mvn)
        if mvn_exe is None:
            raise SonarQubeScanError(
                f"找不到 mvn 執行檔（{self._mvn}）；請確認已安裝 Maven 且在 PATH 中"
                "（Windows 上 mvn 為 mvn.cmd，需可被 PATHEXT 解析）。"
            )
        args[0] = mvn_exe

        t0 = time.monotonic()
        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=project_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout_bytes, _ = await proc.communicate()
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        # 寫檔 / 例外訊息一律用遮罩後版本（避免 token 落地或回傳給 LLM）；
        # task_id 仍從原始 stdout 抓（遮罩 sqp_*/squ_* 不影響 task?id=<uuid>）。
        safe_stdout = _mask_tokens(stdout)
        log_path.write_text(safe_stdout, encoding="utf-8")

        if proc.returncode != 0:
            tail = "\n".join(safe_stdout.splitlines()[-50:])
            raise SonarQubeScanError(
                f"mvn 失敗 exit code {proc.returncode}。"
                f"完整 log: {log_path}\n--- 最後 50 行 ---\n{tail}"
            )

        task_id = _parse_task_id_from_log(stdout)
        if task_id is None:
            raise SonarQubeScanError(
                f"mvn 輸出無 task_id，可能 sonar-maven-plugin 沒跑到。log: {log_path}"
            )

        dashboard_url = f"{base_url}/dashboard?id={project_key}"

        if not wait:
            return {
                "task_id": task_id,
                "status": "PENDING",
                "elapsed_s": int(time.monotonic() - t0),
                "warnings_count": 0,
                "dashboard_url": dashboard_url,
                "log_path": str(log_path),
            }

        task = await self._wait_for_task(task_id, timeout_s, dashboard_url)
        status = task.get("status")
        if status in ("FAILED", "CANCELED"):
            raise SonarQubeTaskFailedError(
                f"task {task_id} {status}. warnings: {task.get('warnings', [])}"
            )

        return {
            "task_id": task_id,
            "status": status,
            "elapsed_s": int(time.monotonic() - t0),
            "warnings_count": task.get("warningCount", 0),
            "dashboard_url": dashboard_url,
            "log_path": str(log_path),
        }

    def _build_mvn_args(
        self,
        project_key: str,
        base_url: str,
        token: str,
        skip_tests: bool,
        sources: str,
        java_binaries: str,
        source_encoding: str,
        extra_args: list[str] | None,
    ) -> list[str]:
        args = [self._mvn]
        if skip_tests:
            args.append("-Dmaven.test.skip=true")
        args += [
            "clean", "package", "sonar:sonar",
            f"-Dsonar.host.url={base_url}",
            f"-Dsonar.token={token}",
            f"-Dsonar.projectKey={project_key}",
            f"-Dsonar.projectName={project_key}",
            f"-Dsonar.sources={sources}",
            f"-Dsonar.java.binaries={java_binaries}",
            f"-Dsonar.sourceEncoding={source_encoding}",
            "-B",
        ]
        if extra_args:
            args.extend(extra_args)
        return args
