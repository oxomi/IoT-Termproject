"""가용 알림 구독과 알림함."""
import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.config import Settings
from app.errors import ApiError
from app.models import Gpu, GpuState, Notification, Subscription, SubscriptionStatus, User
from app.schemas import NotificationOut, SubscribeResult, SubscriptionOut
from app.services.state import apply_state


def sub_out(s: Subscription) -> SubscriptionOut:
    return SubscriptionOut(
        id=s.id, gpu_id=s.gpu_id, gpu_index=s.gpu.gpu_index, gpu_model=s.gpu.model,
        status=s.status, created_at=s.created_at, triggered_at=s.triggered_at,
    )


def subscribe(db: Session, me: User, gpu_id: uuid.UUID, now: datetime, s: Settings) -> SubscribeResult:
    try:
        gpu = db.execute(select(Gpu).where(Gpu.id == gpu_id).with_for_update()).scalar_one_or_none()
        if gpu is None:
            raise ApiError(404, "GPU_NOT_FOUND", "GPU를 찾을 수 없습니다.")
        state = apply_state(db, gpu, now, s)

        if state is GpuState.AVAILABLE:
            db.commit()
            return SubscribeResult(status="already_available", subscription=None,
                                   message=f"GPU {gpu.gpu_index}은(는) 지금 사용 가능합니다.")

        existing = db.execute(
            select(Subscription).options(joinedload(Subscription.gpu)).where(
                Subscription.user_id == me.id,
                Subscription.gpu_id == gpu.id,
                Subscription.status == SubscriptionStatus.PENDING.value,
            )
        ).scalar_one_or_none()
        if existing:
            db.commit()
            return SubscribeResult(status="existing", subscription=sub_out(existing),
                                   message="이미 알림을 신청했습니다.")

        sub = Subscription(gpu_id=gpu.id, user_id=me.id, status=SubscriptionStatus.PENDING.value, created_at=now)
        db.add(sub)
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(sub, attribute_names=["gpu"])
    return SubscribeResult(status="created", subscription=sub_out(sub),
                           message=f"GPU {gpu.gpu_index}이(가) 비면 알려드릴게요.")


def list_subscriptions(db: Session, me: User, status: str | None) -> list[SubscriptionOut]:
    q = (
        select(Subscription).options(joinedload(Subscription.gpu))
        .where(Subscription.user_id == me.id).order_by(Subscription.created_at.desc()).limit(200)
    )
    if status:
        q = q.where(Subscription.status == status)
    return [sub_out(x) for x in db.execute(q).scalars().all()]


def cancel_subscription(db: Session, me: User, sub_id: uuid.UUID) -> None:
    res = db.execute(
        update(Subscription)
        .where(Subscription.id == sub_id, Subscription.user_id == me.id,
               Subscription.status == SubscriptionStatus.PENDING.value)
        .values(status=SubscriptionStatus.CANCELLED.value)
    )
    if res.rowcount == 0:
        db.rollback()
        raise ApiError(404, "NOT_FOUND", "취소할 수 있는 구독이 없습니다.")
    db.commit()


def list_notifications(db: Session, me: User, unread_only: bool) -> tuple[list[NotificationOut], int]:
    q = select(Notification).where(Notification.user_id == me.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.execute(q.order_by(Notification.created_at.desc()).limit(100)).scalars().all()
    unread = db.execute(
        select(func.count()).select_from(Notification)
        .where(Notification.user_id == me.id, Notification.read_at.is_(None))
    ).scalar_one()
    items = [NotificationOut(id=n.id, gpu_id=n.gpu_id, message=n.message, created_at=n.created_at,
                             read_at=n.read_at) for n in rows]
    return items, unread


def mark_read(db: Session, me: User, notification_id: uuid.UUID, now: datetime) -> NotificationOut:
    # 다른 사용자의 알림은 존재 여부를 드러내지 않도록 404
    n = db.execute(
        select(Notification).where(Notification.id == notification_id, Notification.user_id == me.id)
    ).scalar_one_or_none()
    if n is None:
        raise ApiError(404, "NOT_FOUND", "알림을 찾을 수 없습니다.")
    if n.read_at is None:
        n.read_at = now
        db.commit()
    return NotificationOut(id=n.id, gpu_id=n.gpu_id, message=n.message, created_at=n.created_at, read_at=n.read_at)
