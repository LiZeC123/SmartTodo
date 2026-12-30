from datetime import datetime, timedelta
from typing import Any

import pytest
import sqlalchemy as sal

import app.services.exercise_manager as exercise_module
from app.models.event import EventLog
from app.models.exercise import ExerciseRecord
from app.services.exercise_manager import ExerciseManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

owner = "user"
START = now().replace(microsecond=0)


def _make_manager(monkeypatch) -> tuple[ExerciseManager, dict[str, datetime]]:
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])
    return manager, clock


def test_record_duration_and_no_event_log(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])

    record, message = manager.start_exercise("跑步", owner)
    assert message == ""
    assert record is not None
    assert manager.start_exercise("划船机", owner)[0] is None

    clock["now"] += timedelta(minutes=30)
    record, message = manager.finish_exercise(owner)
    assert message == ""
    assert record is not None
    assert record.duration_seconds == 30 * 60
    assert db.scalar(sal.select(sal.func.count()).select_from(EventLog)) == 0

    clock["now"] += timedelta(minutes=30)
    record, message = manager.correct_exercise(owner, record.id, duration_minutes=40)
    assert message == ""
    assert record is not None
    assert record.duration_seconds == 40 * 60

    record, message = manager.record_exercise(owner, "散步", duration_minutes=20)
    assert message == ""
    assert record is not None
    assert record.duration_seconds == 20 * 60
    result, message = manager.query_exercise(owner)
    assert message == ""
    assert result is not None
    assert result["totalCount"] == 2
    assert result["totalDurationSeconds"] == 60 * 60
    assert db.scalar(sal.select(sal.func.count()).select_from(EventLog)) == 0


def test_invalid_time_correction_is_rejected(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])

    record, _ = manager.start_exercise("跑步", owner)
    assert record is not None
    clock["now"] += timedelta(minutes=10)
    _, message = manager.finish_exercise(owner, duration_minutes=20)
    assert message != ""
    assert manager.get_active(owner) is not None
    assert manager.finish_exercise(owner, record_id=record.id)[0] is not None


def test_optional_workload_is_kept_as_an_unparsed_string(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])

    record, message = manager.record_exercise(owner, "划船机", duration_minutes=20, workload=" 230次 ")
    assert message == ""
    assert record is not None
    assert record.workload == "230次"
    assert manager.to_dict(record)["workload"] == "230次"

    _, message = manager.correct_exercise(owner, record.id, workload="2.02km")
    assert message == ""
    assert record.workload == "2.02km"

    _, message = manager.correct_exercise(owner, record.id, workload="x" * 101)
    assert "运动量" in message

    record_without_workload, message = manager.record_exercise(owner, "散步", duration_minutes=5)
    assert message == ""
    assert record_without_workload is not None
    assert record_without_workload.workload is None


def test_recent_activities_are_distinct_and_include_active(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])

    for activity in ["散步", "跑步", "散步", "游泳", "拉伸", "骑行", "跳绳", "瑜伽", "爬楼"]:
        manager.record_exercise(owner, activity, duration_minutes=5)
        clock["now"] += timedelta(minutes=10)

    manager.start_exercise("力量训练", owner)
    recent = manager.get_recent_activities(owner)
    assert recent == ["力量训练", "爬楼", "瑜伽", "跳绳", "骑行", "拉伸", "游泳", "散步"]
    assert len(recent) == 8


def test_completed_record_list_is_paginated_and_excludes_active(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])

    for activity in ["散步", "跑步", "游泳"]:
        manager.record_exercise(owner, activity, duration_minutes=10)
        clock["now"] += timedelta(minutes=20)
    manager.record_exercise("其他用户", "骑行", duration_minutes=10)
    active, _ = manager.start_exercise("力量训练", owner)
    assert active is not None

    page, message = manager.list_completed_records(owner, offset=0, limit=2)
    assert message == ""
    assert page is not None
    assert page["totalCount"] == 3
    assert [record["activity"] for record in page["records"]] == ["游泳", "跑步"]
    assert all(record["id"] != active.id for record in page["records"])

    page, message = manager.list_completed_records(owner, offset=2, limit=2)
    assert message == ""
    assert page is not None
    assert [record["activity"] for record in page["records"]] == ["散步"]

    assert manager.list_completed_records(owner, limit=51)[0] is None
    assert manager.list_completed_records(owner, offset=-1)[0] is None


def test_start_race_returns_existing_active_message(monkeypatch):
    db = make_new_db()
    manager = ExerciseManager(db)

    first, message = manager.start_exercise("力量训练", owner)
    assert first is not None
    assert message == ""

    original_get_active = manager.get_active
    skip_precheck = {"remaining": 1}

    def racing_get_active(owner: str):
        if skip_precheck["remaining"] > 0:
            skip_precheck["remaining"] -= 1
            return None
        return original_get_active(owner)

    monkeypatch.setattr(manager, "get_active", racing_get_active)
    second, message = manager.start_exercise("游泳", owner)
    assert second is None
    assert "已有进行中的运动[力量训练]" in message
    assert db.scalar(sal.select(sal.func.count()).select_from(ExerciseRecord)) == 1


@pytest.mark.parametrize("invalid_activity", [None, "", "   ", "跑" * 81])
def test_start_exercise_rejects_invalid_activity(monkeypatch, invalid_activity: Any):
    manager, _ = _make_manager(monkeypatch)

    record, message = manager.start_exercise(invalid_activity, owner)

    assert record is None
    assert message
    assert manager.get_active(owner) is None


