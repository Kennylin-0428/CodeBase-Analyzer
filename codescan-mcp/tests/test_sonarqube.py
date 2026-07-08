# tests/test_sonarqube.py
import asyncio
import shutil

import httpx
import pytest
import respx

from codescan_mcp.providers.sonarqube import (
    SonarQubeProvider,
    SonarQubeError,
    SonarQubeAuthError,
    SonarQubeForbiddenError,
    SonarQubeNotFoundError,
    SonarQubeScanError,
    SonarQubeTaskFailedError,
)


@pytest.fixture
def provider():
    client = httpx.AsyncClient(
        base_url="http://sq.test:9000",
        headers={"Authorization": "Bearer sqp_test"},
    )
    # token 與 client 分開傳：HTTP 走 client header，mvn 走 raw token（解耦，見 spec §6.5）
    return SonarQubeProvider(client, token="sqp_test", mvn_command="mvn", poll_interval_s=1)


@pytest.fixture(autouse=True)
def _fake_mvn_which(monkeypatch):
    """讓 scan 測試不依賴本機是否裝 mvn：shutil.which 一律回假的解析路徑。
    （scan 修正後會用 shutil.which 把 'mvn' 解析成完整路徑，Windows 上才不會 WinError 2。）"""
    monkeypatch.setattr(shutil, "which", lambda cmd: f"C:\\fake\\bin\\{cmd}.CMD")


@pytest.mark.asyncio
async def test_http_get_success(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={"component": {"key": "madp4"}})
        )
        result = await provider._http("GET", "/api/measures/component")
        assert result == {"component": {"key": "madp4"}}


@pytest.mark.asyncio
async def test_http_401_raises_auth_error(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(return_value=httpx.Response(401))
        with pytest.raises(SonarQubeAuthError, match="SONARQUBE_TOKEN"):
            await provider._http("GET", "/api/measures/component")


@pytest.mark.asyncio
async def test_http_404_raises_not_found(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(return_value=httpx.Response(404))
        with pytest.raises(SonarQubeNotFoundError):
            await provider._http("GET", "/api/measures/component")


@pytest.mark.asyncio
async def test_http_403_raises_forbidden(provider):
    """403 必須是 typed exception，summary 才能精準容錯（不靠字串比對）。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/hotspots/search").mock(return_value=httpx.Response(403))
        with pytest.raises(SonarQubeForbiddenError):
            await provider._http("GET", "/api/hotspots/search")


@pytest.mark.asyncio
async def test_http_retries_once_on_timeout(provider, monkeypatch):
    """ReadTimeout 重試一次後成功；退避 sleep 被 monkeypatch 掉避免真等。"""
    slept: list = []

    async def fake_sleep(s):
        slept.append(s)

    monkeypatch.setattr("asyncio.sleep", fake_sleep)
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            side_effect=[httpx.ReadTimeout("timeout"), httpx.Response(200, json={"ok": True})]
        )
        result = await provider._http("GET", "/api/measures/component")
        assert result == {"ok": True}
        assert slept == [5]  # _TIMEOUT_RETRY_DELAY_S


@pytest.mark.asyncio
async def test_task_status_success(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task", params={"id": "abc-123"}).mock(
            return_value=httpx.Response(200, json={
                "task": {"id": "abc-123", "status": "SUCCESS", "executionTimeMs": 37000}
            })
        )
        result = await provider.task_status("abc-123")
        assert result["status"] == "SUCCESS"
        assert result["executionTimeMs"] == 37000


@pytest.mark.asyncio
async def test_task_status_in_progress(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task", params={"id": "abc-456"}).mock(
            return_value=httpx.Response(200, json={
                "task": {"id": "abc-456", "status": "IN_PROGRESS"}
            })
        )
        result = await provider.task_status("abc-456")
        assert result["status"] == "IN_PROGRESS"


@pytest.mark.asyncio
async def test_measures_default_metrics(provider):
    """未指定 metrics 時用預設 18 個。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        route = mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={
                "component": {"key": "madp4", "measures": [
                    {"metric": "bugs", "value": "75"},
                    {"metric": "ncloc", "value": "273531"},
                ]}
            })
        )
        result = await provider.measures("madp4")
        assert result["component"]["key"] == "madp4"
        # 預設 metrics 應含這幾個
        called_params = route.calls[0].request.url.params
        assert "bugs" in called_params["metricKeys"]
        assert "code_smells" in called_params["metricKeys"]
        assert "ncloc" in called_params["metricKeys"]


