from secrets import compare_digest
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete
from sqlalchemy.orm import Session

from thesis_backend.config import settings
from thesis_backend.database.session import get_db
from thesis_backend.models import AuthSession, User
from thesis_backend.services import auth

router = APIRouter(prefix="/auth", tags=["authentication"])
NON_MUTATING_METHODS = {"GET", "HEAD", "OPTIONS"}
UserRole = Literal["administrator", "recruiter", "hiring_manager"]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    role: UserRole


class SessionRead(BaseModel):
    user: UserRead
    csrf_token: str


def require_origin(request: Request) -> str:
    origin = request.headers.get("origin", "")
    host = request.headers.get("host", "").casefold()
    if origin not in settings.auth_allowed_origins or urlsplit(origin).netloc.casefold() != host:
        raise HTTPException(403, "This request must come from the application origin.")
    return origin


def require_session(request: Request, db: Session = Depends(get_db)) -> AuthSession:
    session = auth.find_session(db, request.cookies.get(auth.SESSION_COOKIE))
    if session is None:
        raise HTTPException(401, "Sign in to continue.")
    if request.method not in NON_MUTATING_METHODS:
        require_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not auth.TOKEN.fullmatch(supplied) or not compare_digest(supplied, session.csrf_token):
            raise HTTPException(403, "The security token is missing or no longer valid.")
    return session


def require_administrator(session: AuthSession = Depends(require_session)) -> User:
    if session.user.role != "administrator":
        raise HTTPException(403, "Administrator access required.")
    return session.user


def require_recruitment_staff(
    session: AuthSession = Depends(require_session), db: Session = Depends(get_db),
) -> User:
    if session.user.role not in {"administrator", "recruiter"}:
        raise HTTPException(403, "Recruitment staff access required.")
    db.info["actor_id"] = session.user.id
    return session.user


def require_hiring_manager(session: AuthSession = Depends(require_session)) -> User:
    if session.user.role != "hiring_manager":
        raise HTTPException(403, "Hiring manager access required.")
    return session.user


@router.post("/login", response_model=SessionRead)
def login(
    payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db),
) -> SessionRead:
    origin = require_origin(request)
    try:
        result = auth.authenticate(
            db, payload.username, payload.password.get_secret_value(),
            request.cookies.get(auth.SESSION_COOKIE),
        )
    except auth.LoginBusyError as error:
        raise HTTPException(429, "Too many sign-in attempts. Try again shortly.", headers={
            "Retry-After": "60",
        }) from error
    if result is None:
        raise HTTPException(401, "The username or password is incorrect or unavailable.")
    token, session = result
    response.set_cookie(
        auth.SESSION_COOKIE, token, max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        path="/api", httponly=True, secure=urlsplit(origin).scheme == "https", samesite="strict",
    )
    return SessionRead(user=UserRead.model_validate(session.user), csrf_token=session.csrf_token)


@router.get("/me", response_model=SessionRead)
def current_session(session: AuthSession = Depends(require_session)) -> SessionRead:
    return SessionRead(user=UserRead.model_validate(session.user), csrf_token=session.csrf_token)


@router.post("/logout", status_code=204)
def logout(
    request: Request, session: AuthSession = Depends(require_session),
    db: Session = Depends(get_db),
) -> Response:
    db.execute(delete(AuthSession).where(AuthSession.token_hash == session.token_hash))
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        auth.SESSION_COOKIE, path="/api", httponly=True, samesite="strict",
        secure=urlsplit(request.headers["origin"]).scheme == "https",
    )
    return response
