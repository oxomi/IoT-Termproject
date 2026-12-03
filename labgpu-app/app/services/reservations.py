"""예약 생성·조회.

생성 순서: 트랜잭션 → GPU 행 SELECT FOR UPDATE → 상태 재평가 → 검증 → [start,end) 겹침 검사 → INSERT
→ 상태 재평가(RESERVED 반영) → COMMIT.
겹침 조건: existing.start_at < new.end_at AND existing.end_at > new.start_at (인접 예약은 허용)
"""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import Settings
from app.errors import ApiError
from app.models import Gpu, GpuState, Reservation, ReservationStatus, User
from app.schemas import ReservationOut
from app.services.state import apply_state

PAST_GRACE = timedelta(seconds=60)


def to_out(r: Reservation, me: User) -> ReservationOut:
    return ReservationOut(
        id=r.id,
        gpu_id=r.gpu_id,
        gpu_index=r.gpu.gpu_index,
        gpu_model=r.gpu.model,
        server_name=r.gpu.server.display_name,
        user_display_name=r.user.display_name,
        is_mine=r.user_id == me.id,
        start_at=r.start_at,
        end_at=r.end_at,
        status=r.status,
        created_at=r.created_at,
    )


def create_reservation(db: Session, me: User, gpu_id: uuid.UUID, start_at: datetime, end_at: datetime,
                       now: datetime, s: Settings) -> Reservation:
    start_at = start_at.astimezone(timezone.utc)
    end_at = end_at.astimezone(timezone.utc)

    if start_at >= end_at:
        raise ApiError(422, "INVALID_RANGE", "종료 시각은 시작 시각보다 늦어야 합니다.")
    if end_at - start_at > timedelta(hours=s.max_reservation_hours):
        raise ApiError(422, "TOO_LONG", f"예약은 최대 {s.max_reservation_hours}시간까지 가능합니다.")
    if start_at < now - PAST_GRACE:
        raise ApiError(422, "START_IN_PAST", "시작 시각은 현재 이후여야 합니다.")

    try:
        gpu = db.execute(select(Gpu).where(Gpu.id == gpu_id).with_for_update()).scalar_one_or_none()
        if gpu is None:
            raise ApiError(404, "GPU_NOT_FOUND", "GPU를 찾을 수 없습니다.")

        state = apply_state(db, gpu, now, s)
        if state is GpuState.UNKNOWN:
            raise ApiError(409, "GPU_UNKNOWN", "GPU 상태를 확인할 수 없어 예약할 수 없습니다.")

        immediate = start_at <= now + timedelta(seconds=s.immediate_window_seconds)
        if immediate:
            fresh = gpu.last_collected_at is not None and (
                now - gpu.last_collected_at
            ).total_seconds() <= s.immediate_fresh_seconds
            if state is not GpuState.AVAILABLE or not fresh:
                raise ApiError(409, "GPU_NOT_AVAILABLE",
                               "지금 바로 사용할 수 있는 GPU가 아닙니다. 이후 시간으로 예약해 주세요.")

        conflict = db.execute(
            select(Reservation).options(joinedload(Reservation.user)).where(
                Reservation.gpu_id == gpu.id,
                Reservation.status == ReservationStatus.CONFIRMED.value,
                Reservation.start_at < end_at,
                Reservation.end_at > start_at,
            ).order_by(Reservation.start_at).limit(1)
        ).scalar_one_or_none()
        if conflict:
            raise ApiError(409, "RESERVATION_CONFLICT", "이미 예약된 시간입니다.", conflict={
                "start_at": conflict.start_at.isoformat(),
                "end_at": conflict.end_at.isoformat(),
                "user_display_name": conflict.user.display_name,
                "is_mine": conflict.user_id == me.id,
            })

        r = Reservation(gpu_id=gpu.id, user_id=me.id, start_at=start_at, end_at=end_at,
                        status=ReservationStatus.CONFIRMED.value, created_at=now)
        db.add(r)
        db.flush()
        apply_state(db, gpu, now, s)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return db.execute(
        select(Reservation)
        .options(joinedload(Reservation.gpu).joinedload(Gpu.server), joinedload(Reservation.user))
        .where(Reservation.id == r.id)
    ).scalar_one()


def cancel_reservation(db: Session, me: User, reservation_id: uuid.UUID, now: datetime, s: Settings) -> str:
    """본인 예약 취소. 시작 전이면 '취소', 진행 중이면 '반납'(지금 종료). 끝난 예약은 409.

    잠금 순서는 생성과 같게 GPU → 예약. 취소로 RESERVED가 풀리면 같은 트랜잭션에서 상태 재평가·알림까지 처리.
    """
    try:
        gpu_id = db.execute(
            select(Reservation.gpu_id).where(Reservation.id == reservation_id, Reservation.user_id == me.id)
        ).scalar_one_or_none()
        if gpu_id is None:  # 남의 예약도 존재 여부를 드러내지 않음
            raise ApiError(404, "RESERVATION_NOT_FOUND", "예약을 찾을 수 없습니다.")
        gpu = db.execute(select(Gpu).where(Gpu.id == gpu_id).with_for_update()).scalar_one()
        r = db.execute(select(Reservation).where(Reservation.id == reservation_id).with_for_update()).scalar_one()

        if r.status == ReservationStatus.CANCELLED.value:
            db.commit()
            return "already_cancelled"
        if r.end_at <= now:
            raise ApiError(409, "RESERVATION_ENDED", "이미 끝난 예약입니다.")

        result = "returned" if r.start_at <= now else "cancelled"
        r.status = ReservationStatus.CANCELLED.value
        db.flush()
        apply_state(db, gpu, now, s)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def list_reservations(db: Session, me: User, now: datetime, gpu_id: uuid.UUID | None, mine: bool,
                      from_: datetime | None, to: datetime | None) -> list[ReservationOut]:
    q = (
        select(Reservation)
        .options(joinedload(Reservation.gpu).joinedload(Gpu.server), joinedload(Reservation.user))
        .where(Reservation.status == ReservationStatus.CONFIRMED.value)
        .order_by(Reservation.start_at)
        .limit(500)
    )
    if gpu_id:
        q = q.where(Reservation.gpu_id == gpu_id)
    if mine:
        q = q.where(Reservation.user_id == me.id)
    # 기본: 아직 끝나지 않은 예약
    q = q.where(Reservation.end_at > (from_ or now))
    if to:
        q = q.where(Reservation.start_at < to)
    return [to_out(r, me) for r in db.execute(q).scalars().all()]
