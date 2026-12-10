"""GPU 상태 판별과 전환 처리.

판정 순서(위에서부터 우선):
  UNKNOWN   데이터 오류 / 수집 없음 / 최신 수집이 stale_seconds(150초) 초과
  IN_USE    프로세스 ≥1 또는 VRAM > busy_vram_mib 또는 사용률 > busy_util_pct
            단, 연산 사용률이 3분 연속 낮으면 유휴 점유로 보되 종료 초과 작업은 유지
  RESERVED  현재 진행 중 예약 또는 lead(10분) 안에 시작하는 예약 존재
  AVAILABLE idle_since 기준 180초 이상, 또는 종료 초과가 아닌 유휴 점유
  CHECKING  그 외 (idle이지만 180초 미충족)

AVAILABLE로 바뀌는 순간 같은 트랜잭션에서 PENDING 구독을 TRIGGERED로 바꾸고 알림을 만든다.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import (
    Gpu,
    GpuState,
    Notification,
    Reservation,
    ReservationStatus,
    Subscription,
    SubscriptionStatus,
    User,
)


@dataclass(frozen=True)
class GpuReading:
    valid: bool
    last_collected_at: datetime | None
    idle_since: datetime | None
    process_count: int
    memory_used_mib: int
    utilization_pct: int
    compute_idle_since: datetime | None = None


def is_busy(process_count: int, memory_used_mib: int, utilization_pct: int, s: Settings) -> bool:
    return process_count >= 1 or memory_used_mib > s.busy_vram_mib or utilization_pct > s.busy_util_pct


def is_idle_hold(r: GpuReading, s: Settings) -> bool:
    """프로세스·VRAM 때문에 busy지만 사용률이 idle_hold_seconds 이상 연속 낮은 상태 (예: 방치된 주피터 커널)."""
    return (
        r.valid
        and r.last_collected_at is not None
        and is_busy(r.process_count, r.memory_used_mib, r.utilization_pct, s)
        and r.compute_idle_since is not None
        and (r.last_collected_at - r.compute_idle_since).total_seconds() >= s.idle_hold_seconds
    )


def evaluate_state(r: GpuReading, now: datetime, has_imminent_reservation: bool, s: Settings,
                   overdue_occupancy: bool = False) -> GpuState:
    """순수 함수: DB 없이 테스트 가능."""
    if not r.valid or r.last_collected_at is None:
        return GpuState.UNKNOWN
    if (now - r.last_collected_at).total_seconds() > s.stale_seconds:
        return GpuState.UNKNOWN
    if is_busy(r.process_count, r.memory_used_mib, r.utilization_pct, s):
        if not is_idle_hold(r, s) or overdue_occupancy:
            return GpuState.IN_USE
        return GpuState.RESERVED if has_imminent_reservation else GpuState.AVAILABLE
    if has_imminent_reservation:
        return GpuState.RESERVED
    if r.idle_since is not None and (r.last_collected_at - r.idle_since).total_seconds() >= s.idle_required_seconds:
        return GpuState.AVAILABLE
    return GpuState.CHECKING


def next_idle_since(
    *,
    prev_idle_since: datetime | None,
    prev_collected_at: datetime | None,
    prev_valid: bool,
    collected_at: datetime,
    valid: bool,
    busy: bool,
    s: Settings,
) -> datetime | None:
    """새 샘플을 반영한 idle_since. busy·오류면 None, 공백(90초 초과)이나 첫 idle이면 이번 샘플 시각부터 다시 센다."""
    if not valid or busy:
        return None
    if (
        prev_idle_since is None
        or prev_collected_at is None
        or not prev_valid
        or (collected_at - prev_collected_at).total_seconds() > s.sample_gap_seconds
    ):
        return collected_at
    return prev_idle_since


def has_imminent_reservation(db: Session, gpu_id, now: datetime, s: Settings) -> bool:
    lead_end = now + timedelta(minutes=s.reservation_lead_minutes)
    q = select(Reservation.id).where(
        and_(
            Reservation.gpu_id == gpu_id,
            Reservation.status == ReservationStatus.CONFIRMED.value,
            Reservation.start_at <= lead_end,
            Reservation.end_at > now,
        )
    ).limit(1)
    return db.execute(q).first() is not None


def has_overdue_occupancy(db: Session, gpu: Gpu, now: datetime) -> bool:
    """현재 프로세스 사용자와 연결된 가장 최근 시작된 예약이 이미 끝났는지 확인한다."""
    users = [u for u in (gpu.users_json or []) if u != "unregistered"]
    if not users or gpu.process_count < 1:
        return False
    latest_end = db.execute(
        select(Reservation.end_at)
        .join(User, User.id == Reservation.user_id)
        .where(
            Reservation.gpu_id == gpu.id,
            Reservation.status == ReservationStatus.CONFIRMED.value,
            Reservation.start_at <= now,
            func.coalesce(User.gpu_account_alias, User.username).in_(users),
        )
        .order_by(Reservation.end_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return latest_end is not None and latest_end <= now


def reading_of(gpu: Gpu) -> GpuReading:
    return GpuReading(
        valid=gpu.valid,
        last_collected_at=gpu.last_collected_at,
        idle_since=gpu.idle_since,
        process_count=gpu.process_count,
        memory_used_mib=gpu.memory_used_mib,
        utilization_pct=gpu.utilization_pct,
        compute_idle_since=gpu.compute_idle_since,
    )


def apply_state(db: Session, gpu: Gpu, now: datetime, s: Settings) -> GpuState:
    """GPU 행이 이미 FOR UPDATE로 잠겨 있다고 가정한다. 상태를 재평가하고 바뀌면 저장·알림 처리."""
    new_state = evaluate_state(reading_of(gpu), now, has_imminent_reservation(db, gpu.id, now, s), s,
                               overdue_occupancy=has_overdue_occupancy(db, gpu, now))
    if gpu.state != new_state.value:
        gpu.state = new_state.value
        gpu.state_changed_at = now
        if new_state is GpuState.AVAILABLE:
            trigger_subscriptions(db, gpu, now)
    return new_state


def trigger_subscriptions(db: Session, gpu: Gpu, now: datetime) -> int:
    """PENDING 구독을 TRIGGERED로 바꾸고 구독별 알림 1개 생성. notifications.subscription_id UNIQUE로 중복 방지."""
    rows = db.execute(
        select(Subscription, User.email, User.email_enabled)
        .join(User, User.id == Subscription.user_id)
        .where(Subscription.gpu_id == gpu.id, Subscription.status == SubscriptionStatus.PENDING.value)
        .with_for_update(of=Subscription)
    ).all()
    subs = [sub for sub, _, _ in rows]
    for sub, email, email_enabled in rows:
        sub.status = SubscriptionStatus.TRIGGERED.value
        sub.triggered_at = now
        db.execute(
            pg_insert(Notification)
            .values(
                subscription_id=sub.id,
                user_id=sub.user_id,
                gpu_id=gpu.id,
                message=f"GPU {gpu.gpu_index} ({gpu.model})이 사용 가능해졌습니다.",
                created_at=now,
                # 발송은 메일 워커가 커밋 이후에 한다 (트랜잭션 안에서 SMTP 호출 금지)
                email_status="PENDING" if email and email_enabled else None,
            )
            .on_conflict_do_nothing(index_elements=["subscription_id"])
        )
    return len(subs)
