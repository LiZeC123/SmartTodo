"""Automatic database migrations with compatibility for pre-Alembic databases.

Databases created by versions before Alembic may be in any of these states:

* neither historical clock SQL script was run;
* only ``20261227_clock_runtime.sql`` was run;
* both clock scripts were run;
* the note-version column was already added while Alembic was not yet used.

The bootstrap handles those states once, then stamps Alembic so all future
schema changes use normal revisions.  A fresh database is created from the
current models and stamped at the current head.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import sqlalchemy as sal
from alembic.config import Config

from alembic import command
from app.models.base import Base

LEGACY_CLOCK_TABLES = {
    "tomato_status",
    "tomato_task_record",
    "rhythm_session",
    "rhythm_phase",
}
CLOCK_TABLES = {"clock_run", "clock_record"}
HISTORICAL_BASELINE = "20261230_00"
CLOCK_RUNTIME_SQL = Path(__file__).resolve().parents[1] / "migrations" / "20261227_clock_runtime.sql"
EXERCISE_CLOCK_SQL = Path(__file__).resolve().parents[1] / "migrations" / "20261229_exercise_clock.sql"


def _alembic_config(connection) -> Config:
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    config.attributes["connection"] = connection
    return config


def _table_names(connection) -> set[str]:
    return set(sal.inspect(connection).get_table_names())


def _note_has_version(connection) -> bool:
    columns = {column["name"] for column in sal.inspect(connection).get_columns("note")}
    return "version" in columns


def _run_historical_sql(engine, path: Path) -> None:
    """Run a guarded historical conversion through its original transaction."""
    sql = path.read_text(encoding="utf-8")
    proxy = engine.raw_connection()
    try:
        raw = proxy.driver_connection
        try:
            raw.executescript(sql)
        except sqlite3.Error as exc:
            raw.rollback()
            if "stop active exercises" in str(exc):
                raise RuntimeError("数据库迁移被阻止：请先结束进行中的运动，再重新启动服务。") from exc
            if "stop active clocks" in str(exc):
                raise RuntimeError("数据库迁移被阻止：请先结束旧版番茄钟和节律时钟，再重新启动服务。") from exc
            raise
        proxy.commit()
    finally:
        proxy.close()


def _is_current_clock_schema(connection) -> bool:
    columns = {column["name"] for column in sal.inspect(connection).get_columns("clock_run")}
    return "exercise_record_id" in columns


def _convert_legacy_clock_schema(engine, tables: set[str]) -> None:
    has_legacy = bool(tables & LEGACY_CLOCK_TABLES)
    has_current = bool(tables & CLOCK_TABLES)

    if has_legacy and has_current:
        raise RuntimeError("数据库同时存在新旧时钟表，无法判断迁移状态，已拒绝启动。")
    if has_legacy:
        missing = LEGACY_CLOCK_TABLES - tables
        if missing:
            raise RuntimeError("旧时钟表不完整，无法自动迁移：缺少 " + ", ".join(sorted(missing)))
        _run_historical_sql(engine, CLOCK_RUNTIME_SQL)
        # The historical script predates exercise_record.  Create tables that
        # only exist in the current models so the next conversion can inspect
        # exercise_record.  create_all never alters already existing tables.
        Base.metadata.create_all(engine)
        with engine.connect() as connection:
            tables = _table_names(connection)

    has_current = bool(tables & CLOCK_TABLES)
    if has_current:
        if CLOCK_TABLES - tables:
            raise RuntimeError("时钟数据表不完整，无法判断迁移状态，已拒绝启动。")
        with engine.connect() as connection:
            if _is_current_clock_schema(connection):
                return
        # The first historical script has run, but the exercise-clock one has
        # not.  Ensure its referenced table exists before rebuilding clock_run.
        Base.metadata.create_all(engine)
        _run_historical_sql(engine, EXERCISE_CLOCK_SQL)
        return

    # A very old database without any clock tables has no clock history to
    # preserve.  Creating the current tables is safe; note.version is handled
    # separately below through Alembic.
    Base.metadata.create_all(engine)


def upgrade_database(engine) -> None:
    """Bring a database to Alembic head, migrating historical layouts first."""
    with engine.connect() as connection:
        tables = _table_names(connection)
        has_alembic_version = "alembic_version" in tables
    if has_alembic_version:
        with engine.begin() as connection:
            command.upgrade(_alembic_config(connection), "head")
        return

    user_tables = tables - {"sqlite_sequence"}
    if not user_tables:
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            command.stamp(_alembic_config(connection), "head")
        return

    _convert_legacy_clock_schema(engine, tables)

    with engine.connect() as connection:
        current_tables = _table_names(connection)
        if "note" not in current_tables:
            raise RuntimeError("现有数据库缺少 note 表，无法自动迁移便签版本。")
        has_note_version = _note_has_version(connection)

    if has_note_version:
        with engine.begin() as connection:
            command.stamp(_alembic_config(connection), "head")
        return

    with engine.begin() as connection:
        config = _alembic_config(connection)
        command.stamp(config, HISTORICAL_BASELINE)
    with engine.begin() as connection:
        command.upgrade(_alembic_config(connection), "head")
