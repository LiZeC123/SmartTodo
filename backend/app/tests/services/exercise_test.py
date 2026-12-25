from datetime import timedelta

import sqlalchemy as sal

import app.services.exercise_manager as exercise_module
from app.models.event import EventLog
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
