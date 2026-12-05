import secrets
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db, get_now
from app.errors import ApiError
from app.schemas import SnapshotIn, SnapshotOut
from app.services.ingest import ingest_snapshot

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])
log = logging.getLogger('labgpu.agent')


@router.post("/snapshots", response_model=SnapshotOut)
def post_snapshot(body: SnapshotIn, request: Request, db: Session = Depends(get_db),
                  now: datetime = Depends(get_now), s: Settings = Depends(get_settings)):
    auth = request.headers.get("Authorization", "")
    scheme, _, token = auth.partition(" ")
    expected = s.token_for_server(body.server_id)
    if scheme.lower() != "bearer" or not token or not secrets.compare_digest(token, expected):
        raise ApiError(401, "INVALID_AGENT_TOKEN", "Agent 토큰이 올바르지 않습니다.")
    status, reason = ingest_snapshot(db, body, now, s)
    log.log(logging.WARNING if status == 'ignored' else logging.INFO,
            'Agent snapshot processed', extra={
                'event': 'agent_snapshot', 'request_id': getattr(request.state, 'request_id', None),
                'server_id': body.server_id, 'snapshot_status': status, 'reason': reason,
            })
    return SnapshotOut(status=status, reason=reason)
