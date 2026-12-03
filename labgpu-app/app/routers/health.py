from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db import get_engine

router = APIRouter(tags=["health"])
APP_ROOT = Path(__file__).resolve().parents[2]


@router.get("/healthz")
def healthz():
    return {"status": "ok"}


@router.get("/readyz")
def readyz():
    """DB 연결 + 마이그레이션 적용 여부 확인. 실패 시 503."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        cfg = Config(str(APP_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(APP_ROOT / "migrations"))
        heads = set(ScriptDirectory.from_config(cfg).get_heads())
        with get_engine().connect() as conn:
            current = {r[0] for r in conn.execute(text("SELECT version_num FROM alembic_version"))}
        if current != heads:
            return JSONResponse({"status": "migration_pending"}, status_code=503)
    except Exception:
        return JSONResponse({"status": "db_unavailable"}, status_code=503)
    return {"status": "ready"}