@pytest.mark.asyncio
async def test_measures_custom_metrics(provider):
    """自訂 metrics 會原樣帶入 query。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        route = mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={"component": {"measures": []}})
        )
        await provider.measures("madp4", metrics=["bugs", "ncloc"])
        called = route.calls[0].request.url.params
        assert called["metricKeys"] == "bugs,ncloc"


@pytest.mark.asyncio
async def test_quality_gate_ok(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/qualitygates/project_status", params={"projectKey": "madp4"}).mock(
            return_value=httpx.Response(200, json={
                "projectStatus": {"status": "OK", "conditions": []}
            })
        )
        result = await provider.quality_gate("madp4")
        assert result["projectStatus"]["status"] == "OK"


@pytest.mark.asyncio
async def test_quality_gate_error(provider):
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/qualitygates/project_status").mock(
            return_value=httpx.Response(200, json={
                "projectStatus": {"status": "ERROR", "conditions": [
                    {"metricKey": "new_bugs", "status": "ERROR", "actualValue": "5"}
                ]}
            })
        )
        result = await provider.quality_gate("madp4")
        assert result["projectStatus"]["status"] == "ERROR"
        assert len(result["projectStatus"]["conditions"]) == 1


import json as _json


@pytest.mark.asyncio
async def test_issues_single_page(provider):
    """total < ps，一頁拿完。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={
                "total": 2, "p": 1, "ps": 500,
                "issues": [
                    {"key": "A", "rule": "java:S2095", "severity": "BLOCKER", "type": "BUG"},
                    {"key": "B", "rule": "java:S4684", "severity": "CRITICAL", "type": "VULNERABILITY"},
                ],
            })
        )
        result = await provider.issues("madp4")
        assert result["total"] == 2
        assert result["fetched_count"] == 2
        assert result["truncated"] is False
        assert len(result["issues"]) == 2


@pytest.mark.asyncio
async def test_issues_pagination(provider):
    """total > ps，多頁拿完。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        responses = [
            httpx.Response(200, json={
                "total": 3, "p": 1, "ps": 2,
                "issues": [{"key": "A"}, {"key": "B"}],
            }),
            httpx.Response(200, json={
                "total": 3, "p": 2, "ps": 2,
                "issues": [{"key": "C"}],
            }),
        ]
        mock.get("/api/issues/search").mock(side_effect=responses)
        # 不依賴 production 後門：迴圈靠 len(items) >= total 終止。
        # 第一頁 total=3、回 [A,B]（len=2 < 3）→ 取第二頁 → 回 [C]（len=3 >= 3）→ 停。
        # respx 不檢查 ps 值，實作固定 ps=500 不影響本測試。
        result = await provider.issues("madp4")
        assert result["fetched_count"] == 3
        assert {i["key"] for i in result["issues"]} == {"A", "B", "C"}


@pytest.mark.asyncio
async def test_issues_save_to(provider, tmp_path):
    out_path = tmp_path / "issues.json"
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={
                "total": 1, "p": 1, "ps": 500, "issues": [{"key": "A"}],
            })
        )
        result = await provider.issues("madp4", save_to=str(out_path))
        assert result["saved_to"] == str(out_path)
        assert out_path.exists()
        data = _json.loads(out_path.read_text(encoding="utf-8"))
        assert data["issues"][0]["key"] == "A"


@pytest.mark.asyncio
async def test_summary_full(provider):
    """完整路徑：measures + issues + QG + hotspots 都 200。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={
                "component": {"measures": [
                    {"metric": "bugs", "value": "2"},
                    {"metric": "ncloc", "value": "1000"},
                ]}
            })
        )
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={
                "total": 3, "p": 1, "ps": 500,
                "issues": [
                    {"rule": "java:S2095", "severity": "BLOCKER", "type": "BUG",
                     "component": "p:F1.java"},
                    {"rule": "java:S2095", "severity": "BLOCKER", "type": "BUG",
                     "component": "p:F1.java"},
                    {"rule": "java:S4684", "severity": "CRITICAL", "type": "VULNERABILITY",
                     "component": "p:F2.java"},
                ],
            })
        )
        mock.get("/api/qualitygates/project_status").mock(
            return_value=httpx.Response(200, json={"projectStatus": {"status": "OK"}})
        )
        mock.get("/api/hotspots/search").mock(
            return_value=httpx.Response(200, json={"hotspots": [], "paging": {"total": 0}})
        )

        result = await provider.summary("madp4")
        assert result["measures"]["bugs"] == "2"
        assert result["issues_total"] == 3
        assert result["issues_by_severity"] == {"BLOCKER": 2, "CRITICAL": 1}
        # by_rule 應依數量排序
        assert result["issues_by_rule"][0]["rule"] == "java:S2095"
        assert result["issues_by_rule"][0]["count"] == 2
        assert result["hotspots_unavailable"] is False


