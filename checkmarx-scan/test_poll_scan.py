"""poll_scan.main 行為測試：連續失敗放棄、成功歸零、queue 釋放後以 get_scan 確認。

與 poll_scan.py 同層，需在 codescan-mcp venv 下執行（poll_scan 會 import codescan_mcp）：
    cd ~/workspace/utils/codescan-mcp && source .venv/Scripts/activate
    python -m pytest ~/.claude/skills/checkmarx-scan/test_poll_scan.py -v
"""
import asyncio

import poll_scan


class _Provider:
    """可程式化的假 provider：queue_seq 逐次回傳值或丟出例外。"""

    def __init__(self, queue_seq, scan_status=None):
        self._queue_seq = list(queue_seq)
        self._scan_status = scan_status  # str | Exception | None
        self.queue_calls = 0
        self.scan_calls = 0

    async def get_scan_queue(self, scan_id):
        self.queue_calls += 1
        item = self._queue_seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def get_scan(self, scan_id):
        self.scan_calls += 1
        if isinstance(self._scan_status, Exception):
            raise self._scan_status
        return {"status": {"name": self._scan_status}}


def _run(monkeypatch, provider, scan_id=123):
    monkeypatch.setattr(poll_scan, "_get_checkmarx", lambda: provider)

    async def _no_sleep(*_a, **_k):
        return None

    monkeypatch.setattr(poll_scan.asyncio, "sleep", _no_sleep)
    return asyncio.run(poll_scan.main(scan_id))


def test_gives_up_after_3_consecutive_errors(monkeypatch):
    p = _Provider([OSError("e1"), OSError("e2"), OSError("e3"), OSError("e4")])
    assert _run(monkeypatch, p) == 3
    assert p.queue_calls == 3  # 第 3 次失敗即放棄，不打第 4 次


def test_consecutive_counter_resets_on_success(monkeypatch):
    # 2 錯 → 成功(歸零) → 2 錯 → queue 釋放且 Finished：全程未達連續 3 次
    p = _Provider(
        [
            OSError("e1"),
            OSError("e2"),
            {"stage": {"value": "Queued"}, "totalPercent": 0},
            OSError("e3"),
            OSError("e4"),
            {"queue_released": True},
        ],
        scan_status="Finished",
    )
    assert _run(monkeypatch, p) == 0


def test_queue_released_finished_returns_0(monkeypatch):
    p = _Provider([{"queue_released": True}], scan_status="Finished")
    assert _run(monkeypatch, p) == 0


def test_queue_released_failed_returns_1(monkeypatch):
    p = _Provider([{"queue_released": True}], scan_status="Failed")
    assert _run(monkeypatch, p) == 1


def test_get_scan_errors_count_as_consecutive_failures(monkeypatch):
    # queue 一直回 released，但 get_scan 一直連不到 → 連續失敗，第 3 次放棄
    p = _Provider(
        [{"queue_released": True}, {"queue_released": True}, {"queue_released": True}],
        scan_status=OSError("getaddrinfo failed"),
    )
    assert _run(monkeypatch, p) == 3
    assert p.scan_calls == 3
