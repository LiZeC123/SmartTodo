import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest

import app.services.exercise_manager as exercise_module
from app.services.assistant_tool import AssistantTool
from app.services.exercise_manager import ExerciseManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

owner = "user"
START = now().replace(microsecond=0)


def _make_tool(monkeypatch) -> tuple[AssistantTool, ExerciseManager, dict[str, datetime]]:
    db = make_new_db()
    manager = ExerciseManager(db)
    clock = {"now": START}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])
    monkeypatch.setattr(
        exercise_module,
        "today_begin",
        lambda: clock["now"].replace(hour=0, minute=0, second=0, microsecond=0),
    )
    host = SimpleNamespace(
        history_manager=None,
        item_manager=None,
        exercise_manager=manager,
    )
    return AssistantTool(cast(Any, host), owner), manager, clock


def _load(raw: str) -> dict[str, Any]:
    return json.loads(raw)


def test_exercise_tools_support_the_full_record_lifecycle(monkeypatch):
    tool, _, clock = _make_tool(monkeypatch)

    started = _load(tool.start_exercise(json.dumps({"activity": "跑步"})))
    assert started["success"] is True
    active_id = started["record"]["id"]
    assert started["record"]["status"] == "active"

    clock["now"] = START + timedelta(minutes=5)
    active_state = _load(tool.query_exercise(""))
    assert active_state["result"]["active"]["id"] == active_id
    assert active_state["result"]["active"]["elapsedSeconds"] == 5 * 60

    conflict = _load(tool.start_exercise(json.dumps({"activity": "游泳"})))
    assert conflict["success"] is False
    assert conflict["message"]

    clock["now"] = START + timedelta(minutes=40)
    ended_at = (START + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    finished = _load(
        tool.finish_exercise(json.dumps({"record_id": active_id, "ended_at": ended_at, "workload": "5.00km"}))
    )
    assert finished["success"] is True
    assert finished["record"]["status"] == "completed"
    assert finished["record"]["durationSeconds"] == 30 * 60
    assert finished["record"]["workload"] == "5.00km"

    no_active = _load(tool.finish_exercise("{}"))
    assert no_active["success"] is False

    corrected = _load(
        tool.correct_exercise(
            json.dumps(
                {
                    "record_id": active_id,
                    "activity": "慢跑",
                    "duration_minutes": 25,
                    "workload": "230次",
                }
            )
        )
    )
    assert corrected["success"] is True
    assert corrected["record"]["activity"] == "慢跑"
    assert corrected["record"]["durationSeconds"] == 25 * 60
    assert corrected["record"]["workload"] == "230次"

    recorded = _load(
        tool.record_exercise(
            json.dumps(
                {
                    "activity": "拉伸",
                    "started_at": (START + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S"),
                    "duration_minutes": 10,
                    "workload": "2.02 km",
                }
            )
        )
    )
    assert recorded["success"] is True
    assert recorded["record"]["durationSeconds"] == 10 * 60
    assert recorded["record"]["workload"] == "2.02 km"

    missing_time = _load(tool.record_exercise(json.dumps({"activity": "拉伸"})))
    assert missing_time["success"] is False
    unknown_record = _load(tool.correct_exercise(json.dumps({"record_id": 999999, "activity": "慢跑"})))
    assert unknown_record["success"] is False

    report = _load(tool.query_exercise(json.dumps({"days": 30})))
    assert report["success"] is True
    assert report["result"]["totalCount"] == 2
    assert {record["activity"] for record in report["result"]["records"]} == {"慢跑", "拉伸"}

    unsupported_window = _load(tool.query_exercise(json.dumps({"days": 366})))
    assert unsupported_window["success"] is False


@pytest.mark.parametrize(
    "tool_name",
    ["start_exercise", "finish_exercise", "correct_exercise", "record_exercise", "query_exercise"],
)
def test_exercise_tools_reject_malformed_arguments_without_changing_records(monkeypatch, tool_name: str):
    tool, manager, _ = _make_tool(monkeypatch)

    result = _load(getattr(tool, tool_name)("not-json"))

    assert result["success"] is False
    assert result["message"]
    state = manager.get_state(owner)
    assert manager.get_active(owner) is None
    assert state["recentActivities"] == []


def test_finish_exercise_tool_rejects_an_unusable_record_id(monkeypatch):
    tool, _, _ = _make_tool(monkeypatch)

    result = _load(tool.finish_exercise(json.dumps({"record_id": "not-a-number"})))

    assert result["success"] is False
    assert result["message"]