@pytest.mark.asyncio
async def test_summary_hotspots_403_tolerated(provider):
    """hotspots 403 不拋例外，標 hotspots_unavailable=true。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={"component": {"measures": []}})
        )
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={"total": 0, "p": 1, "ps": 500, "issues": []})
        )
        mock.get("/api/qualitygates/project_status").mock(
            return_value=httpx.Response(200, json={"projectStatus": {"status": "OK"}})
        )
        mock.get("/api/hotspots/search").mock(return_value=httpx.Response(403))

        result = await provider.summary("madp4")
        assert result["hotspots_unavailable"] is True


@pytest.mark.asyncio
async def test_summary_hotspots_500_raises(provider):
    """hotspots 500（非 403）不可被容錯吞掉，須往外拋（spec §7）。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={"component": {"measures": []}})
        )
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={"total": 0, "p": 1, "ps": 500, "issues": []})
        )
        mock.get("/api/qualitygates/project_status").mock(
            return_value=httpx.Response(200, json={"projectStatus": {"status": "OK"}})
        )
        mock.get("/api/hotspots/search").mock(return_value=httpx.Response(500))

        with pytest.raises(SonarQubeError):
            await provider.summary("madp4")


def test_parse_task_id_from_log():
    from codescan_mcp.providers.sonarqube import _parse_task_id_from_log

    log = """
[INFO] Analysis report uploaded in 8246ms
[INFO] ANALYSIS SUCCESSFUL, you can find the results at: http://sonar.example:9000/dashboard?id=madp4
[INFO] More about the report processing at http://sonar.example:9000/api/ce/task?id=fbd803e5-8f4b-4278-a9f2-c854288176a5
[INFO] Analysis total time: 16:04.911 s
"""
    assert _parse_task_id_from_log(log) == "fbd803e5-8f4b-4278-a9f2-c854288176a5"


def test_parse_task_id_not_found():
    from codescan_mcp.providers.sonarqube import _parse_task_id_from_log
    assert _parse_task_id_from_log("[INFO] random output") is None


def test_mask_tokens():
    from codescan_mcp.providers.sonarqube import _mask_tokens
    raw = "-Dsonar.token=sqp_0000000000000000000000000000000000000000 -B"
    masked = _mask_tokens(raw)
    assert "sqp_0000" not in masked
    assert "-Dsonar.token=*** -B" == masked
    # task URL（含 ?id=<uuid>）不受影響
    assert _mask_tokens("task?id=fbd803e5-8f4b-4278-a9f2-c854288176a5").endswith("c854288176a5")


def test_build_mvn_args_defaults(provider):
    args = provider._build_mvn_args(
        project_key="madp4",
        base_url="http://sq.test:9000",
        token="sqp_x",
        skip_tests=True,
        sources="src/main/java",
        java_binaries="target/classes",
        source_encoding="UTF-8",
        extra_args=None,
    )
    assert "-Dmaven.test.skip=true" in args
    assert "sonar:sonar" in args
    assert "-Dsonar.projectKey=madp4" in args
    assert "-Dsonar.host.url=http://sq.test:9000" in args
    assert "-Dsonar.token=sqp_x" in args
    assert "-B" in args


def test_build_mvn_args_extra(provider):
    args = provider._build_mvn_args(
        project_key="madp4", base_url="http://x", token="t",
        skip_tests=False, sources="s", java_binaries="b",
        source_encoding="UTF-8", extra_args=["-DforceMode=true"],
    )
    assert "-Dmaven.test.skip=true" not in args
    assert "-DforceMode=true" in args