def test_finish_accepts_each_supported_time_style(monkeypatch):
    cases: list[tuple[dict[str, Any], int]] = [
        ({}, 60),
        ({"ended_at": START + timedelta(minutes=40)}, 40),
        ({"ended_minutes_ago": 10}, 50),
        ({"duration_minutes": 25}, 25),
    ]

    for finish_kwargs, expected_minutes in cases:
        manager, clock = _make_manager(monkeypatch)
        active, _ = manager.start_exercise("跑步", owner)
        assert active is not None
        clock["now"] = START + timedelta(minutes=60)

        finished, message = manager.finish_exercise(owner, **finish_kwargs)

        assert message == ""
        assert finished is not None
        assert finished.duration_seconds == expected_minutes * 60


def test_finish_rejects_conflicting_adjustments_without_closing_the_record(monkeypatch):
    manager, clock = _make_manager(monkeypatch)
    active, _ = manager.start_exercise("跑步", owner)
    assert active is not None
    clock["now"] = START + timedelta(minutes=60)

    finished, message = manager.finish_exercise(
        owner,
        ended_at=START + timedelta(minutes=30),
        duration_minutes=20,
    )

    assert finished is None
    assert message
    current = manager.get_active(owner)
    assert current is not None
    assert current.id == active.id


def test_finish_requires_an_active_record(monkeypatch):
    manager, _ = _make_manager(monkeypatch)
    assert manager.finish_exercise(owner)[0] is None

    completed, _ = manager.record_exercise(owner, "散步", duration_minutes=20)
    assert completed is not None
    assert manager.finish_exercise(owner, record_id=completed.id)[0] is None
    assert manager.finish_exercise(owner, record_id=999999)[0] is None


def test_correct_exercise_changes_activity_and_times(monkeypatch):
    manager, clock = _make_manager(monkeypatch)
    clock["now"] = START + timedelta(minutes=60)
    record, _ = manager.record_exercise(
        owner,
        "散步",
        started_at=START,
        ended_at=START + timedelta(minutes=30),
    )
    assert record is not None

    changed, message = manager.correct_exercise(owner, record.id, activity="慢跑")
    assert message == ""
    assert changed is not None
    assert changed.activity == "慢跑"
    assert changed.duration_seconds == 30 * 60

    changed, message = manager.correct_exercise(
        owner,
        record.id,
        ended_at=START + timedelta(minutes=20),
    )
    assert message == ""
    assert changed is not None
    assert changed.duration_seconds == 20 * 60

    changed, message = manager.correct_exercise(
        owner,
        record.id,
        started_at=START + timedelta(minutes=5),
    )
    assert message == ""
    assert changed is not None
    assert changed.duration_seconds == 15 * 60


def test_correct_exercise_rejects_incomplete_invalid_or_active_changes(monkeypatch):
    manager, clock = _make_manager(monkeypatch)
    clock["now"] = START + timedelta(minutes=60)
    completed, _ = manager.record_exercise(
        owner,
        "散步",
        started_at=START,
        ended_at=START + timedelta(minutes=30),
    )
    assert completed is not None

    assert manager.correct_exercise(owner, completed.id)[0] is None
    assert manager.correct_exercise(owner, completed.id, activity="   ")[0] is None
    assert (
        manager.correct_exercise(
            owner,
            completed.id,
            duration_minutes=10,
            ended_at=START + timedelta(minutes=20),
        )[0]
        is None
    )
    assert manager.correct_exercise(owner, 999999, activity="慢跑")[0] is None
    assert manager.correct_exercise(owner, completed.id, ended_at=START)[0] is None

    active, _ = manager.start_exercise("力量训练", owner)
    assert active is not None
    assert manager.correct_exercise(owner, active.id, activity="瑜伽")[0] is None
    assert manager.get_active(owner) is not None


def test_record_exercise_supports_explicit_times_and_durations(monkeypatch):
    manager, clock = _make_manager(monkeypatch)
    clock["now"] = START + timedelta(minutes=60)
    cases: list[tuple[dict[str, Any], int]] = [
        ({"started_at": START, "ended_at": START + timedelta(minutes=20)}, 20),
        ({"started_at": START + timedelta(minutes=5), "duration_minutes": 15}, 15),
        ({"started_at": START + timedelta(minutes=10)}, 50),
        ({"ended_at": START + timedelta(minutes=45), "duration_minutes": 20}, 20),
        ({"duration_minutes": 30}, 30),
    ]

    for record_kwargs, expected_minutes in cases:
        record, message = manager.record_exercise(owner, "散步", **record_kwargs)

        assert message == ""
        assert record is not None
        assert record.duration_seconds == expected_minutes * 60


def test_record_exercise_rejects_incomplete_or_invalid_input(monkeypatch):
    manager, _ = _make_manager(monkeypatch)

    assert manager.record_exercise(owner, "散步")[0] is None
    assert (
        manager.record_exercise(
            owner,
            "散步",
            started_at=START,
            ended_at=START + timedelta(minutes=10),
            duration_minutes=5,
        )[0]
        is None
    )
    assert (
        manager.record_exercise(
            owner,
            "散步",
            started_at=START,
            ended_at=START + timedelta(minutes=10),
        )[0]
        is None
    )
    assert manager.get_recent_activities(owner) == []


def test_query_exercise_rejects_invalid_windows(monkeypatch):
    manager, _ = _make_manager(monkeypatch)
    invalid_days: list[Any] = [0, True, "bad", 1.5, 366]

    for days in invalid_days:
        result, message = manager.query_exercise(owner, days)
        assert result is None
        assert message
