"""비밀번호 해시(argon2), 세션 사용자 조회, CSRF 검증."""
import secrets
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import User

_hasher = PasswordHasher()
# 존재하지 않는 사용자에도 같은 시간만큼 검증해 사용자 존재 여부가 드러나지 않게 한다.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))

CSRF_HEADER = "X-CSRF-Token"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def login_session(request: Request, user: User) -> str:
    request.session.clear()
    request.session["uid"] = str(user.id)
    request.session["csrf"] = secrets.token_urlsafe(32)
    return request.session["csrf"]


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    uid = request.session.get("uid")
    if not uid:
        return None
    try:
        return db.get(User, uuid.UUID(uid))
    except ValueError:
        return None


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    return user


def require_csrf(request: Request, user: User = Depends(get_current_user)) -> User:
    """상태를 바꾸는 요청(POST/PATCH/DELETE)에 사용. 세션의 CSRF 토큰과 헤더 값을 비교한다."""
    expected = request.session.get("csrf")
    sent = request.headers.get(CSRF_HEADER)
    if not expected or not sent or not secrets.compare_digest(expected, sent):
        raise ApiError(403, "CSRF_FAILED", "요청을 확인할 수 없습니다. 새로고침 후 다시 시도해 주세요.")
    return user
