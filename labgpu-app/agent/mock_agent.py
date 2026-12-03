"""Mock Agent: 실제 GPU 서버 없이 같은 API로 시나리오 데이터를 보낸다 (source=mock).

  LABGPU_API_URL=http://localhost:8080 SERVER_ID=mock-server-01 AGENT_TOKEN=... \
  python -m agent.mock_agent [--interval 60] [--busy-cycles 3] [--stop-after 10]

시나리오 (GPU 4개):
  GPU 0  처음 busy-cycles 주기 동안 사용 중 → 이후 idle (BUSY→CHECKING→AVAILABLE, 알림 확인용)
  GPU 1  계속 idle
  GPU 2  계속 사용 중
  GPU 3  stop-after 주기 이후 스냅샷에서 빠짐 (UNKNOWN 확인용)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from agent.client import build_snapshot, send_with_retry

TOTAL = 24576


def _gpu(i: int, busy: bool, user: str | None) -> dict:
    return {
        "uuid": f"GPU-mock-{i:02d}",
        "index": i,
        "name": "RTX 3090 (mock)",
        "memory_total_mib": TOTAL,
        "memory_used_mib": 18000 + i * 500 if busy else 2,
        "utilization_pct": 85 if busy else 0,
        "process_count": 1 if busy else 0,
        "users": [user] if busy and user else [],
        "valid": True,
    }


def scenario(cycle: int, busy_cycles: int, stop_after: int, user: str | None) -> list:
    gpus = [
        _gpu(0, cycle < busy_cycles, user),
        _gpu(1, False, None),
        _gpu(2, True, user),
    ]
    if stop_after <= 0 or cycle < stop_after:
        gpus.append(_gpu(3, False, None))
    return gpus


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="언제비어? Mock Agent")
    p.add_argument("--api-url", default=os.environ.get("LABGPU_API_URL", "http://localhost:8080"))
    p.add_argument("--server-id", default=os.environ.get("SERVER_ID", "mock-server-01"))
    p.add_argument("--interval", type=float, default=60.0)
    p.add_argument("--busy-cycles", type=int, default=3, help="GPU 0이 사용 중인 주기 수")
    p.add_argument("--stop-after", type=int, default=10, help="GPU 3을 빼기 시작하는 주기 (0이면 계속 보냄)")
    p.add_argument("--user", default="mock-user", help="사용 중 GPU에 표시할 가명")
    a = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("AGENT_TOKEN")
    if not token:
        p.error("AGENT_TOKEN 환경변수가 필요합니다.")

    cycle = 0
    while True:
        started = time.monotonic()
        snap = build_snapshot(a.server_id, "mock", scenario(cycle, a.busy_cycles, a.stop_after, a.user))
        send_with_retry(a.api_url, token, snap, deadline=started + a.interval)
        cycle += 1
        time.sleep(max(0.0, a.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    sys.exit(main())
