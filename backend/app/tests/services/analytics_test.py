from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.models.clock import ClockEndReason, ClockKind, ClockPhaseType, ClockRecord
from app.models.exercise import ExerciseRecord, ExerciseStatus
from app.services.analytics_manager import AnalyticsManager
from app.tests.services.make_db import make_new_db

OWNER = "analytics-user"
TZ = ZoneInfo("Asia/Shanghai")
NOW = datetime(2026, 12, 30, 12, 0, tzinfo=TZ)


def ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def add_clock(
    db,
    start: datetime,
    end: datetime,
    *,
    kind: str = ClockKind.Tomato,
    phase: str = ClockPhaseType.Focus,
    reason: str = ClockEndReason.Completed,
    scheduled_end: datetime | None = None,
    owner: str = OWNER,
    ended: bool = True,
) -> ClockRecord:
    record = ClockRecord(
        clock_run_id=None,
        owner=owner,
        kind=kind,
        title="测试",
        sequence=1,
        round_number=1,
        phase_type=phase,
        planned_seconds=int((scheduled_end or end).timestamp() - start.timestamp()),
        scheduled_start_ms=ms(start),
        scheduled_end_ms=ms(scheduled_end or end),
        ended_at_ms=ms(end) if ended else None,
        end_reason=reason if ended else None,
    )
    db.add(record)
    db.flush()
    return record


def add_exercise(
    db, start: datetime, end: datetime, *, owner: str = OWNER, status: str = ExerciseStatus.Completed
) -> ExerciseRecord:
    record = ExerciseRecord(
        owner=owner,
        activity="跑步",
        start_time=start.replace(tzinfo=None),
        end_time=end.replace(tzinfo=None),
        duration_seconds=int((end - start).total_seconds()),
        note="",
        status=status,
    )
    db.add(record)
    db.flush()
    return record


def make_analytics_db():
    db = make_new_db()
    add_clock(
        db,
        datetime(2026, 12, 29, 23, 50, tzinfo=TZ),
        datetime(2026, 12, 30, 0, 15, tzinfo=TZ),
    )
    add_clock(
        db,
        datetime(2026, 12, 30, 9, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 9, 20, tzinfo=TZ),
    )
    add_clock(
        db,
        datetime(2026, 12, 30, 10, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 10, 5, tzinfo=TZ),
        reason=ClockEndReason.Stopped,
    )
    add_clock(
        db,
        datetime(2026, 12, 30, 9, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 9, 30, tzinfo=TZ),
        kind=ClockKind.Rhythm,
    )
    add_clock(
        db,
        datetime(2026, 12, 30, 9, 30, tzinfo=TZ),
        datetime(2026, 12, 30, 9, 40, tzinfo=TZ),
        kind=ClockKind.Rhythm,
        phase=ClockPhaseType.Rest,
    )
    # The unresolved current phase must not enter any total.
    add_clock(
        db,
        datetime(2026, 12, 30, 11, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 12, 0, tzinfo=TZ),
        ended=False,
    )
    # Outside the seven-day window.
    add_clock(
        db,
        datetime(2026, 12, 23, 9, 0, tzinfo=TZ),
        datetime(2026, 12, 23, 9, 25, tzinfo=TZ),
    )
    add_exercise(
        db,
        datetime(2026, 12, 29, 23, 0, tzinfo=TZ),
        datetime(2026, 12, 29, 23, 40, tzinfo=TZ),
    )
    add_exercise(
        db,
        datetime(2026, 12, 30, 8, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 8, 0, tzinfo=TZ),
        status=ExerciseStatus.Active,
    )
    add_exercise(
        db,
        datetime(2026, 12, 30, 7, 0, tzinfo=TZ),
        datetime(2026, 12, 30, 7, 30, tzinfo=TZ),
        owner="other-user",
    )
    db.commit()
    return db


def test_overview_splits_cross_midnight_and_counts_on_completion_day():
    db = make_analytics_db()
    result = AnalyticsManager(db, time_ms=lambda: ms(NOW)).get_overview(OWNER, 7)

    assert result["range"] == {
        "days": 7,
        "from": "2026-12-24",
        "to": "2026-12-30",
        "timezone": "Asia/Shanghai",
    }
    tomato = result["sources"]["tomato"]
    assert tomato["summary"] == {"completedCount": 2, "focusSeconds": 3000}
    by_date = {day["date"]: day for day in tomato["trend"]}
    assert by_date["2026-12-29"]["focusSeconds"] == 600
    assert by_date["2026-12-30"]["focusSeconds"] == 2400
    assert by_date["2026-12-29"]["completedCount"] == 0
    assert by_date["2026-12-30"]["completedCount"] == 2

    rhythm = result["sources"]["rhythm"]
    assert rhythm["summary"] == {
        "activitySeconds": 1800,
        "restSeconds": 600,
        "completedRounds": 1,
    }
    exercise = result["sources"]["exercise"]
    assert exercise["summary"] == {"completedCount": 1, "durationSeconds": 2400}
    # A record completed outside the window is excluded entirely.
    assert sum(day["durationSeconds"] for day in exercise["trend"]) == 2400


def test_summary_equals_sum_of_daily_values_and_30_days_includes_older_records():
    db = make_analytics_db()
    manager = AnalyticsManager(db, time_ms=lambda: ms(NOW))
    for days in (7, 30):
        result = manager.get_overview(OWNER, days)
        for source in result["sources"].values():
            assert len(source["trend"]) == days
            assert all(
                sum(day[key] for day in source["trend"]) == value
                for key, value in source["summary"].items()
            )
    assert manager.get_overview(OWNER, 30)["sources"]["tomato"]["summary"]["focusSeconds"] == 4500


def test_empty_overview_and_invalid_range():
    db = make_new_db()
    manager = AnalyticsManager(db, time_ms=lambda: ms(NOW))
    result = manager.get_overview(OWNER, 7)
    assert result["sources"]["tomato"]["summary"] == {"completedCount": 0, "focusSeconds": 0}
    assert len(result["sources"]["rhythm"]["trend"]) == 7
    with pytest.raises(ValueError):
        manager.get_overview(OWNER, 14)
