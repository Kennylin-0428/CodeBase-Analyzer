"""背景輪詢 Checkmarx scan 狀態，指數型退避 5/10/20 分鐘（cap 20）；連續 3 次連不到 Cx 即放棄。"""
import asyncio
import json
import os
import pathlib
import sys
from datetime import datetime

# checkmarx 機密只在 ~/.claude.json 的 codescan-mcp env 區塊（CX_CLIENT_SECRET
# 不在全域環境變數），故先注入再 import，與 Claude Code 啟動 MCP server 時注入
# 該 env 的行為一致。
_env = json.loads(
    (pathlib.Path.home() / ".claude.json").read_text(encoding="utf-8")
)["mcpServers"]["codescan-mcp"]["env"]
for _k, _v in _env.items():
    os.environ[_k] = str(_v)

from codescan_mcp.server import _get_checkmarx

TERMINAL = {"Finished", "Failed", "Canceled", "Deleted"}
DELAYS_MIN = [5, 10, 20]  # 之後永遠 20
MAX_CONSEC_ERRORS = 3  # 連續 N 次連不到 Cx（含 get_scan）即放棄，回 exit 3


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


async def main(scan_id: int) -> int:
    provider = _get_checkmarx()
    consec_errors = 0
    attempt = 0
    while True:
        had_error = False
        try:
            queue = await provider.get_scan_queue(scan_id)
        except Exception as e:
            print(f"[{now()}] poll #{attempt} ERROR: {e}", flush=True)
            had_error = True
            stage = "?"
        else:
            # queue 釋放（404）只代表離開佇列，不等於成功完成；
            # 終止狀態以 get_scan 為準（Failed/Canceled/Deleted 也會離開佇列）。
            if queue.get("queue_released"):
                try:
                    detail = await provider.get_scan(scan_id)
                except Exception as e:
                    print(f"[{now()}] poll #{attempt} queue released 但 get_scan ERROR: {e}", flush=True)
                    had_error = True
                    stage = "?"  # 無法確認 → 續 poll，不誤判成功
                else:
                    status = (detail.get("status") or {}).get("name", "?")
                    if status == "Finished":
                        print(f"[{now()}] poll #{attempt} queue released → 確認 Finished", flush=True)
                        return 0
                    if status in TERMINAL:  # Failed / Canceled / Deleted
                        print(f"[{now()}] poll #{attempt} queue released → 終止狀態 {status}", flush=True)
                        return 1
                    # 罕見 race：佇列已釋放但 get_scan 尚未終止 → 續 poll
                    print(f"[{now()}] poll #{attempt} queue released 但 get_scan={status}，續查", flush=True)
                    stage = "?"
            else:
                stage = (queue.get("stage") or {}).get("value", "?")
                pct = queue.get("totalPercent", "?")
                print(f"[{now()}] poll #{attempt} stage={stage} progress={pct}%", flush=True)

        if stage in TERMINAL:
            print(f"[{now()}] 終止狀態: {stage}", flush=True)
            return 0 if stage == "Finished" else 1

        if had_error:
            consec_errors += 1
            if consec_errors >= MAX_CONSEC_ERRORS:
                print(f"[{now()}] 連續 {consec_errors} 次連不到 Cx，放棄", flush=True)
                return 3
        else:
            consec_errors = 0

        delay_min = DELAYS_MIN[attempt] if attempt < len(DELAYS_MIN) else DELAYS_MIN[-1]
        print(f"[{now()}] sleep {delay_min}m", flush=True)
        await asyncio.sleep(delay_min * 60)
        attempt += 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: poll_scan.py <scan_id>", file=sys.stderr)
        sys.exit(2)
    sys.exit(asyncio.run(main(int(sys.argv[1]))))
