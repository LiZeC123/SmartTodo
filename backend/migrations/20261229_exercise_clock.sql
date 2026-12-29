-- SmartTodo: add the exercise kind to the account-level active clock
--
-- Run this file ONCE while the service is stopped:
--   sqlite3 -bail data/data.db < backend/migrations/20261229_exercise_clock.sql
--
-- Requirements:
--   * the database file has been backed up;
--   * no exercise is currently active (ended exercises are untouched);
--   * the database is already on the 2026-12-27 clock schema and has not
--     been migrated by this script yet.
--
-- Active tomato/rhythm clocks may stay active: their rows are copied as-is.
-- The script only rebuilds clock_run to widen the kind constraint, add the
-- exercise_record_id link and allow the zero sentinel durations used by a
-- count-up exercise clock.  clock_record rows are not modified.

PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;

CREATE TEMP TABLE _clock_exercise_migration_guard (
    allowed INTEGER NOT NULL,
    CONSTRAINT "migration blocked: stop active exercises and use the unmigrated schema" CHECK (allowed = 1)
);
INSERT INTO _clock_exercise_migration_guard (allowed)
SELECT CASE
    WHEN (SELECT COUNT(*) FROM exercise_record WHERE status = 'active') = 0
     AND NOT EXISTS (
         SELECT 1 FROM pragma_table_info('clock_run') WHERE name = 'exercise_record_id'
     )
    THEN 1 ELSE 0
END;
DROP TABLE _clock_exercise_migration_guard;

CREATE TABLE clock_run_new (
    id INTEGER NOT NULL,
    owner VARCHAR(15) NOT NULL,
    kind VARCHAR(16) NOT NULL,
    item_id INTEGER,
    exercise_record_id INTEGER,
    title TEXT NOT NULL,
    focus_seconds INTEGER NOT NULL,
    rest_seconds INTEGER NOT NULL,
    planned_rounds INTEGER NOT NULL,
    started_at_ms BIGINT NOT NULL,
    ended_at_ms BIGINT,
    end_reason VARCHAR(16),
    revision INTEGER NOT NULL,
    created_at_ms BIGINT NOT NULL,
    updated_at_ms BIGINT NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_clock_run_kind CHECK (kind IN ('tomato', 'rhythm', 'exercise')),
    CONSTRAINT ck_clock_run_durations CHECK (
        (kind = 'exercise' AND focus_seconds = 0 AND rest_seconds = 0)
        OR (kind IN ('tomato', 'rhythm') AND focus_seconds > 0 AND rest_seconds > 0)
    ),
    CONSTRAINT ck_clock_run_rounds CHECK (
        (kind = 'exercise' AND planned_rounds = 1)
        OR (kind IN ('tomato', 'rhythm') AND planned_rounds > 0)
    ),
    CONSTRAINT ck_clock_run_end_state CHECK (
        (ended_at_ms IS NULL AND end_reason IS NULL)
        OR (ended_at_ms IS NOT NULL AND end_reason IN ('completed', 'stopped'))
    ),
    CONSTRAINT uq_clock_run_exercise_record UNIQUE (exercise_record_id),
    FOREIGN KEY (item_id) REFERENCES item (id) ON DELETE SET NULL,
    FOREIGN KEY (exercise_record_id) REFERENCES exercise_record (id) ON DELETE SET NULL
);

INSERT INTO clock_run_new (
    id, owner, kind, item_id, exercise_record_id, title, focus_seconds,
    rest_seconds, planned_rounds, started_at_ms, ended_at_ms, end_reason,
    revision, created_at_ms, updated_at_ms
)
SELECT
    id, owner, kind, item_id, NULL, title, focus_seconds,
    rest_seconds, planned_rounds, started_at_ms, ended_at_ms, end_reason,
    revision, created_at_ms, updated_at_ms
FROM clock_run;

CREATE TEMP TABLE _clock_exercise_migration_check (
    valid INTEGER NOT NULL,
    CONSTRAINT "migration verification failed: clock_run row count changed" CHECK (valid = 1)
);
INSERT INTO _clock_exercise_migration_check (valid)
SELECT CASE
    WHEN (SELECT COUNT(*) FROM clock_run_new) = (SELECT COUNT(*) FROM clock_run)
    THEN 1 ELSE 0
END;
DROP TABLE _clock_exercise_migration_check;

DROP TABLE clock_run;
ALTER TABLE clock_run_new RENAME TO clock_run;

CREATE UNIQUE INDEX uq_clock_run_active_owner
    ON clock_run (owner) WHERE ended_at_ms IS NULL;
CREATE INDEX idx_clock_run_owner_started ON clock_run (owner, started_at_ms);
CREATE INDEX idx_clock_run_owner_kind_ended ON clock_run (owner, kind, ended_at_ms);

COMMIT;
PRAGMA foreign_keys = ON;
