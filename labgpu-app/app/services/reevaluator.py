"""주기 재평가: 새 샘플이 없어도 예약 시작·종료, 수집 지연(stale)을 상태에 반영한다.
AVAILABLE 판정은 반드시 실제 샘플 시각(idle_since ~ last_collected_at)으로만 한다(타이머로 가용 처리 금지).
"""
import asyncio
import logging

from sqlalchemy import select

from app.config import Settings, get_settings
from app.db import get_sessionmaker, utcnow
from app.models import Gpu
from app.services.state import apply_state

log = logging.getLogger("labgpu.reevaluator")


def reevaluate_all(s: Settings) -> int:
    """GPU를 하나씩 잠그고 재평가한다. 바뀐 GPU 수를 반환."""
    changed = 0
    with get_sessionmaker()() as db:
        ids = db.execute(select(Gpu.id).order_by(Gpu.id)).scalars().all()
        for gpu_id in ids:
            gpu = db.execute(
                select(Gpu).where(Gpu.id == gpu_id).with_for_update(skip_locked=True)
            ).scalar_one_or_none()
            if gpu is None:  # 다른 트랜잭션이 처리 중이면 다음 주기에
                db.rollback()
                continue
            before = gpu.state
            apply_state(db, gpu, utcnow(), s)
            changed += before != gpu.state
            db.commit()
    return changed


async def run_forever() -> None:
    s = get_settings()
    while True:
        try:
            await asyncio.to_thread(reevaluate_all, s)
        except Exception as error:  # DB 일시 장애 등: 로그만 남기고 계속
            log.error('State reevaluation failed', extra={
                'event': 'reevaluate_failed', 'error_type': type(error).__name__,
            })
        await asyncio.sleep(s.reevaluate_interval_seconds)
