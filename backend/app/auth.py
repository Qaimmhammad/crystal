from datetime import UTC, datetime, timedelta
from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .database import get_db_session, settings
from .models import AdminSession, AdminUser
from .schemas import InputModel
from .throttle import throttle

router = APIRouter(prefix="/api/admin", tags=["Admin access"])
DbSession = Annotated[Session, Depends(get_db_session)]
COOKIE_NAME = "crystal_admin_session"
SESSION_DURATION = timedelta(hours=8)
password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash(token_urlsafe())

AdminName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64, pattern=r"^[a-z0-9_.-]+$")
]


class LoginInput(InputModel):
    username: AdminName
    password: str = Field(min_length=1, max_length=256)


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def csrf_token(token: str) -> str:
    return token_digest("csrf:" + token)


def require_admin(
    request: Request,
    db: DbSession,
    csrf_header: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AdminUser:
    token = request.cookies.get(COOKIE_NAME, "")
    if len(token) != 43 or not token.isascii():
        raise HTTPException(401, "Sign in required")

    admin = db.scalar(
        select(AdminUser)
        .join(AdminSession, AdminSession.admin_id == AdminUser.id)
        .where(
            AdminSession.token_hash == token_digest(token),
            AdminSession.expires_at > datetime.now(UTC),
            AdminUser.is_active.is_(True),
        )
    )
    if admin is None:
        raise HTTPException(401, "Sign in required")

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        provided = csrf_header or ""
        if not provided.isascii() or not compare_digest(provided, csrf_token(token)):
            raise HTTPException(403, "Invalid CSRF token")
    return admin


CurrentAdmin = Annotated[AdminUser, Depends(require_admin)]


@router.post("/login")
def login(form: LoginInput, request: Request, response: Response, db: DbSession):
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(403, "Invalid origin")
    throttle.check(request, "login", limit=10)

    admin = db.scalar(select(AdminUser).where(AdminUser.username == form.username))
    valid, new_hash = password_hasher.verify_and_update(
        form.password, admin.password_hash if admin else dummy_hash
    )
    if not valid or admin is None or not admin.is_active:
        raise HTTPException(401, "Invalid username or password")

    now = datetime.now(UTC)
    token = token_urlsafe(32)
    if new_hash is not None:
        admin.password_hash = new_hash

    previous = request.cookies.get(COOKIE_NAME, "")
    db.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    if len(previous) == 43 and previous.isascii():
        db.execute(
            delete(AdminSession).where(AdminSession.token_hash == token_digest(previous))
        )
    db.add(AdminSession(
        token_hash=token_digest(token), admin_id=admin.id, expires_at=now + SESSION_DURATION
    ))
    db.commit()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return {"username": form.username, "csrf_token": csrf_token(token)}


@router.get("/session")
def session_details(request: Request, admin: CurrentAdmin):
    return {"username": admin.username, "csrf_token": csrf_token(request.cookies[COOKIE_NAME])}


@router.post("/logout", status_code=204)
def logout(request: Request, db: DbSession, _admin: CurrentAdmin):
    db.execute(delete(AdminSession).where(
        AdminSession.token_hash == token_digest(request.cookies[COOKIE_NAME])
    ))
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE_NAME, httponly=True, secure=settings.secure_cookies, samesite="lax"
    )
    return response
