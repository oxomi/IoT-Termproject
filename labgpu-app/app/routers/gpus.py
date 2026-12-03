import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db, get_now
from app.errors import ApiError
from app.models import User
from app.schemas import GpuListOut, GpuOut
from app.security import get_current_user
from app.services.gpus import list_gpus

router = APIRouter(prefix="/api/v1/gpus", tags=["gpus"])


@router.get("", response_model=GpuListOut)
def get_gpus(server_id: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(get_current_user), now: datetime = Depends(get_now)):
    return list_gpus(db, user, now, server_id=server_id)


@router.get("/{gpu_id}", response_model=GpuOut)
def get_gpu(gpu_id: uuid.UUID, db: Session = Depends(get_db),
            user: User = Depends(get_current_user), now: datetime = Depends(get_now)):
    out = list_gpus(db, user, now, gpu_id=gpu_id)
    if not out.items:
        raise ApiError(404, "GPU_NOT_FOUND", "GPU를 찾을 수 없습니다.")
    return out.items[0]
