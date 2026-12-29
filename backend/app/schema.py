"""Schema readiness checks.

Clock data conversion is intentionally an operator-run SQL migration.  The
application never rewrites old tables at startup; it only refuses to run
against an un-migrated or half-migrated database.
"""

import sqlalchemy as sal

LEGACY_CLOCK_TABLES = {
    "clock_phase",
    "rhythm_phase",
    "rhythm_session",
    "tomato_status",
    "tomato_task_record",
}
CLOCK_TABLES = {"clock_run", "clock_record"}
CLOCK_RUN_EXERCISE_COLUMNS = {"exercise_record_id"}


def ensure_clock_schema_ready(engine) -> None:
    tables = set(sal.inspect(engine).get_table_names())
    legacy = sorted(tables & LEGACY_CLOCK_TABLES)
    if legacy:
        raise RuntimeError(
            "检测到旧时钟数据表，请先停止服务并按 README 执行一次性 SQL 迁移："
            + ", ".join(legacy)
        )

    present = tables & CLOCK_TABLES
    if present and present != CLOCK_TABLES:
        raise RuntimeError(
            "时钟数据表不完整，请使用迁移前备份和一次性 SQL 重新完成迁移："
            + ", ".join(sorted(present))
        )

    if "clock_run" in present:
        columns = {column["name"] for column in sal.inspect(engine).get_columns("clock_run")}
        missing = sorted(CLOCK_RUN_EXERCISE_COLUMNS - columns)
        if missing:
            raise RuntimeError(
                "检测到旧版时钟表结构，请先停止服务并按 README 执行一次性 SQL 迁移："
                "backend/migrations/20261229_exercise_clock.sql"
            )
