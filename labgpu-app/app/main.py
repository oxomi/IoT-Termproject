import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.errors import install_error_handlers
from app.observability import install_observability
from app.routers import agent, auth, gpus, health, notifications, pages, reservations, subscriptions
from app.services import mailer
from app.services.reevaluator import run_forever

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    tasks = []
    if s.reevaluate_enabled:
        tasks.append(asyncio.create_task(run_forever()))
    if s.mail_configured:
        tasks.append(asyncio.create_task(mailer.run_forever()))
    else:
        logging.getLogger("labgpu.mailer").info("SMTP 미설정: 메일 알림 비활성")
    yield
    for task in tasks:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="언제비어? API", version="0.2.0", lifespan=lifespan)
    install_observability(app)
    app.add_middleware(
        SessionMiddleware,
        secret_key=s.session_secret,
        session_cookie="labgpu_session",
        max_age=s.session_max_age_seconds,
        same_site="lax",
        https_only=s.session_https_only,
    )  # 쿠키는 HttpOnly(Starlette 기본)
    install_error_handlers(app)
    for r in (health.router, auth.router, gpus.router, reservations.router, subscriptions.router,
              notifications.router, agent.router, pages.router):
        app.include_router(r)
    app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
    return app


app = create_app()
