-- SmartTodo clock data migration
--
-- Run this file ONCE against the old database while the service is stopped:
--   sqlite3 -bail data/data.db < backend/migrations/20261227_clock_runtime.sql
--
-- Requirements:
--   * all tomato clocks and rhythm clocks have already been stopped;
--   * the database file has been backed up;
--   * old timestamps are local times in Asia/Shanghai (UTC+08:00).
--     Change the '+08:00' suffix below before running if that is not true.
--
-- This script is intentionally not called by the application.  It replaces
-- the legacy clock tables and the old tomato completion table with the two
-- canonical clock tables.  New timestamps are UTC epoch milliseconds.

PRAGMA foreign_keys = OFF;
BEGIN IMMEDIATE;

CREATE TEMP TABLE _clock_migration_guard (
    allowed INTEGER NOT NULL,
    CONSTRAINT "migration blocked: stop active clocks and use an un-migrated database" CHECK (allowed = 1)
);
INSERT INTO _clock_migration_guard (allowed)
SELECT CASE
    WHEN (SELECT COUNT(*) FROM tomato_status) = 0
     AND (SELECT COUNT(*) FROM rhythm_session WHERE ended_at IS NULL) = 0
     AND NOT EXISTS (
         SELECT 1 FROM sqlite_master
         WHERE type = 'table' AND name IN ('clock_run', 'clock_record', 'clock_phase')
     )
    THEN 1 ELSE 0
END;
DROP TABLE _clock_migration_guard;