from unittest.mock import AsyncMock, MagicMock


class _FakeProcess:
    """模擬 asyncio.create_subprocess_exec 回傳的 process。"""
    def __init__(self, stdout_text: str, returncode: int = 0):
        self._stdout = stdout_text.encode("utf-8")
        self.returncode = returncode

    async def communicate(self):
        return (self._stdout, b"")


@pytest.mark.asyncio
async def test_scan_success_wait_block(provider, tmp_path, monkeypatch):
    """mvn 跑成功 + task_id 有抓到 + server task SUCCESS。"""
    stdout = (
        "[INFO] Analysis report uploaded\n"
        "[INFO] More about the report processing at "
        "http://sq.test:9000/api/ce/task?id=abc12345-6789-4def-9abc-123456789012\n"
    )

    async def fake_exec(*args, **kwargs):
        return _FakeProcess(stdout, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={
                "task": {"id": "abc12345-6789-4def-9abc-123456789012",
                         "status": "SUCCESS", "executionTimeMs": 37000,
                         "warningCount": 0}
            })
        )
        result = await provider.scan(
            project_path=str(tmp_path),
            project_key="madp4",
            wait=True,
            timeout_s=10,
        )
        assert result["task_id"] == "abc12345-6789-4def-9abc-123456789012"
        assert result["status"] == "SUCCESS"
        assert result["warnings_count"] == 0
        assert "dashboard" in result["dashboard_url"]
        assert result["log_path"].endswith(".log")


@pytest.mark.asyncio
async def test_scan_mvn_failure(provider, tmp_path, monkeypatch):
    """mvn exit code != 0 → 拋 SonarQubeScanError。"""
    async def fake_exec(*args, **kwargs):
        return _FakeProcess("[ERROR] COMPILATION ERROR", returncode=1)
    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)
    with pytest.raises(SonarQubeScanError, match="exit code 1"):
        await provider.scan(project_path=str(tmp_path), project_key="madp4")


@pytest.mark.asyncio
async def test_scan_task_id_not_found(provider, tmp_path, monkeypatch):
    """mvn 成功但 stdout 無 task_id → 拋 SonarQubeScanError。"""
    async def fake_exec(*args, **kwargs):
        return _FakeProcess("[INFO] some other output\n", returncode=0)
    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)
    with pytest.raises(SonarQubeScanError, match="task_id"):
        await provider.scan(project_path=str(tmp_path), project_key="madp4")


@pytest.mark.asyncio
async def test_scan_task_failed(provider, tmp_path, monkeypatch):
    """task 回 FAILED → 拋 SonarQubeTaskFailedError（plan 自寫分支須有覆蓋）。"""
    stdout = (
        "More about the report processing at "
        "http://sq.test:9000/api/ce/task?id=abc12345-6789-4def-9abc-123456789012\n"
    )

    async def fake_exec(*args, **kwargs):
        return _FakeProcess(stdout, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={
                "task": {"status": "FAILED", "warnings": ["compile error"]}
            })
        )
        with pytest.raises(SonarQubeTaskFailedError):
            await provider.scan(
                project_path=str(tmp_path), project_key="madp4",
                wait=True, timeout_s=10,
            )


@pytest.mark.asyncio
async def test_scan_wait_timeout(provider, tmp_path, monkeypatch):
    """task 一直 IN_PROGRESS → timeout。"""
    stdout = "More about the report processing at http://sq.test:9000/api/ce/task?id=abc12345-6789-4def-9abc-123456789012\n"

    async def fake_exec(*args, **kwargs):
        return _FakeProcess(stdout, returncode=0)
    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={"task": {"status": "IN_PROGRESS"}})
        )
        # poll interval = 1（fixture 設定），timeout 2s → 最多 2 次 poll 就會 raise
        with pytest.raises(asyncio.TimeoutError):
            await provider.scan(
                project_path=str(tmp_path), project_key="madp4",
                wait=True, timeout_s=2,
            )


