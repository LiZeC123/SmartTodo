from datetime import timedelta

import sqlalchemy as sal

import app.services.exercise_manager as exercise_module
from app.models.event import EventLog
from app.models.exercise import ExerciseRecord
from app.services.exercise_manager import ExerciseManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

owner = "user"
START = now().replace(microsecond=0)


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
