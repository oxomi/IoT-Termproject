import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator


# ---------- auth ----------
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def _blank_to_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class SignupIn(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]{3,32}$")
    password: str = Field(min_length=1, max_length=256)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)  # 선택: 메일 알림용

    _email_blank = field_validator("email", mode="before")(_blank_to_none)


class MeUpdateIn(BaseModel):
    """보낸 필드만 바꾼다. email: null/빈값이면 주소 삭제, email_enabled: 메일 알림 켜기/끄기."""
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)
    email_enabled: bool | None = None

    _email_blank = field_validator("email", mode="before")(_blank_to_none)


class UserOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    email: str | None = None
    email_enabled: bool = True


class MeOut(UserOut):
    csrf_token: str


# ---------- agent ----------
class AgentGpuIn(BaseModel):
    uuid: str = Field(min_length=1, max_length=128)
    index: int = Field(ge=0)
    name: str = Field(max_length=128)
    memory_total_mib: int = Field(ge=0)
    memory_used_mib: int = Field(ge=0)
    utilization_pct: int = Field(ge=0, le=100)
    # 지난 전송 이후 5초 간격으로 측정한 사용률의 최댓값 (구버전 Agent는 없음 → utilization_pct 사용)
    utilization_max_pct: int | None = Field(default=None, ge=0, le=100)
    process_count: int = Field(ge=0)
    users: list[str] = Field(default_factory=list, max_length=64)
    valid: bool = True


class SnapshotIn(BaseModel):
    server_id: str = Field(min_length=1, max_length=64)
    sample_id: str = Field(min_length=1, max_length=64)
    collected_at: AwareDatetime
    # 전송 직전 Agent 시계 기준 시각. 있으면 (서버 수신 시각 - sent_at)만큼 collected_at을 보정해
    # GPU 서버 시계가 틀려도 동작하게 한다.
    sent_at: AwareDatetime | None = None
    source: Literal["real", "mock"]
    valid: bool = True  # nvidia-smi 자체가 실패하면 false (전체 GPU UNKNOWN)
    error: str | None = Field(default=None, max_length=500)
    gpus: list[AgentGpuIn] = Field(default_factory=list, max_length=64)


class SnapshotOut(BaseModel):
    status: Literal["accepted", "duplicate", "ignored"]
    reason: str | None = None


# ---------- gpus ----------
class ReservationBrief(BaseModel):
    id: uuid.UUID
    start_at: datetime
    end_at: datetime
    user_display_name: str
    is_mine: bool


class GpuOut(BaseModel):
    id: uuid.UUID
    server_id: str
    server_name: str
    gpu_index: int
    model: str
    state: str
    memory_used_mib: int
    memory_total_mib: int
    utilization_pct: int
    process_count: int
    users: list[str]
    expected_end_at: datetime | None
    # SCHEDULED(예약 종료 시각) / UNREGISTERED(사용 중인데 예약 없음) / OVERDUE(예약 끝났는데 계속 사용) / None
    end_status: str | None
    last_collected_at: datetime | None
    state_changed_at: datetime | None
    source: str
    current_reservation: ReservationBrief | None
    next_reservation: ReservationBrief | None
    my_subscription_pending: bool
    my_subscription_id: uuid.UUID | None = None  # 카드에서 바로 알림 취소할 때 사용
    # 프로세스가 VRAM을 잡고 있지만 사용률이 10분 이상 낮아 AVAILABLE로 본 경우
    idle_hold: bool = False
    compute_idle_since: datetime | None = None


class GpuCounts(BaseModel):
    total: int = 0
    in_use: int = 0
    available: int = 0
    reserved: int = 0
    checking: int = 0
    unknown: int = 0


class GpuListOut(BaseModel):
    items: list[GpuOut]
    counts: GpuCounts
    server_time: datetime


# ---------- reservations ----------
class ReservationIn(BaseModel):
    gpu_id: uuid.UUID
    start_at: AwareDatetime
    end_at: AwareDatetime


class ReservationOut(BaseModel):
    id: uuid.UUID
    gpu_id: uuid.UUID
    gpu_index: int
    gpu_model: str
    server_name: str
    user_display_name: str
    is_mine: bool
    start_at: datetime
    end_at: datetime
    status: str
    created_at: datetime


class ReservationListOut(BaseModel):
    items: list[ReservationOut]


# ---------- subscriptions ----------
class SubscriptionIn(BaseModel):
    gpu_id: uuid.UUID


class SubscriptionOut(BaseModel):
    id: uuid.UUID
    gpu_id: uuid.UUID
    gpu_index: int
    gpu_model: str
    status: str
    created_at: datetime
    triggered_at: datetime | None


class SubscribeResult(BaseModel):
    status: Literal["created", "existing", "already_available"]
    message: str
    subscription: SubscriptionOut | None


class SubscriptionListOut(BaseModel):
    items: list[SubscriptionOut]


# ---------- notifications ----------
class NotificationOut(BaseModel):
    id: uuid.UUID
    gpu_id: uuid.UUID
    message: str
    created_at: datetime
    read_at: datetime | None


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int
