"""DB 모델. 모든 시각은 timestamptz(UTC)로 저장한다."""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class GpuState(str, enum.Enum):
    UNKNOWN = "UNKNOWN"
    IN_USE = "IN_USE"
    RESERVED = "RESERVED"
    AVAILABLE = "AVAILABLE"
    CHECKING = "CHECKING"


class ReservationStatus(str, enum.Enum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class SubscriptionStatus(str, enum.Enum):
    PENDING = "PENDING"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    # GPU 서버(Agent)가 보내는 사용자 가명과 매칭. 예상 종료 시각 계산에 사용.
    gpu_account_alias: Mapped[str | None] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # 알림 메일 주소 (선택). 없으면 메일 알림을 보내지 않는다.
    email: Mapped[str | None] = mapped_column(String(254))
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = _created_at()


class GpuServer(Base):
    __tablename__ = "gpu_servers"
    __table_args__ = (CheckConstraint("source IN ('real','mock')", name="ck_gpu_servers_source"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source: Mapped[str] = mapped_column(String(8), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    gpus: Mapped[list["Gpu"]] = relationship(back_populates="server")


class Gpu(Base):
    __tablename__ = "gpus"
    __table_args__ = (UniqueConstraint("server_id", "gpu_uuid", name="uq_gpus_server_uuid"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    server_id: Mapped[str] = mapped_column(ForeignKey("gpu_servers.id"), nullable=False)
    gpu_uuid: Mapped[str] = mapped_column(String(128), nullable=False)
    gpu_index: Mapped[int] = mapped_column(Integer, nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    memory_total_mib: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    memory_used_mib: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    utilization_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    process_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    users_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idle_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 사용률이 busy_util_pct 이하로 연속 유지되기 시작한 시각 (프로세스·VRAM과 무관). 유휴 점유 판별용
    compute_idle_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16), nullable=False, default=GpuState.UNKNOWN.value)
    state_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    server: Mapped[GpuServer] = relationship(back_populates="gpus")


class AgentSample(Base):
    __tablename__ = "agent_samples"
    __table_args__ = (UniqueConstraint("server_id", "sample_id", name="uq_agent_samples_server_sample"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    server_id: Mapped[str] = mapped_column(ForeignKey("gpu_servers.id"), nullable=False)
    sample_id: Mapped[str] = mapped_column(String(64), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False)


class GpuSample(Base):
    __tablename__ = "gpu_samples"
    __table_args__ = (UniqueConstraint("agent_sample_id", "gpu_id", name="uq_gpu_samples_sample_gpu"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    agent_sample_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_samples.id"), nullable=False)
    gpu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gpus.id"), nullable=False)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    memory_used_mib: Mapped[int] = mapped_column(Integer, nullable=False)
    utilization_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    process_count: Mapped[int] = mapped_column(Integer, nullable=False)
    users_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("start_at < end_at", name="ck_reservations_range"),
        CheckConstraint("status IN ('CONFIRMED','CANCELLED')", name="ck_reservations_status"),
        Index("ix_reservations_gpu_range", "gpu_id", "start_at", "end_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    gpu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gpus.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=ReservationStatus.CONFIRMED.value)
    created_at: Mapped[datetime] = _created_at()

    gpu: Mapped[Gpu] = relationship()
    user: Mapped[User] = relationship()


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','TRIGGERED','CANCELLED')", name="ck_subscriptions_status"),
        # 사용자·GPU별 PENDING 구독은 1개만
        Index(
            "uq_subscriptions_pending",
            "user_id",
            "gpu_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    gpu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gpus.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=SubscriptionStatus.PENDING.value)
    created_at: Mapped[datetime] = _created_at()
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gpu: Mapped[Gpu] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("ix_notifications_email_pending", "created_at", postgresql_where=text("email_status = 'PENDING'")),
        CheckConstraint("email_status IN ('PENDING','SENT','FAILED','EXPIRED')", name="ck_notifications_email_status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # 구독당 알림 1개 (UNIQUE)로 중복 생성 방지
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subscriptions.id"), unique=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    gpu_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("gpus.id"), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 메일 발송 대기열(outbox): 알림 생성 트랜잭션에서는 PENDING만 기록하고, 발송은 별도 워커가 한다.
    # NULL = 메일 대상 아님(메일 주소 없음)
    email_status: Mapped[str | None] = mapped_column(String(16))
    email_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    gpu: Mapped[Gpu] = relationship()
    user: Mapped[User] = relationship()