CREATE TABLE clock_run (
    id INTEGER NOT NULL,
    owner VARCHAR(15) NOT NULL,
    kind VARCHAR(16) NOT NULL,
    item_id INTEGER,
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
    CONSTRAINT ck_clock_run_kind CHECK (kind IN ('tomato', 'rhythm')),
    CONSTRAINT ck_clock_run_durations CHECK (focus_seconds > 0 AND rest_seconds > 0),
    CONSTRAINT ck_clock_run_rounds CHECK (planned_rounds > 0),
    CONSTRAINT ck_clock_run_end_state CHECK (
        (ended_at_ms IS NULL AND end_reason IS NULL)
        OR (ended_at_ms IS NOT NULL AND end_reason IN ('completed', 'stopped'))
    ),
    FOREIGN KEY (item_id) REFERENCES item (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX uq_clock_run_active_owner
    ON clock_run (owner) WHERE ended_at_ms IS NULL;
CREATE INDEX idx_clock_run_owner_started ON clock_run (owner, started_at_ms);
CREATE INDEX idx_clock_run_owner_kind_ended ON clock_run (owner, kind, ended_at_ms);

CREATE TABLE clock_record (
    id INTEGER NOT NULL,
    clock_run_id INTEGER,
    owner VARCHAR(15) NOT NULL,
    kind VARCHAR(16) NOT NULL,
    item_id INTEGER,
    title TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    round_number INTEGER NOT NULL,
    phase_type VARCHAR(16) NOT NULL,
    planned_seconds INTEGER NOT NULL,
    scheduled_start_ms BIGINT NOT NULL,
    scheduled_end_ms BIGINT NOT NULL,
    ended_at_ms BIGINT,
    end_reason VARCHAR(16),
    legacy_tomato_record_id INTEGER,
    PRIMARY KEY (id),
    CONSTRAINT uq_clock_record_run_sequence UNIQUE (clock_run_id, sequence),
    CONSTRAINT uq_clock_record_legacy_tomato UNIQUE (legacy_tomato_record_id),
    CONSTRAINT ck_clock_record_kind CHECK (kind IN ('tomato', 'rhythm')),
    CONSTRAINT ck_clock_record_type CHECK (phase_type IN ('focus', 'rest')),
    CONSTRAINT ck_clock_record_time_range CHECK (
        scheduled_end_ms > scheduled_start_ms OR clock_run_id IS NULL
    ),
    CONSTRAINT ck_clock_record_legacy_kind CHECK (
        legacy_tomato_record_id IS NULL
        OR (kind = 'tomato' AND phase_type = 'focus')
    ),
    CONSTRAINT ck_clock_record_end_state CHECK (
        (ended_at_ms IS NULL AND end_reason IS NULL)
        OR (ended_at_ms IS NOT NULL AND end_reason IN ('completed', 'stopped'))
    ),
    FOREIGN KEY (clock_run_id) REFERENCES clock_run (id) ON DELETE SET NULL,
    FOREIGN KEY (item_id) REFERENCES item (id) ON DELETE SET NULL
);
CREATE INDEX idx_clock_record_due
    ON clock_record (clock_run_id, ended_at_ms, scheduled_end_ms);
CREATE INDEX idx_clock_record_analysis
    ON clock_record (owner, kind, phase_type, ended_at_ms);

-- Finished rhythm sessions keep their existing ids as clock_run ids.  This
-- makes every rhythm phase-to-session relationship a direct copy.
CREATE TEMP TABLE _legacy_rhythm_run AS
SELECT
    id AS old_id,
    owner,
    title,
    activity_seconds,
    rest_seconds,
    planned_rounds,
    ended_at,
    COALESCE(end_reason, 'completed') AS final_reason,
    CAST(ROUND((julianday(started_at || '+08:00') - 2440587.5) * 86400000) AS INTEGER)
        AS started_ms,
    CAST(ROUND((julianday(ended_at || '+08:00') - 2440587.5) * 86400000) AS INTEGER)
        AS ended_ms
FROM rhythm_session;

INSERT INTO clock_run (
    id, owner, kind, item_id, title, focus_seconds, rest_seconds,
    planned_rounds, started_at_ms, ended_at_ms, end_reason, revision,
    created_at_ms, updated_at_ms
)
SELECT
    old_id, owner, 'rhythm', NULL, title, activity_seconds, rest_seconds,
    planned_rounds, started_ms, ended_ms, final_reason, 1,
    started_ms, ended_ms
FROM _legacy_rhythm_run;

INSERT INTO clock_record (
    clock_run_id, owner, kind, item_id, title, sequence, round_number,
    phase_type, planned_seconds, scheduled_start_ms, scheduled_end_ms,
    ended_at_ms, end_reason
)
SELECT
    rp.session_id,
    rs.owner,
    'rhythm',
    NULL,
    rs.title,
    rp.sequence,
    rp.round_number,
    CASE rp.phase_type WHEN 'activity' THEN 'focus' ELSE 'rest' END,
    rp.planned_seconds,
    CAST(ROUND((julianday(rp.started_at || '+08:00') - 2440587.5) * 86400000) AS INTEGER),
    CAST(ROUND((julianday(rp.started_at || '+08:00') - 2440587.5) * 86400000) AS INTEGER)
        + rp.planned_seconds * 1000,
    CAST(ROUND((julianday(rp.ended_at || '+08:00') - 2440587.5) * 86400000) AS INTEGER),
    COALESCE(rp.end_reason, 'completed')
FROM rhythm_phase AS rp
JOIN rhythm_session AS rs ON rs.id = rp.session_id
WHERE rp.ended_at IS NOT NULL;

-- Each historical tomato completion becomes one canonical focus record.  It
-- has no original run, so clock_run_id stays NULL.  Item ids were not stored
-- by the old table, so they stay NULL rather than guessing by title.
CREATE TEMP TABLE _legacy_tomato_record AS
SELECT
    id AS old_id,
    owner,
    name,
    CAST(ROUND((julianday(start_time || '+08:00') - 2440587.5) * 86400000) AS INTEGER)
        AS started_ms,
    CAST(ROUND((julianday(finish_time || '+08:00') - 2440587.5) * 86400000) AS INTEGER)
        AS finished_ms
FROM tomato_task_record;

INSERT INTO clock_record (
    clock_run_id, owner, kind, item_id, title, sequence, round_number,
    phase_type, planned_seconds, scheduled_start_ms, scheduled_end_ms,
    ended_at_ms, end_reason, legacy_tomato_record_id
)
SELECT
    NULL,
    owner,
    'tomato',
    NULL,
    name,
    1,
    1,
    'focus',
    CAST(ROUND((finished_ms - started_ms) / 1000.0) AS INTEGER),
    started_ms,
    finished_ms,
    finished_ms,
    'completed',
    old_id
FROM _legacy_tomato_record;

CREATE TEMP TABLE _clock_migration_check (
    valid INTEGER NOT NULL,
    CONSTRAINT "migration verification failed: imported record counts differ" CHECK (valid = 1)
);
INSERT INTO _clock_migration_check (valid)
SELECT CASE
    WHEN (SELECT COUNT(*) FROM clock_run WHERE kind = 'rhythm')
         = (SELECT COUNT(*) FROM rhythm_session)
     AND (SELECT COUNT(*) FROM clock_record WHERE legacy_tomato_record_id IS NOT NULL)
         = (SELECT COUNT(*) FROM tomato_task_record)
     AND (SELECT COUNT(*) FROM clock_record WHERE kind = 'rhythm')
         = (
             SELECT COUNT(*)
             FROM rhythm_phase AS rp
             JOIN rhythm_session AS rs ON rs.id = rp.session_id
             WHERE rp.ended_at IS NOT NULL
         )
    THEN 1 ELSE 0
END;
DROP TABLE _clock_migration_check;

DROP TABLE _legacy_tomato_record;
DROP TABLE _legacy_rhythm_run;

DROP TABLE rhythm_phase;
DROP TABLE rhythm_session;
DROP TABLE tomato_task_record;
DROP TABLE tomato_status;

COMMIT;
PRAGMA foreign_keys = ON;
