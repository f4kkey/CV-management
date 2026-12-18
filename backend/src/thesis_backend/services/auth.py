"""Password verification and database-backed sessions."""
import hashlib
import re
import secrets
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore, Lock
from time import monotonic

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from thesis_backend.models import AuthSession, User


SESSION_COOKIE = "cv_session"
SESSION_LIFETIME = timedelta(hours=8)
ACCOUNT_WINDOW = timedelta(minutes=15)
MAX_ACCOUNT_FAILURES = 5
USERNAME = re.compile(r"[a-z0-9][a-z0-9._@+\-]{2,63}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
SCRYPT_VERSION = "scrypt-65536-8-2"
DUMMY_HASH = f"{SCRYPT_VERSION}$" + "00" * 16 + "$" + "00" * 32

# ponytail: this cap controls scrypt memory per API process; share it before scaling replicas.
login_slots = BoundedSemaphore(2)
_quota_lock = Lock()
_login_attempts: deque[float] = deque()


class LoginBusyError(RuntimeError):
    pass


def normalize_username(value: str) -> str:
    return value.strip().casefold()


def validate_credentials(username: str, password: str) -> str:
    normalized = normalize_username(username)
    if not USERNAME.fullmatch(normalized):
        raise ValueError("Use a username of 3–64 letters, numbers or . _ @ + -.")
    if not 15 <= len(password) <= 256:
        raise ValueError("Use a password between 15 and 256 characters.")
    return normalized


def _password_key(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=2**16, r=8, p=2,
        dklen=32, maxmem=80 * 1024 * 1024,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{SCRYPT_VERSION}${salt.hex()}${_password_key(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        version, salt_hex, digest_hex = stored.split("$")
        salt, digest = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
        if version != SCRYPT_VERSION or len(salt) != 16 or len(digest) != 32:
            return False
        return secrets.compare_digest(_password_key(password, salt), digest)
    except (ValueError, UnicodeError):
        return False


def _allow_login() -> None:
    now = monotonic()
    with _quota_lock:
        while _login_attempts and _login_attempts[0] <= now - 60:
            _login_attempts.popleft()
        if len(_login_attempts) >= 60:
            raise LoginBusyError
        _login_attempts.append(now)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def create_session(db: Session, user: User, *, now: datetime) -> tuple[str, AuthSession]:
    token = secrets.token_urlsafe(32)
    session = AuthSession(
        token_hash=token_hash(token),
        user=user,
        csrf_token=secrets.token_urlsafe(32),
        expires_at=now + SESSION_LIFETIME,
    )
    db.add(session)
    return token, session


def find_session(db: Session, token: str | None) -> AuthSession | None:
    if not token or not TOKEN.fullmatch(token):
        return None
    return db.scalar(
        select(AuthSession).join(AuthSession.user).where(
            AuthSession.token_hash == token_hash(token),
            AuthSession.expires_at > datetime.now(timezone.utc),
            User.active.is_(True),
        )
    )


def authenticate(
    db: Session, username: str, password: str, previous_token: str | None,
) -> tuple[str, AuthSession] | None:
    _allow_login()
    if not login_slots.acquire(blocking=False):
        raise LoginBusyError
    try:
        user = db.scalar(select(User).where(
            User.username == normalize_username(username)
        ).with_for_update())
        now = datetime.now(timezone.utc)
        recent = bool(
            user and user.last_failure_at
            and user.last_failure_at.replace(tzinfo=timezone.utc) > now - ACCOUNT_WINDOW
        )
        locked = bool(user and recent and user.failed_logins >= MAX_ACCOUNT_FAILURES)
        eligible = bool(user and user.active and not locked)
        valid_password = verify_password(password, user.password_hash if eligible else DUMMY_HASH)
        if not eligible:
            return None
        if not valid_password:
            user.failed_logins = (user.failed_logins if recent else 0) + 1
            user.last_failure_at = now
            db.commit()
            return None

        user.failed_logins = 0
        user.last_failure_at = None
        db.execute(delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.expires_at <= now,
        ))
        if previous_token and TOKEN.fullmatch(previous_token):
            db.execute(delete(AuthSession).where(
                AuthSession.token_hash == token_hash(previous_token),
            ))
        token, session = create_session(db, user, now=now)
        db.commit()
        return token, session
    finally:
        login_slots.release()
