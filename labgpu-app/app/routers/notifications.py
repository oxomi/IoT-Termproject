import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db, get_now
from app.models import User
from app.schemas import NotificationListOut, NotificationOut
from app.security import get_current_user, require_csrf
from app.services.subscriptions import list_notifications, mark_read

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListOut)
def get_notifications(unread_only: bool = False, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    items, unread = list_notifications(db, user, unread_only)
    return NotificationListOut(items=items, unread_count=unread)


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def read_notification(notification_id: uuid.UUID, db: Session = Depends(get_db),
                      user: User = Depends(require_csrf), now: datetime = Depends(get_now)):
    return mark_read(db, user, notification_id, now)
