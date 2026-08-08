"""
Bootstraps the database schema.

Usage: python -m scripts.init_db

Known limitation: this uses metadata.create_all() rather than Alembic
migrations. Fine for local dev / MVP use; a real production deployment
should introduce Alembic before the schema needs to evolve safely.
"""
from src import models  # noqa: F401  (ensures models are registered on Base.metadata)
from src.database import Base, engine


def main() -> None:
    Base.metadata.create_all(bind=engine)
    print("Database schema created.")


if __name__ == "__main__":
    main()
