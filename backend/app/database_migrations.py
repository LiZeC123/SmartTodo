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
NOTE_VERSION_REVISION = "20261230_01"
PHONE_DOCK_TABLES = {
    "phone_dock_credential",
    "phone_dock_upload",
    "phone_dock_track",
    "phone_dock_track_raw_point",
    "phone_dock_track_computed_point",
    "phone_dock_track_event",
}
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


def _exercise_has_workload(connection) -> bool:
    columns = {column["name"] for column in sal.inspect(connection).get_columns("exercise_record")}
    return "workload" in columns


def _ensure_historical_exercise_table(engine) -> None:
    """Create the pre-integration exercise table when an old test DB lacks it.

    The historical clock SQL only requires exercise_record to exist for its
    foreign key/active-exercise guard.  Do not use the current ORM metadata
    here: ``create_all`` would add later columns and new tables before Alembic
    has recorded their revisions.
    """
    ddl = """
    CREATE TABLE IF NOT EXISTS exercise_record (
        id INTEGER NOT NULL,
        owner VARCHAR(15) NOT NULL,
        activity TEXT NOT NULL,
        start_time DATETIME NOT NULL,
        end_time DATETIME,
        duration_seconds INTEGER,
        note TEXT NOT NULL,
        status VARCHAR(16) NOT NULL,
        PRIMARY KEY (id)
    )
    """
    with engine.begin() as connection:
        connection.exec_driver_sql(ddl)
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_exercise_record_active_owner "
            "ON exercise_record (owner) WHERE status = 'active'"
        )
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS idx_exercise_record_owner_start ON exercise_record (owner, start_time)"
        )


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
        # The historical script predates exercise_record in some test/legacy
        # databases.  Create only that historical table, never the current ORM
        # schema ahead of Alembic.
        _ensure_historical_exercise_table(engine)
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
        _ensure_historical_exercise_table(engine)
        _run_historical_sql(engine, EXERCISE_CLOCK_SQL)
        return

    raise RuntimeError("数据库缺少全部新旧时钟表，无法判断迁移状态，已拒绝启动。")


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

    if not (tables & LEGACY_CLOCK_TABLES) and not (tables & CLOCK_TABLES):
        # A very old pre-clock database has no clock history to convert.  It
        # still needs the current tables plus the note version column that
        # create_all cannot add to an existing table.
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            if "note" in _table_names(connection) and not _note_has_version(connection):
                connection.exec_driver_sql("ALTER TABLE note ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
        with engine.begin() as connection:
            command.stamp(_alembic_config(connection), "head")
        return

    _convert_legacy_clock_schema(engine, tables)

    with engine.connect() as connection:
        current_tables = _table_names(connection)
        if "note" not in current_tables:
            raise RuntimeError("现有数据库缺少 note 表，无法自动迁移便签版本。")
        has_note_version = _note_has_version(connection)
        has_workload = _exercise_has_workload(connection)
        has_phone_dock = PHONE_DOCK_TABLES <= current_tables
        has_partial_phone_dock = bool(PHONE_DOCK_TABLES & current_tables) and not has_phone_dock

    if has_note_version and has_workload and has_phone_dock and not has_partial_phone_dock:
        with engine.begin() as connection:
            command.stamp(_alembic_config(connection), "head")
        return

    if has_note_version and not has_workload and not has_phone_dock:
        target_revision = NOTE_VERSION_REVISION
    elif not has_note_version and not has_workload and not has_phone_dock:
        target_revision = HISTORICAL_BASELINE
    elif has_note_version and not has_workload and has_phone_dock:
        raise RuntimeError("数据库包含部分新版本的 PhoneDock 表，已拒绝猜测迁移状态。")
    else:
        raise RuntimeError("数据库结构介于版本之间，无法判断迁移状态，已拒绝启动。")

    with engine.begin() as connection:
        command.stamp(_alembic_config(connection), target_revision)
    with engine.begin() as connection:
        command.upgrade(_alembic_config(connection), "head")
