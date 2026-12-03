"""GPU 서버에서 실행하는 Agent (표준 라이브러리만 사용, Python 3.8+).

  LABGPU_API_URL=http://localhost:8080 SERVER_ID=lab-server-01 AGENT_TOKEN=... \
  python3 -m agent.client [--once] [--alias-map aliases.json]

60초마다 nvidia-smi를 수집해 POST /api/v1/agent/snapshots 로 보낸다.
그 사이 5초마다 사용률만 측정해 구간 최댓값(utilization_max_pct)을 함께 보낸다.
전송 실패 시 같은 주기 안에서만 재시도하고, 주기가 지나면 그 샘플은 버린다(오래된 데이터 재생 금지).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional

from agent.collector import CollectError, collect, sample_util

log = logging.getLogger("labgpu.agent")


def build_snapshot(server_id: str, source: str, gpus: Optional[list], error: Optional[str] = None) -> dict:
    return {
        "server_id": server_id,
        "sample_id": str(uuid.uuid4()),
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "valid": error is None,
        "error": error,
        "gpus": gpus or [],
    }


def post_snapshot(api_url: str, token: str, payload: dict, timeout: float = 10.0) -> dict:
    # sent_at: 서버가 이 서버와의 시계 차이를 보정하는 데 사용 (재시도마다 새로 찍음)
    body = dict(payload, sent_at=datetime.now(timezone.utc).isoformat())
    req = urllib.request.Request(
        api_url.rstrip("/") + "/api/v1/agent/snapshots",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_with_retry(api_url: str, token: str, payload: dict, deadline: float) -> bool:
    delay = 2.0
    while True:
        try:
            result = post_snapshot(api_url, token, payload)
            log.info("sent %s gpus=%d -> %s", payload["sample_id"][:8], len(payload["gpus"]), result)
            return True
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if 400 <= e.code < 500 and e.code != 429:
                log.error("rejected %s: %s", e.code, body)  # 토큰·서버 설정 오류: 재시도 무의미
                return False
            log.warning("server error %s: %s", e.code, body)
        except (urllib.error.URLError, OSError) as e:
            log.warning("send failed: %s", e)
        if time.monotonic() + delay >= deadline:
            log.warning("drop sample %s (next cycle will send fresh data)", payload["sample_id"][:8])
            return False
        time.sleep(delay)
        delay = min(delay * 2, 15.0)


UTIL_SAMPLE_SECONDS = 5.0


def add_window_max(gpus: list, window: Dict[str, int]) -> list:
    """utilization_max_pct: 지난 전송 이후 5초 간격으로 측정한 사용률의 최댓값(이번 측정 포함)."""
    for g in gpus:
        g["utilization_max_pct"] = max(window.get(g["uuid"], 0), g["utilization_pct"])
    return gpus


def collect_once(server_id: str, source: str, alias_map: Dict[str, str],
                 window: Optional[Dict[str, int]] = None) -> dict:
    try:
        return build_snapshot(server_id, source, add_window_max(collect(alias_map), window or {}))
    except CollectError as e:
        log.error("collect failed: %s", e)
        return build_snapshot(server_id, source, [], error=str(e))


def load_alias_map(path: Optional[str]) -> Dict[str, str]:
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {str(k): str(v) for k, v in data.items()}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="언제비어? GPU Agent")
    p.add_argument("--api-url", default=os.environ.get("LABGPU_API_URL", "http://localhost:8080"))
    p.add_argument("--server-id", default=os.environ.get("SERVER_ID"))
    p.add_argument("--source", default=os.environ.get("AGENT_SOURCE", "real"), choices=["real", "mock"])
    p.add_argument("--interval", type=float, default=float(os.environ.get("AGENT_INTERVAL", "60")))
    p.add_argument("--alias-map", default=os.environ.get("ALIAS_MAP"),
                   help='JSON 파일: {"리눅스계정": "표시할 가명"}. 없는 계정은 unregistered로 전송')
    p.add_argument("--once", action="store_true", help="한 번만 수집·전송하고 종료")
    p.add_argument("--dry-run", action="store_true", help="전송하지 않고 JSON만 출력")
    a = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("AGENT_TOKEN", "")
    if not a.server_id or (not token and not a.dry_run):
        p.error("SERVER_ID와 AGENT_TOKEN 환경변수가 필요합니다.")
    alias_map = load_alias_map(a.alias_map)

    window: Dict[str, int] = {}
    while True:
        started = time.monotonic()
        snap = collect_once(a.server_id, a.source, alias_map, window)
        window = {}
        if a.dry_run:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
        else:
            send_with_retry(a.api_url, token, snap, deadline=started + a.interval)
        if a.once:
            return 0
        # 다음 전송까지 5초마다 사용률만 측정해 구간 최댓값을 모은다 (순간값 한 번으로 유휴를 오판하지 않도록)
        while True:
            left = a.interval - (time.monotonic() - started)
            if left <= 0:
                break
            time.sleep(min(UTIL_SAMPLE_SECONDS, left))
            if a.interval - (time.monotonic() - started) > 1.0:
                for uuid_, util in sample_util().items():
                    window[uuid_] = max(window.get(uuid_, 0), util)


if __name__ == "__main__":
    sys.exit(main())
