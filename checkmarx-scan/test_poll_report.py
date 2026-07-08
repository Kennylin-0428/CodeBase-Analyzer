"""poll_report.main 行為測試：連續失敗放棄、成功歸零、Created/Failed/attempt-cap。

與 poll_report.py 同層，需在 codescan-mcp venv 下執行：
    cd ~/workspace/utils/codescan-mcp && source .venv/Scripts/activate
    python -m pytest ~/.claude/skills/checkmarx-scan/test_poll_report.py -v
"""
import asyncio

import poll_report


class _AlwaysError:
    def __init__(self):
        self.calls = 0

    async def get_report_status(self, report_id):
        self.calls += 1
        raise OSError("getaddrinfo failed")


class _AlwaysStatus:
    def __init__(self, status):
        self.status = status
        self.calls = 0

    async def get_report_status(self, report_id):
        self.calls += 1
        return {"status": self.status}


class _SeqProvider:
    """seq 逐次回傳：Exception 則丟出，否則當 status 值包成 {'status': value}。"""

    def __init__(self, seq):
        self._seq = list(seq)
        self.calls = 0

    async def get_report_status(self, report_id):
        self.calls += 1
        item = self._seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return {"status": item}


def _run(monkeypatch, provider, report_id=123):
    monkeypatch.setattr(poll_report, "_get_checkmarx", lambda: provider)

    async def _no_sleep(*_a, **_k):
        return None

    monkeypatch.setattr(poll_report.asyncio, "sleep", _no_sleep)
    return asyncio.run(poll_report.main(report_id))


def test_gives_up_after_3_consecutive_errors(monkeypatch):
    p = _AlwaysError()
    assert _run(monkeypatch, p) == 3
    assert p.calls == 3  # 第 3 次失敗即放棄，不耗到 MAX_ATTEMPTS


def test_consecutive_counter_resets_on_success(monkeypatch):
    # 2 錯 → InProcess(歸零) → 2 錯 → Created：全程未達連續 3 次
    p = _SeqProvider(
        [OSError("e1"), OSError("e2"), "InProcess", OSError("e3"), OSError("e4"), "Created"]
    )
    assert _run(monkeypatch, p) == 0


def test_created_returns_0(monkeypatch):
    p = _AlwaysStatus("Created")
    assert _run(monkeypatch, p) == 0
    assert p.calls == 1


def test_failed_returns_1(monkeypatch):
    p = _AlwaysStatus("Failed")
    assert _run(monkeypatch, p) == 1
    assert p.calls == 1


def test_inprocess_hits_attempt_cap(monkeypatch):
    p = _AlwaysStatus("InProcess")
    assert _run(monkeypatch, p) == 2
    assert p.calls == poll_report.MAX_ATTEMPTS
