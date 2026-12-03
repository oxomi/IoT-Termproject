from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import User
from app.schemas import LoginIn, MeOut, MeUpdateIn, SignupIn
from app.security import get_current_user, hash_password, login_session, require_csrf, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _me(request: Request, user: User) -> MeOut:
    return MeOut(id=user.id, username=user.username, display_name=user.display_name, email=user.email,
                 email_enabled=user.email_enabled,
                 csrf_token=request.session.get("csrf", ""))


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if not verify_password(user.password_hash if user else None, body.password):
        raise ApiError(401, "INVALID_CREDENTIALS", "아이디 또는 비밀번호가 올바르지 않습니다.")
    login_session(request, user)
    return _me(request, user)


@router.post("/signup", response_model=MeOut, status_code=201)
def signup(body: SignupIn, request: Request, db: Session = Depends(get_db)):
    if db.execute(select(User.id).where(User.username == body.username)).first():
        raise ApiError(409, "USERNAME_TAKEN", "이미 사용 중인 아이디입니다.")
    user = User(username=body.username, display_name=body.username, email=body.email,
                password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # 동시에 같은 아이디로 가입한 경우
        db.rollback()
        raise ApiError(409, "USERNAME_TAKEN", "이미 사용 중인 아이디입니다.")
    login_session(request, user)
    return _me(request, user)


@router.post("/logout", status_code=204)
def logout(request: Request):
    request.session.clear()
    return Response(status_code=204)


@router.get("/me", response_model=MeOut)
def me(request: Request, user: User = Depends(get_current_user)):
    return _me(request, user)


@router.patch("/me", response_model=MeOut)
def update_me(body: MeUpdateIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_csrf)):
    """알림 메일 주소·메일 알림 켜기/끄기. 보낸 필드만 반영."""
    if "email" in body.model_fields_set:
        user.email = body.email
    if body.email_enabled is not None:
        user.email_enabled = body.email_enabled
    db.commit()
    return _me(request, user)