@pytest.mark.asyncio
async def test_diff_basic(provider, tmp_path):
    """baseline 有 A、B；current 有 B、C → new=[C], resolved=[A], unchanged=1"""
    import json
    baseline = tmp_path / "before.json"
    current = tmp_path / "after.json"

    def issue(key, rule, comp, line, msg):
        return {"key": key, "rule": rule, "component": comp, "line": line, "message": msg}

    baseline.write_text(json.dumps({
        "issues": [
            issue("A", "java:S2095", "p:F1.java", 10, "Close resource"),
            issue("B", "java:S4684", "p:F2.java", 20, "Use DTO"),
        ]
    }))
    current.write_text(json.dumps({
        "issues": [
            issue("B2", "java:S4684", "p:F2.java", 20, "Use DTO"),  # key 不同（B→B2）但 fingerprint（rule/component/line/message）相同 → unchanged
            issue("C", "java:S2119", "p:F3.java", 30, "Reuse Random"),  # 新增
        ]
    }))

    result = await provider.diff(str(current), str(baseline))
    assert result["unchanged_count"] == 1
    assert len(result["new"]) == 1
    assert result["new"][0]["key"] == "C"
    assert len(result["resolved"]) == 1
    assert result["resolved"][0]["key"] == "A"
    assert result["baseline_total"] == 2
    assert result["current_total"] == 2


# ── A1. test_scan_no_wait ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_scan_no_wait(provider, tmp_path, monkeypatch):
    """scan(wait=False) 回 PENDING 且不進 /api/ce/task polling。"""
    task_uuid = "abc12345-6789-4def-9abc-123456789012"
    stdout = (
        "[INFO] Analysis report uploaded\n"
        f"[INFO] More about the report processing at "
        f"http://sq.test:9000/api/ce/task?id={task_uuid}\n"
    )

    async def fake_exec(*args, **kwargs):
        return _FakeProcess(stdout, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000", assert_all_called=False) as mock:
        ce_route = mock.get("/api/ce/task")

        result = await provider.scan(
            project_path=str(tmp_path),
            project_key="madp4",
            wait=False,
        )

        assert result["status"] == "PENDING"
        assert result["task_id"] == task_uuid
        assert "dashboard_url" in result and result["dashboard_url"]
        assert "log_path" in result and result["log_path"].endswith(".log")
        assert ce_route.called is False


# ── A2. test_summary_save_to ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_summary_save_to(provider, tmp_path):
    """summary(save_to=path) → 檔案存在且含 measures / quality_gate 鍵。"""
    out_path = tmp_path / "summary.json"
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(
            return_value=httpx.Response(200, json={
                "component": {"measures": [{"metric": "bugs", "value": "1"}]}
            })
        )
        mock.get("/api/issues/search").mock(
            return_value=httpx.Response(200, json={
                "total": 0, "p": 1, "ps": 500, "issues": []
            })
        )
        mock.get("/api/qualitygates/project_status").mock(
            return_value=httpx.Response(200, json={"projectStatus": {"status": "OK"}})
        )
        mock.get("/api/hotspots/search").mock(
            return_value=httpx.Response(200, json={"hotspots": [], "paging": {"total": 0}})
        )

        result = await provider.summary("madp4", save_to=str(out_path))

        assert result["saved_to"] == str(out_path)
        assert out_path.exists()
        data = _json.loads(out_path.read_text(encoding="utf-8"))
        assert "measures" in data
        assert "quality_gate" in data


# ── A3. test_issues_truncated ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_issues_truncated(provider):
    """20 頁 × 500 筆 = 10000 筆，total=10001 → truncated=True, fetched_count=10000。"""
    page_size = 500
    total_pages = 20
    reported_total = 10001  # 超過 10000 限制

    def make_page(page_num: int) -> httpx.Response:
        issues = [{"key": f"I{page_num}_{i}"} for i in range(page_size)]
        return httpx.Response(200, json={
            "total": reported_total,
            "p": page_num,
            "ps": page_size,
            "issues": issues,
        })

    responses = [make_page(p) for p in range(1, total_pages + 1)]

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/issues/search").mock(side_effect=responses)
        result = await provider.issues("madp4")

    assert result["truncated"] is True
    assert result["fetched_count"] == 10000


# ── A4. test_scan_token_masked ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_scan_token_masked(provider, tmp_path, monkeypatch):
    """log 檔與例外訊息都不含 raw token。"""
    import pathlib

    task_uuid = "abc12345-6789-4def-9abc-123456789012"
    raw_token = "sqp_0000000000000000000000000000000000000000"
    stdout_success = (
        f"[INFO] -Dsonar.token={raw_token}\n"
        f"[INFO] More about the report processing at "
        f"http://sq.test:9000/api/ce/task?id={task_uuid}\n"
    )

    async def fake_exec_ok(*args, **kwargs):
        return _FakeProcess(stdout_success, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec_ok)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={
                "task": {"status": "SUCCESS", "warningCount": 0}
            })
        )
        result = await provider.scan(
            project_path=str(tmp_path),
            project_key="madp4",
            wait=True,
            timeout_s=10,
        )

    log_text = pathlib.Path(result["log_path"]).read_text(encoding="utf-8")
    assert raw_token not in log_text, "log 檔不應包含 raw token"

    # mvn 失敗版本：例外訊息也不含 raw token
    stdout_fail = (
        f"[INFO] -Dsonar.token={raw_token}\n"
        "[ERROR] BUILD FAILURE\n"
    )

    async def fake_exec_fail(*args, **kwargs):
        return _FakeProcess(stdout_fail, returncode=1)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec_fail)

    with pytest.raises(SonarQubeScanError) as excinfo:
        await provider.scan(
            project_path=str(tmp_path),
            project_key="madp4",
        )
    assert raw_token not in str(excinfo.value), "例外訊息不應包含 raw token"


