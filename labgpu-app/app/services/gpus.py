"""대시보드용 GPU 목록 조회(읽기 전용).

예상 종료 시각: 실제 사용자(Agent가 보낸 가명)와 일치하는 진행 중 예약의 종료 시각.
  - 일치하는 진행 중 예약 → SCHEDULED
  - 일치하는 예약이 이미 끝났는데 계속 사용 중 → OVERDUE (종료 초과)
  - 그 외 사용 중 → UNREGISTERED (미등록)
"""
import uuid
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Gpu,
    GpuState,
    Reservation,
    ReservationStatus,
    Subscription,
    SubscriptionStatus,
    User,
)
from app.config import get_settings
from app.schemas import GpuCounts, GpuListOut, GpuOut, ReservationBrief
from app.services.state import is_idle_hold, reading_of

_COUNT_KEY = {
    GpuState.IN_USE.value: "in_use",
    GpuState.AVAILABLE.value: "available",
    GpuState.RESERVED.value: "reserved",
    GpuState.CHECKING.value: "checking",
    GpuState.UNKNOWN.value: "unknown",
}


def _brief(r: Reservation, me: User) -> ReservationBrief:
    return ReservationBrief(
        id=r.id, start_at=r.start_at, end_at=r.end_at,
        user_display_name=r.user.display_name, is_mine=r.user_id == me.id,
    )


def _matches(r: Reservation, users: list[str]) -> bool:
    """Agent가 보낸 사용자 가명이 예약자의 웹 아이디(또는 CLI로 지정한 alias)와 같으면 같은 사람."""
    return (r.user.gpu_account_alias or r.user.username) in users


def build_gpu_out(gpu: Gpu, reservations: list[Reservation], me: User, now: datetime, pending: dict) -> GpuOut:
    current = next((r for r in reservations if r.start_at <= now < r.end_at), None)
    upcoming = next((r for r in reservations if r.start_at > now), None)

    expected_end_at = None
    end_status = None
    if gpu.state == GpuState.IN_USE.value:
        users = list(gpu.users_json or [])
        active = [r for r in reservations if r.start_at <= now < r.end_at and _matches(r, users)]
        if not active and current is not None and not users:
            active = [current]  # 사용자 정보가 없으면 진행 중 예약을 기준으로 표시
        ended = [r for r in reservations if r.end_at <= now and _matches(r, users)]
        if active:
            expected_end_at, end_status = max(r.end_at for r in active), "SCHEDULED"
        elif ended:
            expected_end_at, end_status = max(r.end_at for r in ended), "OVERDUE"
        else:
            end_status = "UNREGISTERED"

    return GpuOut(
        id=gpu.id,
        server_id=gpu.server_id,
        server_name=gpu.server.display_name,
        gpu_index=gpu.gpu_index,
        model=gpu.model,
        state=gpu.state,
        memory_used_mib=gpu.memory_used_mib,
        memory_total_mib=gpu.memory_total_mib,
        utilization_pct=gpu.utilization_pct,
        process_count=gpu.process_count,
        users=list(gpu.users_json or []),
        expected_end_at=expected_end_at,
        end_status=end_status,
        last_collected_at=gpu.last_collected_at,
        state_changed_at=gpu.state_changed_at,
        source=gpu.server.source,
        current_reservation=_brief(current, me) if current else None,
        next_reservation=_brief(upcoming, me) if upcoming else None,
        my_subscription_pending=gpu.id in pending,
        my_subscription_id=pending.get(gpu.id),
        idle_hold=gpu.state == GpuState.IN_USE.value and is_idle_hold(reading_of(gpu), get_settings()),
        compute_idle_since=gpu.compute_idle_since,
    )


def list_gpus(db: Session, me: User, now: datetime, server_id: str | None = None,
              gpu_id: uuid.UUID | None = None) -> GpuListOut:
    q = select(Gpu).options(joinedload(Gpu.server)).order_by(Gpu.server_id, Gpu.gpu_index)
    if server_id:
        q = q.where(Gpu.server_id == server_id)
    if gpu_id:
        q = q.where(Gpu.id == gpu_id)
    gpus = db.execute(q).scalars().all()
    ids = [g.id for g in gpus]

    by_gpu: dict[uuid.UUID, list[Reservation]] = defaultdict(list)
    pending: dict[uuid.UUID, uuid.UUID] = {}  # gpu_id → 내 PENDING 구독 id
    if ids:
        rows = db.execute(
            select(Reservation)
            .options(joinedload(Reservation.user))
            .where(
                Reservation.gpu_id.in_(ids),
                Reservation.status == ReservationStatus.CONFIRMED.value,
                Reservation.end_at > now - timedelta(hours=24),
            )
            .order_by(Reservation.start_at)
        ).scalars().all()
        for r in rows:
            by_gpu[r.gpu_id].append(r)
        pending = dict(db.execute(
            select(Subscription.gpu_id, Subscription.id).where(
                Subscription.user_id == me.id,
                Subscription.status == SubscriptionStatus.PENDING.value,
                Subscription.gpu_id.in_(ids),
            )
        ).tuples().all())

    items = [build_gpu_out(g, by_gpu[g.id], me, now, pending) for g in gpus]
    counts = GpuCounts(total=len(items))
    for it in items:
        key = _COUNT_KEY.get(it.state)
        if key:
            setattr(counts, key, getattr(counts, key) + 1)
    return GpuListOut(items=items, counts=counts, server_time=now)
