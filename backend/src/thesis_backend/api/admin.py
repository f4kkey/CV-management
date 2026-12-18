from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from thesis_backend.api.auth import UserRead, UserRole, require_administrator
from thesis_backend.database.session import get_db
from thesis_backend.models import AuthSession, Job, User
from thesis_backend.models.auth import JobHiringManager
from thesis_backend.services import auth

router = APIRouter(prefix="/admin", tags=["administration"], dependencies=[Depends(require_administrator)])


class ManagedUser(UserRead):
    active: bool


class NewUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    password: SecretStr = Field(min_length=15, max_length=256)
    role: UserRole


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
    active: bool


class HiringManagerAssignments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_ids: list[str]


@router.get("/users", response_model=list[ManagedUser])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.username)).all()


@router.post("/users", response_model=ManagedUser, status_code=201)
def create_user(payload: NewUser, db: Session = Depends(get_db)):
    password = payload.password.get_secret_value()
    try:
        username = auth.validate_credentials(payload.username, password)
        username.encode("ascii")
        password.encode("utf-8")
    except UnicodeError as error:
        raise HTTPException(422, "Enter a valid username and password.") from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if not auth.login_slots.acquire(blocking=False):
        raise HTTPException(429, "Password processing is busy. Try again shortly.")
    try:
        password_hash = auth.hash_password(password)
    finally:
        auth.login_slots.release()
    user = User(username=username, password_hash=password_hash, role=payload.role, active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "That username is already in use.") from error
    return user


@router.put("/users/{user_id}", response_model=ManagedUser)
def update_user(
    user_id: str, payload: UserUpdate, db: Session = Depends(get_db),
    actor: User = Depends(require_administrator),
):
    administrators = db.scalars(select(User).where(
        User.role == "administrator", User.active.is_(True),
    ).order_by(User.id).with_for_update().execution_options(populate_existing=True)).all()
    if all(user.id != actor.id for user in administrators):
        raise HTTPException(403, "Administrator access required.")
    user = db.scalar(select(User).where(
        User.id == user_id,
    ).with_for_update().execution_options(populate_existing=True))
    if user is None:
        raise HTTPException(404, "Account not found.")
    if (user.role, user.active) == (payload.role, payload.active):
        return user
    if user.role == "administrator" and user.active and (
        not payload.active or payload.role != "administrator"
    ) and len(administrators) == 1:
        raise HTTPException(409, "Keep at least one active administrator.")

    user.role, user.active = payload.role, payload.active
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    if not user.active or user.role != "hiring_manager":
        db.execute(delete(JobHiringManager).where(JobHiringManager.user_id == user.id))
    db.commit()
    return user


@router.get("/jobs/{job_id}/hiring-managers", response_model=HiringManagerAssignments)
def list_hiring_managers(job_id: str, db: Session = Depends(get_db)):
    if db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found.")
    return HiringManagerAssignments(user_ids=list(db.scalars(
        select(JobHiringManager.user_id).where(JobHiringManager.job_id == job_id)
        .order_by(JobHiringManager.user_id),
    )))


@router.put("/jobs/{job_id}/hiring-managers", response_model=HiringManagerAssignments)
def set_hiring_managers(
    job_id: str, payload: HiringManagerAssignments, db: Session = Depends(get_db),
):
    user_ids = sorted(set(payload.user_ids))
    if len(user_ids) != len(payload.user_ids):
        raise HTTPException(422, "Select each hiring manager once.")
    eligible = db.scalars(select(User.id).where(
        User.id.in_(user_ids), User.role == "hiring_manager", User.active.is_(True),
    ).order_by(User.id).with_for_update()).all()
    if eligible != user_ids:
        raise HTTPException(422, "Only active hiring managers can be assigned.")
    if db.scalar(select(Job.id).where(Job.id == job_id).with_for_update()) is None:
        raise HTTPException(404, "Job not found.")
    db.execute(delete(JobHiringManager).where(JobHiringManager.job_id == job_id))
    db.add_all([JobHiringManager(job_id=job_id, user_id=user_id) for user_id in user_ids])
    db.commit()
    return HiringManagerAssignments(user_ids=user_ids)
