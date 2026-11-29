"""Alembic environment (Phase 7 Step 1).

- The database URL comes from the app settings (``DATABASE_URL``),
  never from ``alembic.ini`` — so no credential lives in version
  control. Locally it reads ``backend/.env``; in deployment it reads
  the environment.
- ``target_metadata`` is the SQLAlchemy metadata of all models, so
  ``alembic revision --autogenerate`` can diff the models against the
  database.
"""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

# Importing the models package registers every model with Base.metadata.
import app.db.models  # noqa: F401
from alembic import context
from app.core.config import get_settings
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
# alembic.ini is read with configparser interpolation, so literal %
# characters in the URL (e.g. %3D in ?options=endpoint%3D...) must be
# escaped as %% here; configparser restores them when reading.
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (no DBAPI connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (with a DBAPI connection)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
