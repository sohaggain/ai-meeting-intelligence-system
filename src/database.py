"""
SQLAlchemy engine/session setup.

Note on migrations: this MVP uses `Base.metadata.create_all()` for schema
bootstrap (see scripts/init_db.py) rather than a full Alembic migration
history. That is a known limitation — see docs/limitations in README —
and Alembic is recommended before any real production deployment where
schema changes need to be tracked and reversible.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from src.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
