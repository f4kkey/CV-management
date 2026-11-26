from io import BytesIO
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
from thesis_backend.models import DispositionReason
from thesis_backend.services import extraction, object_storage


class StoredResponse(BytesIO):
    def release_conn(self):
        pass


@pytest.fixture
def app_client(monkeypatch):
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
        yield client, files, data_dir
    main.app.dependency_overrides.clear()
    engine.dispose()
    shutil.rmtree(data_dir, ignore_errors=True)
