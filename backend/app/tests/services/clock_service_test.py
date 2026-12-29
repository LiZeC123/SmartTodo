from datetime import datetime, timedelta

import pytest
import sqlalchemy as sal
from sqlalchemy.exc import IntegrityError

from app.models.clock import ClockKind, ClockPhaseType, ClockRecord, ClockRun
from app.models.exercise import ExerciseStatus
from app.models.item import Item
from app.services.clock_service import ClockService
from app.services.event_log_manager import EventManager
from app.services.exercise_manager import ExerciseManager
from app.services.item_manager import ItemManager
from app.tests.services.make_db import make_new_db

OWNER = "clock-user"
START_MS = 1_800_000_000_000


def make_service():
    db = make_new_db()
    clock = {"now": START_MS}
    events = EventManager(db)
    items = ItemManager(events)
    service = ClockService(db, items, events, time_ms=lambda: clock["now"])
    return db, clock, items, service


def make_item(items: ItemManager, expected: int = 2) -> Item:
    item = Item(name="测试任务", owner=OWNER, expected_tomato=expected)
    items.create(item)
    return item


def test_delayed_settlement_uses_scheduled_times_and_counts_once():
    db, clock, items, service = make_service()
    item = make_item(items, 2)
    snapshot, message = service.start_tomato(OWNER, item.id)
    assert message == ""
    assert snapshot is not None
    assert snapshot["active"]["phase"] == "focus"
    assert snapshot["active"]["totalRounds"] == 2
    assert db.scalar(sal.select(sal.func.count(ClockRecord.id))) == 4

    clock["now"] += 25 * 60 * 1000
    active = service.snapshot(OWNER)["active"]
    assert active["phase"] == "rest"
    assert active["round"] == 1
    assert item.used_tomato == 1
    # Repeated reads cannot apply a completed focus phase twice.
    assert service.snapshot(OWNER)["active"]["phase"] == "rest"
    assert item.used_tomato == 1

    clock["now"] += 35 * 60 * 1000
    snapshot = service.snapshot(OWNER)
    assert snapshot["active"] is None
    assert item.used_tomato == 2
    records = db.execute(
        sal.select(ClockRecord)
        .where(
            ClockRecord.ended_at_ms.is_not(None),
            ClockRecord.phase_type == ClockPhaseType.Focus,
        )
        .order_by(ClockRecord.id)
    ).scalars().all()
    assert len(records) == 2
    assert records[0].ended_at_ms == START_MS + 25 * 60 * 1000
    assert records[1].ended_at_ms == START_MS + 55 * 60 * 1000


def test_tomato_state_is_only_injected_while_tomato_is_active():
    db, clock, items, service = make_service()
    assert service.get_tomato_state(OWNER) == ""

    item = make_item(items, 1)
    service.start_tomato(OWNER, item.id)
    assert "工作状态" in service.get_tomato_state(OWNER)

    clock["now"] += 25 * 60 * 1000
    assert "休息状态" in service.get_tomato_state(OWNER)
    service.finish_tomato(OWNER)
    assert service.get_tomato_state(OWNER) == ""


def test_exercise_is_a_count_up_clock_and_mutually_exclusive(monkeypatch):
    import app.services.exercise_manager as exercise_module

    db, clock, items, service = make_service()
    exercise = ExerciseManager(db, service)
    current = {"value": datetime.fromtimestamp(START_MS / 1000)}
    monkeypatch.setattr(exercise_module, "now", lambda: current["value"])

    record, message = exercise.start_exercise("跑步", OWNER)
    assert message == ""
    assert record is not None

    active = service.snapshot(OWNER)["active"]
    assert active["kind"] == ClockKind.Exercise
    assert active["mode"] == "countup"
    assert active["exerciseRecordId"] == record.id
    assert active["elapsedMs"] == 0

    current["value"] += timedelta(seconds=65)
    clock["now"] += 65 * 1000
    assert service.snapshot(OWNER)["active"]["elapsedMs"] == 65 * 1000
    assert db.scalar(
        sal.select(sal.func.count(ClockRecord.id)).where(ClockRecord.clock_run_id == active["id"])
    ) == 0

    snapshot, message = service.start_tomato(OWNER, 1)
    assert snapshot is None and "运动" in message
    snapshot, message = service.start_rhythm(OWNER, "冲突")
    assert snapshot is None and "运动" in message
    assert exercise.start_exercise("游泳", OWNER)[0] is None

    record, message = exercise.finish_exercise(OWNER, record_id=record.id)
    assert message == ""
    assert record is not None and record.status == ExerciseStatus.Completed
    assert service.snapshot(OWNER)["active"] is None
    assert service.get_tomato_state(OWNER) == ""

    # 运动结束后番茄钟可以正常启动。
    item = make_item(items, 1)
    snapshot, message = service.start_tomato(OWNER, item.id)
    assert message == ""
    assert snapshot is not None and snapshot["active"]["kind"] == ClockKind.Tomato


