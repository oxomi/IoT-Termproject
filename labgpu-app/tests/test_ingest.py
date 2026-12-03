"""스냅샷 수집 + 상태 판별 통합 테스트 (PostgreSQL)."""
from sqlalchemy import func, select

from app.models import AgentSample, GpuState
from tests.conftest import get_gpu, gpu_item


def test_idle_sequence_becomes_available(db, ingest):
    for t in (0, 60, 120):
        assert ingest(t, [gpu_item()]) == ("accepted", None)
        assert get_gpu(db).state == GpuState.CHECKING.value
    ingest(180, [gpu_item()])
    assert get_gpu(db).state == GpuState.AVAILABLE.value


def test_busy_resets_idle(db, ingest):
    ingest(0, [gpu_item()])
    ingest(60, [gpu_item(busy=True)])
    assert get_gpu(db).state == GpuState.IN_USE.value
    assert get_gpu(db).idle_since is None
    for t in (120, 180, 240):
        ingest(t, [gpu_item()])
    assert get_gpu(db).state == GpuState.CHECKING.value
    ingest(300, [gpu_item()])
    assert get_gpu(db).state == GpuState.AVAILABLE.value


def test_duplicate_sample_id_is_not_reprocessed(db, ingest):
    ingest(0, [gpu_item()], sample_id="same")
    assert ingest(60, [gpu_item(busy=True)], sample_id="same") == ("duplicate", None)
    assert get_gpu(db).state == GpuState.CHECKING.value
    assert db.execute(select(func.count()).select_from(AgentSample)).scalar_one() == 1


def test_out_of_order_sample_ignored(db, ingest):
    ingest(60, [gpu_item()])
    status, reason = ingest(30, [gpu_item(busy=True)], now_delay=40)
    assert (status, reason) == ("ignored", "out_of_order")
    assert get_gpu(db).process_count == 0


def test_missing_gpu_and_invalid_snapshot_become_unknown(db, ingest):
    ingest(0, [gpu_item(0), gpu_item(1)])
    ingest(60, [gpu_item(0)])  # GPU 1 누락
    assert get_gpu(db, 1).state == GpuState.UNKNOWN.value
    assert get_gpu(db, 0).state == GpuState.CHECKING.value
    ingest(120, [], valid=False)  # nvidia-smi 실패
    assert get_gpu(db, 0).state == GpuState.UNKNOWN.value


def test_bad_agent_token_rejected_without_change(client, db, server):
    payload = {"server_id": "lab-server-01", "sample_id": "x1", "collected_at": "2026-12-01T03:00:00Z",
               "source": "real", "gpus": [gpu_item()]}
    r = client.post("/api/v1/agent/snapshots", json=payload, headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "INVALID_AGENT_TOKEN"
    assert db.execute(select(func.count()).select_from(AgentSample)).scalar_one() == 0


def test_agent_token_and_source_checked(client, db, server):
    base = {"server_id": "lab-server-01", "sample_id": "x2", "collected_at": "2026-12-01T03:00:00Z",
            "gpus": [gpu_item()]}
    r = client.post("/api/v1/agent/snapshots", json={**base, "source": "mock"},
                    headers={"Authorization": "Bearer test-agent-token"})
    assert r.status_code == 403
    r = client.post("/api/v1/agent/snapshots", json={**base, "source": "real"},
                    headers={"Authorization": "Bearer test-agent-token"})
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    # mock 서버는 전용 토큰만 허용
    r = client.post("/api/v1/agent/snapshots", json={**base, "server_id": "mock-server-01", "source": "mock"},
                    headers={"Authorization": "Bearer test-agent-token"})
    assert r.status_code == 401


def test_agent_clock_skew_corrected_by_sent_at(db, settings, server):
    """GPU 서버 시계가 2분 빠르면 sent_at 없이는 future_timestamp, 있으면 보정해서 수신."""
    from datetime import timedelta

    from app.services.ingest import ingest_snapshot
    from tests.conftest import at, snapshot

    skew = timedelta(seconds=130)
    snap = snapshot(at(0) + skew, [gpu_item(0)])
    assert ingest_snapshot(db, snap, at(1), settings) == ("ignored", "future_timestamp")

    snap = snapshot(at(10) + skew, [gpu_item(0)])
    snap.sent_at = at(11) + skew
    assert ingest_snapshot(db, snap, at(11), settings) == ("accepted", None)
    assert get_gpu(db, 0).last_collected_at == at(10)


def test_idle_hold_via_ingest(db, ingest):
    """프로세스 1개 + VRAM 5.3GB + 사용률 0%를 60초마다 3분 → AVAILABLE, 구간 최댓값이 오르면 즉시 IN_USE."""
    held = lambda util=0, umax=None: [gpu_item(0, process_count=1, memory_used_mib=5300, utilization_pct=util,
                                                 utilization_max_pct=umax)]
    for t in (0, 60, 120):
        ingest(t, held(umax=0))
        assert get_gpu(db, 0).state == GpuState.IN_USE.value
    ingest(180, held(umax=0))
    assert get_gpu(db, 0).state == GpuState.AVAILABLE.value
    # 전송 순간은 0%였지만 그 사이 5초 측정에서 80%가 있었으면 사용 중
    ingest(240, held(util=0, umax=80))
    assert get_gpu(db, 0).state == GpuState.IN_USE.value
