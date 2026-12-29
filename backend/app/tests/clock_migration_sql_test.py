import sqlite3
from pathlib import Path

import pytest
import sqlalchemy as sal
from sqlalchemy import create_engine
from sqlalchemy.orm import scoped_session, sessionmaker

from app.models.base import Base
from app.schema import ensure_clock_schema_ready
from app.services.clock_service import ClockService

MIGRATION_SQL = (
    Path(__file__).resolve().parents[2] / "migrations" / "20261227_clock_runtime.sql"
).read_text(encoding="utf-8")
EXERCISE_MIGRATION_SQL = (
    Path(__file__).resolve().parents[2] / "migrations" / "20261229_exercise_clock.sql"
).read_text(encoding="utf-8")


def make_legacy_database(path: str, active: bool = False) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE rhythm_session (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner VARCHAR(15) NOT NULL,
            title TEXT NOT NULL,
            activity_seconds INTEGER NOT NULL,
            rest_seconds INTEGER NOT NULL,
            planned_rounds INTEGER NOT NULL,
            started_at DATETIME NOT NULL,
            planned_ends_at DATETIME NOT NULL,
            ended_at DATETIME,
            end_reason VARCHAR(16)
        );
        CREATE TABLE rhythm_phase (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            sequence INTEGER NOT NULL,
            round_number INTEGER NOT NULL,
            phase_type VARCHAR(16) NOT NULL,
            planned_seconds INTEGER NOT NULL,
            started_at DATETIME NOT NULL,
            ended_at DATETIME,
            end_reason VARCHAR(16)
        );
        CREATE TABLE tomato_task_record (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time DATETIME NOT NULL,
            finish_time DATETIME NOT NULL,
            owner VARCHAR(15) NOT NULL,
            name TEXT NOT NULL
        );
        CREATE TABLE tomato_status (
            item_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            start_time DATETIME NOT NULL,
            owner VARCHAR(15) NOT NULL UNIQUE
        );
        """
    )
    if active:
        connection.execute(
            "INSERT INTO tomato_status VALUES (1, '进行中', '2026-01-02 09:00:00', 'user')"
        )
    else:
        connection.execute(
            "INSERT INTO rhythm_session VALUES "
            "(1, 'user', '看视频', 2700, 600, 2, '2026-01-02 09:00:00', "
            "'2026-01-02 10:50:00', '2026-01-02 10:00:00', 'stopped')"
        )
        connection.execute(
            "INSERT INTO rhythm_phase VALUES "
            "(1, 1, 1, 1, 'activity', 2700, '2026-01-02 09:00:00', "
            "'2026-01-02 09:45:00', 'completed')"
        )
        connection.execute(
            "INSERT INTO rhythm_phase VALUES "
            "(2, 1, 2, 1, 'rest', 600, '2026-01-02 09:45:00', "
            "'2026-01-02 10:00:00', 'stopped')"
        )
        # Includes a zero-duration legacy record and two exact duplicates.
        connection.executemany(
            "INSERT INTO tomato_task_record (start_time, finish_time, owner, name) VALUES (?, ?, ?, ?)",
            [
                ("2026-03-01 09:00:00.000000", "2026-03-01 09:25:00.000000", "user", "旧番茄"),
                ("2022-04-28 19:53:55.000000", "2022-04-28 19:53:55.000000", "user", "每日规划"),
                ("2026-03-02 10:00:00.000000", "2026-03-02 10:25:00.000000", "user", "重复"),
                ("2026-03-02 10:00:00.000000", "2026-03-02 10:25:00.000000", "user", "重复"),
            ],
        )
    connection.commit()
    connection.close()


def test_sql_imports_all_history_and_removes_legacy_tables(tmp_path):
    path = str(tmp_path / "legacy.db")
    make_legacy_database(path)
    engine = create_engine(f"sqlite:///{path}", future=True)
    with pytest.raises(RuntimeError, match="旧时钟数据表"):
        ensure_clock_schema_ready(engine)

    connection = sqlite3.connect(path)
    connection.executescript(MIGRATION_SQL)
    connection.close()

    # Later tables (notably exercise_record) are normally created by
    # create_all; create them before applying the exercise-clock migration.
    Base.metadata.create_all(engine)
    with pytest.raises(RuntimeError, match="旧版时钟表结构"):
        ensure_clock_schema_ready(engine)
    connection = sqlite3.connect(path)
    connection.executescript(EXERCISE_MIGRATION_SQL)
    connection.close()

    ensure_clock_schema_ready(engine)
    Base.metadata.create_all(engine)
    with engine.connect() as connection:
        tables = set(sal.inspect(connection).get_table_names())
        assert {"clock_run", "clock_record"} <= tables
        assert not {
            "tomato_task_record",
            "tomato_status",
            "rhythm_session",
            "rhythm_phase",
        } & tables
        assert connection.scalar(sal.text("SELECT COUNT(*) FROM clock_run")) == 1
        assert connection.scalar(sal.text("SELECT COUNT(*) FROM clock_record")) == 6
        tomato_records = connection.execute(
            sal.text(
                "SELECT legacy_tomato_record_id, scheduled_start_ms, ended_at_ms "
                "FROM clock_record WHERE legacy_tomato_record_id IS NOT NULL ORDER BY 1"
            )
        ).all()
        assert [row[0] for row in tomato_records] == [1, 2, 3, 4]
        assert tomato_records[1][1] == tomato_records[1][2]
        assert [row[1:3] for row in tomato_records[2:]] == [tomato_records[2][1:3]] * 2

    session = scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))
    history = ClockService(session).get_history("user")
    assert len(history) == 1
    assert history[0]["endReason"] == "stopped"
    session.remove()
    engine.dispose()


def test_sql_refuses_to_run_with_an_active_legacy_clock(tmp_path):
    path = str(tmp_path / "active.db")
    make_legacy_database(path, active=True)
    connection = sqlite3.connect(path)
    with pytest.raises(sqlite3.IntegrityError, match="stop active clocks"):
        connection.executescript(MIGRATION_SQL)
    connection.rollback()
    tables = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    assert "clock_run" not in tables and "clock_record" not in tables
    assert "tomato_task_record" in tables
    connection.close()


def test_exercise_clock_migration_refuses_active_exercise(tmp_path):
    path = str(tmp_path / "active-exercise.db")
    make_legacy_database(path)
    engine = create_engine(f"sqlite:///{path}", future=True)
    connection = sqlite3.connect(path)
    connection.executescript(MIGRATION_SQL)
    connection.close()
    Base.metadata.create_all(engine)
    connection = sqlite3.connect(path)
    connection.execute(
        "INSERT INTO exercise_record "
        "(owner, activity, start_time, end_time, duration_seconds, note, status) "
        "VALUES ('user', '跑步', '2026-12-29 08:00:00', NULL, NULL, '', 'active')"
    )
    connection.commit()
    with pytest.raises(sqlite3.IntegrityError, match="stop active exercises"):
        connection.executescript(EXERCISE_MIGRATION_SQL)
    connection.rollback()
    columns = {row[1] for row in connection.execute("PRAGMA table_info(clock_run)")}
    assert "exercise_record_id" not in columns
    connection.close()