def test_exercise_cannot_start_while_another_clock_is_active(monkeypatch):
    import app.services.exercise_manager as exercise_module

    db, clock, items, service = make_service()
    exercise = ExerciseManager(db, service)
    monkeypatch.setattr(exercise_module, "now", lambda: datetime.fromtimestamp(START_MS / 1000))

    item = make_item(items, 1)
    service.start_tomato(OWNER, item.id)
    record, message = exercise.start_exercise("跑步", OWNER)
    assert record is None and "番茄钟" in message
    service.finish_tomato(OWNER)

    snapshot, message = service.start_rhythm(OWNER, "读论文", 1, 1, 1)
    assert message == "" and snapshot is not None
    record, message = exercise.start_exercise("跑步", OWNER)
    assert record is None and "节律" in message


def test_plan_is_frozen_and_quota_change_only_affects_next_run():
    db, clock, items, service = make_service()
    item = make_item(items, 1)
    service.start_tomato(OWNER, item.id)
    item.expected_tomato = 2
    db.flush()
    run = db.scalar(sal.select(ClockRun))
    assert run is not None
    assert run.planned_rounds == 1
    assert db.scalar(sal.select(sal.func.count(ClockRecord.id))) == 2

    clock["now"] += 30 * 60 * 1000
    assert service.snapshot(OWNER)["active"] is None
    assert item.used_tomato == 1
    assert service.start_tomato(OWNER, item.id)[0] is not None


def test_finishing_during_rest_does_not_count_another_focus():
    _, clock, items, service = make_service()
    item = make_item(items, 3)
    service.start_tomato(OWNER, item.id)
    clock["now"] += 25 * 60 * 1000
    assert service.snapshot(OWNER)["active"]["phase"] == "rest"
    success, _, snapshot = service.finish_tomato(OWNER)
    assert snapshot is not None
    assert success and snapshot["active"] is None
    assert item.used_tomato == 1


def test_cancel_does_not_count_and_stale_clock_id_cannot_stop_next_run():
    _, clock, items, service = make_service()
    first = make_item(items, 2)
    second = make_item(items, 1)
    started = service.start_tomato(OWNER, first.id)[0]
    assert started is not None and started["active"] is not None
    first_clock_id = started["active"]["id"]
    clock["now"] += 10 * 60 * 1000
    success, _, snapshot = service.cancel_tomato(OWNER, first_clock_id, "做别的")
    assert snapshot is not None
    assert success and snapshot["active"] is None
    assert first.used_tomato == 0

    started = service.start_tomato(OWNER, second.id)[0]
    assert started is not None and started["active"] is not None
    new_clock_id = started["active"]["id"]
    success, _, _ = service.finish_tomato(OWNER, first_clock_id)
    assert not success
    assert service.snapshot(OWNER)["active"]["id"] == new_clock_id


def test_database_enforces_one_active_clock_per_owner():
    db, _, _, service = make_service()
    run = ClockRun(
        owner=OWNER,
        kind=ClockKind.Rhythm,
        title="手动构造",
        focus_seconds=60,
        rest_seconds=60,
        planned_rounds=1,
        started_at_ms=START_MS,
        created_at_ms=START_MS,
        updated_at_ms=START_MS,
    )
    db.add(run)
    db.flush()
    duplicate = ClockRun(
        owner=OWNER,
        kind=ClockKind.Tomato,
        title="重复",
        focus_seconds=60,
        rest_seconds=60,
        planned_rounds=1,
        started_at_ms=START_MS,
        created_at_ms=START_MS,
        updated_at_ms=START_MS,
    )
    db.add(duplicate)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_users_are_isolated():
    _, _, items, service = make_service()
    item = make_item(items, 1)
    assert service.start_tomato(OWNER, item.id)[0] is not None
    assert service.snapshot("another-user")["active"] is None
    success, _, _ = service.finish_tomato("another-user")
    assert not success
    assert service.snapshot(OWNER)["active"] is not None


def test_focus_stops_if_the_task_is_completed_from_another_page():
    db, _, items, service = make_service()
    item = make_item(items, 2)
    service.start_tomato(OWNER, item.id)
    item.used_tomato = item.expected_tomato
    db.flush()
    snapshot = service.snapshot(OWNER)
    assert snapshot["active"] is None
