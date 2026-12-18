"""Default accounts for the local development stack."""

import os

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from thesis_backend.database.session import SessionLocal
from thesis_backend.models import User
from thesis_backend.services.auth import hash_password


# username, initial password, role
DEFAULT_ACCOUNTS = [
    ("admin", "Local-CV-Admin-2026!", "administrator"),
    ("recruiter", "Local-CV-Recruiter-2026!", "recruiter"),
    ("hiring_manager", "Local-CV-Manager-2026!", "hiring_manager"),
]


def create_default_accounts() -> None:
    if os.environ.get("BOOTSTRAP_LOCAL_ACCOUNTS") != "true":
        return

    with SessionLocal() as db:
        for username, password, role in DEFAULT_ACCOUNTS:
            existing = select(User.id).where(User.username == username)
            if db.scalar(existing) is not None:
                continue
            db.add(User(username=username, password_hash=hash_password(password), role=role, active=True))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                if db.scalar(existing) is None:
                    raise
