import os
from pathlib import Path
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url
import app.db.models
from app.db.base import Base


from app.db.base import Base
# --------------------------------------
# CONFIGURATION
# --------------------------------------

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

raw_url = (
    os.getenv("DATABASE_URL_DIRECT")
    or os.getenv("DATABASE_URL")
)

if not raw_url:
    raise RuntimeError("Database URL is missing")

database_url = make_url(raw_url)

if database_url.drivername in {"postgresql", "postgres"}:
    database_url = database_url.set(
        drivername="postgresql+psycopg"
    )

target_metadata = Base.metadata


# --------------------------------------
# OFFLINE MIGRATIONS
# --------------------------------------

def run_migrations_offline():

    context.configure(
        url=database_url.render_as_string(hide_password=False),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# --------------------------------------
# ONLINE MIGRATIONS
# --------------------------------------

def run_migrations_online():

    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": 10},
    )

    try:
        with connectable.connect() as connection:

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()