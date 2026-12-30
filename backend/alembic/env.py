from __future__ import annotations

from sqlalchemy import engine_from_config, pool

import app.models.assistant  # noqa: F401
import app.models.clock  # noqa: F401
import app.models.event  # noqa: F401
import app.models.exercise  # noqa: F401
import app.models.item  # noqa: F401
import app.models.memory  # noqa: F401
import app.models.note  # noqa: F401
import app.models.phone_dock  # noqa: F401
import app.models.role  # noqa: F401
import app.models.setting  # noqa: F401
import app.models.weight  # noqa: F401
from alembic import context
from app.models.base import Base
from app.runtime import DB_URL

config = context.config
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_with_connection(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # The application passes its already configured engine to the migration
    # runner.  The fallback keeps ``alembic upgrade head`` usable from the CLI.
    connection = config.attributes.get("connection")
    if connection is not None:
        run_migrations_with_connection(connection)
        return

    config.set_main_option("sqlalchemy.url", DB_URL.replace("%", "%%"))
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        run_migrations_with_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
