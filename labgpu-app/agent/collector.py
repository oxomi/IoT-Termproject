"""nvidia-smi 수집기 (표준 라이브러리만 사용, Python 3.8+).

두 쿼리를 실행해 CSV를 파싱하고 GPU별 스냅샷을 만든다.
프로세스 소유자는 /proc/<pid> 소유 UID로 확인한다. alias map이 있으면 가명을, 없으면 리눅스 계정명을 전송한다.
"""
from __future__ import annotations

import csv
import io
import os
import subprocess
from typing import Dict, List, Optional

GPU_QUERY = [
    "nvidia-smi",
    "--query-gpu=index,uuid,name,memory.total,memory.used,utilization.gpu",
    "--format=csv,noheader,nounits",
]
APPS_QUERY = [
    "nvidia-smi",
    "--query-compute-apps=gpu_uuid,pid,used_gpu_memory",
    "--format=csv,noheader,nounits",
]
UTIL_QUERY = [
    "nvidia-smi",
    "--query-gpu=uuid,utilization.gpu",
    "--format=csv,noheader,nounits",
]
UNREGISTERED = "unregistered"


class CollectError(Exception):
    pass


def run(cmd: List[str], timeout: float = 10.0) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=True)
    except FileNotFoundError as e:
        raise CollectError("nvidia-smi not found") from e
    except subprocess.TimeoutExpired as e:
        raise CollectError("nvidia-smi timeout") from e
    except subprocess.CalledProcessError as e:
        raise CollectError(f"nvidia-smi exit {e.returncode}: {(e.stderr or '').strip()[:200]}") from e
    return out.stdout


def _rows(text: str) -> List[List[str]]:
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text)) if row and any(c.strip() for c in row)]


def _int(value: str) -> Optional[int]:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None  # "[N/A]", "[Not Supported]" 등


def parse_gpus(text: str) -> List[dict]:
    gpus = []
    for row in _rows(text):
        if len(row) < 6:
            continue
        index, uuid, name, total, used, util = row[:6]
        nums = [_int(index), _int(total), _int(used), _int(util)]
        gpus.append({
            "uuid": uuid,
            "index": nums[0] if nums[0] is not None else len(gpus),
            "name": name,
            "memory_total_mib": nums[1] or 0,
            "memory_used_mib": nums[2] or 0,
            "utilization_pct": min(max(nums[3] or 0, 0), 100),
            "valid": bool(uuid) and all(n is not None for n in nums),
        })
    return gpus


def sample_util() -> Dict[str, int]:
    """전송 사이사이 사용률만 측정 (uuid → %). 실패하면 빈 dict."""
    try:
        rows = _rows(run(UTIL_QUERY, timeout=5.0))
    except CollectError:
        return {}
    out = {}
    for row in rows:
        if len(row) >= 2 and _int(row[1]) is not None:
            out[row[0]] = min(max(_int(row[1]), 0), 100)
    return out


def parse_apps(text: str) -> List[dict]:
    apps = []
    for row in _rows(text):
        if len(row) < 2:
            continue
        pid = _int(row[1])
        if pid is None:
            continue
        apps.append({"gpu_uuid": row[0], "pid": pid, "used_mib": _int(row[2]) if len(row) > 2 else None})
    return apps


def pid_owner(pid: int) -> Optional[str]:
    try:
        import pwd  # Linux 전용 (Windows에서 테스트할 때 import 오류 방지)

        return pwd.getpwuid(os.stat(f"/proc/{pid}").st_uid).pw_name
    except (OSError, KeyError, ImportError):
        return None  # 다른 PID namespace(컨테이너) 프로세스 등


def to_alias(username: Optional[str], alias_map: Dict[str, str]) -> str:
    if username and username in alias_map:
        return alias_map[username]
    return username or UNREGISTERED


def collect(alias_map: Dict[str, str], owner=pid_owner) -> List[dict]:
    """GPU 목록을 반환. nvidia-smi 자체가 실패하면 CollectError."""
    gpus = parse_gpus(run(GPU_QUERY))
    if not gpus:
        raise CollectError("no GPU rows")
    try:
        apps = parse_apps(run(APPS_QUERY))
        apps_ok = True
    except CollectError:
        apps, apps_ok = [], False

    by_gpu: Dict[str, List[dict]] = {}
    for a in apps:
        by_gpu.setdefault(a["gpu_uuid"], []).append(a)

    for g in gpus:
        procs = by_gpu.get(g["uuid"], [])
        g["process_count"] = len(procs)
        g["users"] = sorted({to_alias(owner(p["pid"]), alias_map) for p in procs})
        if not apps_ok:
            g["valid"] = False  # 프로세스 정보가 없으면 불완전 수집
    return gpus
