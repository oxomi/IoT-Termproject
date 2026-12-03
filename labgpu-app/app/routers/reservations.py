import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db, get_now
from app.models import User
from app.schemas import ReservationIn, ReservationListOut, ReservationOut
from app.security import get_current_user, require_csrf
from app.services.reservations import cancel_reservation, create_reservation, list_reservations, to_out

router = APIRouter(prefix="/api/v1/reservations", tags=["reservations"])


@router.get("", response_model=ReservationListOut)
def get_reservations(
    gpu_id: uuid.UUID | None = None,
    mine: bool = False,
    from_: AwareDatetime | None = Query(default=None, alias="from"),
    to: AwareDatetime | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    now: datetime = Depends(get_now),
):
    return ReservationListOut(items=list_reservations(db, user, now, gpu_id, mine, from_, to))


@router.post("", response_model=ReservationOut, status_code=201)
def post_reservation(body: ReservationIn, db: Session = Depends(get_db), user: User = Depends(require_csrf),
                     now: datetime = Depends(get_now), s: Settings = Depends(get_settings)):
    r = create_reservation(db, user, body.gpu_id, body.start_at, body.end_at, now, s)
    return to_out(r, user)


@router.delete("/{reservation_id}")
def delete_reservation(reservation_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_csrf),
                       now: datetime = Depends(get_now), s: Settings = Depends(get_settings)):
    """본인 예약 취소(시작 전) 또는 반납(진행 중)."""
    result = cancel_reservation(db, user, reservation_id, now, s)
    return {"status": result}
