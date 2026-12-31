"""Shared pytest fixtures supporting both SQLite and PostgreSQL."""

from __future__ import annotations

import os
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
for path_entry in (str(REPO_ROOT), str(BACKEND_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from app.core.database import Base, build_engine, get_db  # noqa: E402
from app.main import app  # noqa: E402


def _make_alembic_config(database_url: str) -> Config:
    cfg = Config(str(REPO_ROOT / "database" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "database" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


@pytest.fixture(scope="session")
def test_database_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Use TEST_DATABASE_URL (PostgreSQL) if provided, otherwise a temp SQLite file."""
    env_url = os.getenv("TEST_DATABASE_URL")
    if env_url:
        return env_url
    db_file = tmp_path_factory.mktemp("db") / "agrishield_test.sqlite3"
    return f"sqlite:///{db_file.as_posix()}"


@pytest.fixture(scope="session")
def test_engine(test_database_url: str):
    """Run Alembic migrations once per test session against the target DB."""
    if test_database_url.startswith("postgresql"):
        # Ensure clean starting schema for reproducible migration test runs.
        temp_engine = create_engine(test_database_url, pool_pre_ping=True)
        with temp_engine.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        temp_engine.dispose()

    cfg = _make_alembic_config(test_database_url)
    command.upgrade(cfg, "head")

    engine = build_engine(test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    """Yield an isolated database session and clean tables after each test."""
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
        future=True,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        with test_engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(table.delete())


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test DB session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
