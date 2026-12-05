"""메일 알림 발송 워커 (outbox 방식).

알림은 상태 전환 트랜잭션 안에서 email_status='PENDING'으로만 기록되고,
이 워커가 커밋된 PENDING 알림을 하나씩 잠가(SKIP LOCKED) SMTP로 보낸다.
  - 성공 → SENT, 실패 → attempts+1 (mail_max_attempts 도달 시 FAILED)
  - mail_max_age_minutes보다 오래된 알림 → EXPIRED (뒤늦은 '비었음' 메일 방지)
여러 인스턴스가 동시에 돌아도 SKIP LOCKED로 같은 알림을 두 번 보내지 않는다.
"""
import asyncio
import logging
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.config import Settings, get_settings
from app.db import get_sessionmaker, utcnow
from app.models import Notification

log = logging.getLogger("labgpu.mailer")

Sender = Callable[[Settings, str, str, str], None]


def send_mail(s: Settings, to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = s.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if s.smtp_security == "ssl":
        server = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15)
    else:
        server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
    with server:
        if s.smtp_security == "starttls":
            server.starttls()
        if s.smtp_username:
            server.login(s.smtp_username, s.smtp_password)
        server.send_message(msg)


def compose(n: Notification, s: Settings) -> tuple[str, str]:
    subject = f"[언제비어?] GPU {n.gpu.gpu_index} 사용 가능"
    body = (
        f"{n.message}\n\n"
        f"대시보드에서 바로 예약하세요: {s.app_base_url.rstrip('/')}/\n\n"
        "이 알림은 신청 1건당 한 번만 발송됩니다. 다시 받으려면 대시보드에서 '알림 신청'을 눌러 주세요.\n"
    )
    return subject, body


def process_outbox(s: Settings, now: datetime | None = None, sender: Sender = send_mail, limit: int = 20) -> int:
    """PENDING 메일을 최대 limit건 처리하고 발송 성공 건수를 반환."""
    sent = 0
    tried: list = []
    with get_sessionmaker()() as db:
        for _ in range(limit):
            q = (
                select(Notification)
                .options(joinedload(Notification.user), joinedload(Notification.gpu))
                .where(Notification.email_status == "PENDING")
                .order_by(Notification.created_at)
                .limit(1)
                .with_for_update(skip_locked=True, of=Notification)
            )
            if tried:
                q = q.where(Notification.id.not_in(tried))  # 이번 회차에 실패한 건은 다음 회차에 재시도
            n = db.execute(q).unique().scalar_one_or_none()
            if n is None:
                break
            tried.append(n.id)
            t = now or utcnow()

            if not n.user.email or not n.user.email_enabled:
                n.email_status = None  # 그사이 메일 주소를 지우거나 메일 알림을 끈 경우
            elif t - n.created_at > timedelta(minutes=s.mail_max_age_minutes):
                n.email_status = "EXPIRED"
            else:
                subject, body = compose(n, s)
                try:
                    sender(s, n.user.email, subject, body)
                    n.email_status = "SENT"
                    n.emailed_at = t
                    sent += 1
                except Exception as e:  # SMTP 오류·타임아웃
                    n.email_attempts += 1
                    if n.email_attempts >= s.mail_max_attempts:
                        n.email_status = "FAILED"
                    log.warning('Mail delivery failed', extra={
                        'event': 'mail_delivery_failed', 'attempt': n.email_attempts,
                        'max_attempts': s.mail_max_attempts, 'error_type': type(e).__name__,
                    })
            db.commit()
    return sent


async def run_forever() -> None:
    s = get_settings()
    log.info("mail worker started (%s:%s)", s.smtp_host, s.smtp_port)
    while True:
        try:
            await asyncio.to_thread(process_outbox, s)
        except Exception as error:
            log.error('Mail worker failed', extra={
                'event': 'mail_worker_failed', 'error_type': type(error).__name__,
            })
        await asyncio.sleep(s.mail_interval_seconds)
