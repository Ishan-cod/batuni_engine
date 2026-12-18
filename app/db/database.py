"""SQLAlchemy engine and session configuration for Neon PostgreSQL."""

import os
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _normalize_database_url(url: str) -> str:
    """Use psycopg 3 explicitly with SQLAlchemy."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql+psycopg://"):
        return url
    raise ValueError(
        "DATABASE_URL must use postgres://, postgresql://, or "
        "postgresql+psycopg://"
    )


_raw_database_url = os.getenv("DATABASE_URL")
if not _raw_database_url:
    raise RuntimeError(
        f"DATABASE_URL was not found. Add it to {PROJECT_ROOT / '.env'} "
        "or provide it as an environment variable."
    )

DATABASE_URL = _normalize_database_url(_raw_database_url)

engine: Engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300,
    pool_size=3,
    max_overflow=2,
    connect_args={"connect_timeout": 10},
)

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields and closes a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> dict[str, str]:
    """Verify connectivity and return basic PostgreSQL connection details."""
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT current_database() AS database, "
                "current_user AS user, current_schema() AS schema"
            )
        ).mappings().one()
        return {
            "database": str(row["database"]),
            "user": str(row["user"]),
            "schema": str(row["schema"]),
        }
