import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db, get_now
from app.models import User
from app.schemas import SubscribeResult, SubscriptionIn, SubscriptionListOut
from app.security import get_current_user, require_csrf
from app.services.subscriptions import cancel_subscription, list_subscriptions, subscribe

router = APIRouter(prefix="/api/v1/subscriptions", tags=["subscriptions"])


@router.post("", response_model=SubscribeResult, status_code=201,
             responses={200: {"model": SubscribeResult, "description": "기존 구독 또는 이미 가용"}})
def post_subscription(body: SubscriptionIn, db: Session = Depends(get_db), user: User = Depends(require_csrf),
                      now: datetime = Depends(get_now), s: Settings = Depends(get_settings)):
    result = subscribe(db, user, body.gpu_id, now, s)
    code = 201 if result.status == "created" else 200
    return JSONResponse(result.model_dump(mode="json"), status_code=code)


@router.get("", response_model=SubscriptionListOut)
def get_subscriptions(status: Literal["PENDING", "TRIGGERED", "CANCELLED"] | None = None,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return SubscriptionListOut(items=list_subscriptions(db, user, status))


@router.delete("/{sub_id}", status_code=204)
def delete_subscription(sub_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    cancel_subscription(db, user, sub_id)
    return Response(status_code=204)
