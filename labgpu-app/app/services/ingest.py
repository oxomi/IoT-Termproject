"""Agent 스냅샷 수집.

- 같은 (server_id, sample_id)는 재처리하지 않고 duplicate 응답
- 이전보다 오래된(역순) 샘플, stale 기준보다 오래된 샘플, 미래 시각 샘플은 무시
- 스냅샷에 빠진 GPU, 전체 수집 실패(valid=false)는 UNKNOWN 처리
- Agent가 sent_at을 보내면 시계 차이(수신 시각 - sent_at)만큼 collected_at을 보정
- 서버 행 → GPU 행 순서로 잠근 뒤 상태 재평가·알림까지 한 트랜잭션에서 처리
"""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models import AgentSample, Gpu, GpuServer, GpuSample
from app.schemas import SnapshotIn
from app.services.state import apply_state, is_busy, next_idle_since

FUTURE_TOLERANCE = timedelta(seconds=60)


def ingest_snapshot(db: Session, snap: SnapshotIn, now: datetime, s: Settings) -> tuple[str, str | None]:
    server = db.execute(
        select(GpuServer).where(GpuServer.id == snap.server_id).with_for_update()
    ).scalar_one_or_none()
    if server is None:
        raise ApiError(403, "UNKNOWN_SERVER", "등록되지 않은 서버입니다.")
    if server.source != snap.source:
        raise ApiError(403, "SOURCE_MISMATCH", "서버에 등록된 source와 다릅니다.")

    collected_at = snap.collected_at
    if snap.sent_at is not None:
        collected_at = collected_at + (now - snap.sent_at)
    prev_latest = db.execute(
        select(func.max(AgentSample.collected_at)).where(AgentSample.server_id == server.id)
    ).scalar_one()

    reason = None
    if collected_at > now + FUTURE_TOLERANCE:
        reason = "future_timestamp"
    elif prev_latest is not None and collected_at <= prev_latest:
        reason = "out_of_order"
    elif (now - collected_at).total_seconds() > s.stale_seconds:
        reason = "too_old"

    inserted = db.execute(
        pg_insert(AgentSample)
        .values(
            server_id=server.id,
            sample_id=snap.sample_id,
            # 미래 시각 샘플을 그대로 저장하면 이후 정상 샘플이 전부 out_of_order가 되므로 수신 시각으로 기록
            collected_at=now if reason == "future_timestamp" else collected_at,
            received_at=now,
            valid=snap.valid,
        )
        .on_conflict_do_nothing(constraint="uq_agent_samples_server_sample")
        .returning(AgentSample.id)
    ).scalar_one_or_none()
    if inserted is None:
        db.rollback()
        return "duplicate", None

    if reason:
        db.commit()  # sample_id는 기록해 두어 재전송 시 duplicate로 처리
        return "ignored", reason

    gpus = {
        g.gpu_uuid: g
        for g in db.execute(
            select(Gpu).where(Gpu.server_id == server.id).order_by(Gpu.id).with_for_update()
        ).scalars()
    }
    seen: set[str] = set()

    if snap.valid:
        for item in snap.gpus:
            if item.uuid in seen:
                continue
            seen.add(item.uuid)
            gpu = gpus.get(item.uuid)
            if gpu is None:
                gpu = Gpu(server_id=server.id, gpu_uuid=item.uuid, gpu_index=item.index, model=item.name,
                          valid=False, users_json=[], state="UNKNOWN")
                db.add(gpu)
                db.flush()
                gpus[item.uuid] = gpu

            busy = is_busy(item.process_count, item.memory_used_mib, item.utilization_pct, s)
            gpu.idle_since = next_idle_since(
                prev_idle_since=gpu.idle_since,
                prev_collected_at=gpu.last_collected_at,
                prev_valid=gpu.valid,
                collected_at=collected_at,
                valid=item.valid,
                busy=busy,
                s=s,
            )
            gpu.compute_idle_since = next_idle_since(
                prev_idle_since=gpu.compute_idle_since,
                prev_collected_at=gpu.last_collected_at,
                prev_valid=gpu.valid,
                collected_at=collected_at,
                valid=item.valid,
                busy=max(item.utilization_pct, item.utilization_max_pct or 0) > s.busy_util_pct,
                s=s,
            )
            gpu.gpu_index = item.index
            gpu.model = item.name or gpu.model
            gpu.memory_total_mib = item.memory_total_mib
            gpu.memory_used_mib = item.memory_used_mib
            gpu.utilization_pct = item.utilization_pct
            gpu.process_count = item.process_count
            gpu.users_json = list(dict.fromkeys(item.users))
            gpu.valid = item.valid
            gpu.last_collected_at = collected_at

            db.add(GpuSample(
                agent_sample_id=inserted,
                gpu_id=gpu.id,
                valid=item.valid,
                memory_used_mib=item.memory_used_mib,
                utilization_pct=item.utilization_pct,
                process_count=item.process_count,
                users_json=gpu.users_json,
            ))

    # 이번 스냅샷에 없는 GPU(또는 수집 전체 실패) → 오류로 표시
    for uuid_, gpu in gpus.items():
        if uuid_ not in seen:
            gpu.valid = False
            gpu.idle_since = None
            gpu.compute_idle_since = None

    for gpu in gpus.values():
        apply_state(db, gpu, now, s)

    db.commit()
    return "accepted", None
