"""Shared pytest fixtures. Uses in-memory SQLite so tests run with zero external deps."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-real")
os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database import Base


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session, monkeypatch):
    """
    Background tasks (used for async meeting processing) create their own DB
    session via src.database.SessionLocal rather than the request-scoped
    dependency. To keep tests hermetic and avoid a second, empty in-memory
    SQLite database, we point SessionLocal at the same engine/session used
    by db_session for the duration of the test.
    """
    from fastapi.testclient import TestClient

    from src.database import get_db
    from src.main import app

    def _override_get_db():
        yield db_session

    # Route background-task DB sessions to the same test session/engine.
    monkeypatch.setattr("src.database.SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)  # background tasks call close(); keep session alive

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
