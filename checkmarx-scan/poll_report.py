"""短輪詢 Checkmarx report 狀態：15s × 40 次（上限 10 分鐘）。"""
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

INTERVAL_SEC = 15
MAX_ATTEMPTS = 40
MAX_CONSEC_ERRORS = 3  # 連續 N 次連不到 Cx 即放棄，回 exit 3


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


async def main(report_id: int) -> int:
    provider = _get_checkmarx()
    consec_errors = 0
    for i in range(MAX_ATTEMPTS):
        try:
            data = await provider.get_report_status(report_id)
        except Exception as e:
            print(f"[{now()}] poll #{i} ERROR: {e}", flush=True)
            consec_errors += 1
            if consec_errors >= MAX_CONSEC_ERRORS:
                print(f"[{now()}] 連續 {consec_errors} 次連不到 Cx，放棄", flush=True)
                return 3
            await asyncio.sleep(INTERVAL_SEC)
            continue

        consec_errors = 0
        status = data.get("status")
        if isinstance(status, dict):
            status = status.get("value")
        print(f"[{now()}] poll #{i} status={status}", flush=True)

        if status == "Created":
            return 0
        if status == "Failed":
            return 1
        await asyncio.sleep(INTERVAL_SEC)

    print(f"[{now()}] timeout after {MAX_ATTEMPTS} attempts", flush=True)
    return 2


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: poll_report.py <report_id>", file=sys.stderr)
        sys.exit(2)
    sys.exit(asyncio.run(main(int(sys.argv[1]))))