# ── A5. test_scan_task_canceled ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_scan_task_canceled(provider, tmp_path, monkeypatch):
    """task status 回 CANCELED → 拋 SonarQubeTaskFailedError。"""
    task_uuid = "abc12345-6789-4def-9abc-123456789012"
    stdout = (
        "More about the report processing at "
        f"http://sq.test:9000/api/ce/task?id={task_uuid}\n"
    )

    async def fake_exec(*args, **kwargs):
        return _FakeProcess(stdout, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={
                "task": {"status": "CANCELED", "warnings": []}
            })
        )
        with pytest.raises(SonarQubeTaskFailedError):
            await provider.scan(
                project_path=str(tmp_path), project_key="madp4",
                wait=True, timeout_s=10,
            )


@pytest.mark.asyncio
async def test_scan_resolves_mvn_via_which(provider, tmp_path, monkeypatch):
    """scan 須把 mvn 解析成 shutil.which 的完整路徑（Windows 上 mvn→mvn.CMD），
    不可直接 spawn 裸 'mvn'（否則 WinError 2 找不到檔案）。"""
    captured = {}
    task_uuid = "abc12345-6789-4def-9abc-123456789012"
    stdout = (
        "More about the report processing at "
        f"http://sq.test:9000/api/ce/task?id={task_uuid}\n"
    )

    async def fake_exec(*args, **kwargs):
        captured["args"] = args
        return _FakeProcess(stdout, returncode=0)

    monkeypatch.setattr("asyncio.create_subprocess_exec", fake_exec)

    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/ce/task").mock(
            return_value=httpx.Response(200, json={
                "task": {"status": "SUCCESS", "warningCount": 0}
            })
        )
        await provider.scan(
            project_path=str(tmp_path), project_key="madp4", wait=True, timeout_s=10,
        )

    # 第一個 argv 應是解析後的完整路徑（autouse fixture 回的假路徑），不是裸 'mvn'
    assert captured["args"][0] == "C:\\fake\\bin\\mvn.CMD"


@pytest.mark.asyncio
async def test_scan_mvn_not_found(provider, tmp_path, monkeypatch):
    """找不到 mvn 執行檔（shutil.which 回 None）→ 在 spawn 前就拋清楚的
    SonarQubeScanError，而非讓 raw FileNotFoundError/WinError 冒出。"""
    monkeypatch.setattr(shutil, "which", lambda cmd: None)

    with pytest.raises(SonarQubeScanError, match="mvn"):
        await provider.scan(
            project_path=str(tmp_path), project_key="madp4", wait=True, timeout_s=10,
        )


# ── B6. test_measures_404_includes_project_key ───────────────────────────────


@pytest.mark.asyncio
async def test_measures_404_includes_project_key(provider):
    """measures 404 → SonarQubeNotFoundError 訊息含 project_key（spec §7）。"""
    with respx.mock(base_url="http://sq.test:9000") as mock:
        mock.get("/api/measures/component").mock(return_value=httpx.Response(404))
        with pytest.raises(SonarQubeNotFoundError, match="madp4"):
            await provider.measures("madp4")
