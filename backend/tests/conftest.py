from io import BytesIO
from datetime import datetime, timezone
from pathlib import Path
import shutil
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from thesis_backend import main
from thesis_backend.config import settings
from thesis_backend.database.session import Base, get_db
from thesis_backend.models import DispositionReason, User
from thesis_backend.services import auth, extraction, object_storage

TEST_USERNAME = "test.admin"
TEST_PASSWORD = "Synthetic fixture password!"
TEST_ORIGIN = "http://testserver"


@pytest.fixture(scope="session")
def test_password_hash():
    return auth.hash_password(TEST_PASSWORD)


class StoredResponse(BytesIO):
    def release_conn(self):
        pass


@pytest.fixture
def app_client(monkeypatch, request, test_password_hash):
    data_dir = Path(__file__).parent / ".tmp" / uuid4().hex
    data_dir.mkdir(parents=True)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)
    with session() as db:
        user = User(username=TEST_USERNAME, password_hash=test_password_hash)
        db.add(user)
        token, browser_session = auth.create_session(db, user, now=datetime.now(timezone.utc))
        for ident, name, outcome in (
            ("rej-qualifications", "Required qualifications not met", "rejected"),
            ("withdrew-personal", "Candidate withdrew", "withdrawn"),
        ):
            db.add(
                DispositionReason(
                    id=ident,
                    name=name,
                    normalized_name=name.casefold(),
                    outcome=outcome,
                    active=True,
                )
            )
        db.commit()
    files = {}

    monkeypatch.setattr(settings, "data_dir", data_dir)
    monkeypatch.setattr(settings, "auth_allowed_origins", (TEST_ORIGIN,))
    monkeypatch.setattr(auth, "_login_attempts", auth.deque())
    monkeypatch.setattr(extraction, "SessionLocal", session)
    monkeypatch.setattr(extraction.executor, "submit", lambda *args: None)
    monkeypatch.setattr(main, "initialize_bucket", lambda: None)
    monkeypatch.setattr(main, "shutdown", lambda: None)
    monkeypatch.setattr(
        object_storage,
        "upload_file",
        lambda source, object_key, content_type: files.__setitem__(
            object_key, source.read_bytes()
        ),
    )
    monkeypatch.setattr(
        object_storage,
        "get_file",
        lambda key: StoredResponse(files[key]),
    )
    monkeypatch.setattr(object_storage, "file_exists", lambda key: key in files)
    monkeypatch.setattr(
        object_storage,
        "remove_file",
        lambda key: files.pop(key, None),
    )

    def database_override():
        with session() as db:
            yield db

    main.app.dependency_overrides[get_db] = database_override
    with TestClient(main.app) as client:
        if getattr(request, "param", True):
            client.cookies.set(auth.SESSION_COOKIE, token, path="/api")
            client.headers.update({"Origin": TEST_ORIGIN, "X-CSRF-Token": browser_session.csrf_token})
        yield client, files, data_dir
    main.app.dependency_overrides.clear()
    engine.dispose()
    shutil.rmtree(data_dir, ignore_errors=True)
