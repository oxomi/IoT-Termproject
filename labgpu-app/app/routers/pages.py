"""HTML 화면. 데이터는 페이지의 JS가 REST API로 가져온다(UI에 수치 하드코딩 없음)."""
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import Settings, get_settings
from app.models import User
from app.security import get_optional_user

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


def static_url(path: str) -> str:
    """정적 파일 주소에 수정 시각 버전을 붙인다. 파일이 바뀌면 주소가 바뀌어 브라우저가 옛 캐시를 쓰지 않는다."""
    try:
        v = int((STATIC_DIR / path).stat().st_mtime)
    except OSError:
        v = 0
    return f"/static/{path}?v={v}"


templates.env.globals["static_url"] = static_url


def _page(name: str, request: Request, user: User | None, s: Settings, active: str):
    if user is None:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(request, name, {
        "user": user,
        "csrf_token": request.session.get("csrf", ""),
        "poll_seconds": s.ui_poll_seconds,
        "active": active,
        "mail_enabled": s.mail_configured,
    })


@router.get("/login")
def login_page(request: Request, user: User | None = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {})


@router.get("/signup")
def signup_page(request: Request, user: User | None = Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "signup.html", {})


@router.get("/")
def dashboard(request: Request, user: User | None = Depends(get_optional_user), s: Settings = Depends(get_settings)):
    return _page("dashboard.html", request, user, s, "dashboard")


@router.get("/reservations")
def reservations_page(request: Request, user: User | None = Depends(get_optional_user),
                      s: Settings = Depends(get_settings)):
    return _page("reservations.html", request, user, s, "reservations")


@router.get("/notifications")
def notifications_page(request: Request, user: User | None = Depends(get_optional_user),
                       s: Settings = Depends(get_settings)):
    return _page("notifications.html", request, user, s, "notifications")
