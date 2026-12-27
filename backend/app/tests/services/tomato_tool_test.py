import json
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import sqlalchemy as sal

import app.services.tomato_manager as tomato_module
from app.models.item import Item
from app.services.assistant_tool import AssistantTool
from app.services.event_log_manager import EventManager
from app.services.item_manager import ItemManager
from app.services.tomato_manager import TomatoManager, TomatoRecordManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

OWNER = "tomato-tool-user"


def _make_tool(monkeypatch):
    db = make_new_db()
    clock = {"now": now().replace(microsecond=0)}
    monkeypatch.setattr(tomato_module, "now", lambda: clock["now"])
    events = EventManager(db)
    items = ItemManager(events)
    tomato_manager = TomatoManager(items)
    records = TomatoRecordManager(tomato_manager)
    host = SimpleNamespace(
        history_manager=None,
        item_manager=items,
        exercise_manager=None,
        tomato_record_manager=records,
    )
    tool = AssistantTool(cast(Any, host), OWNER)
    return tool, records, items, db, clock


def test_assistant_can_record_a_historical_tomato_without_touching_tasks(monkeypatch):
    tool, records, items, db, clock = _make_tool(monkeypatch)
    started = clock["now"] - timedelta(minutes=45)
    ended = clock["now"]
    before_items = db.scalar(sal.select(sal.func.count(Item.id)))
    _, methods = tool.collect()
    assert "record_tomato_session" in methods

    result = json.loads(
        tool.record_tomato_session(
            json.dumps(
                {
                    "title": "整理资料",
                    "started_at": started.strftime("%Y-%m-%d %H:%M:%S"),
                    "ended_at": ended.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
        )
    )
    assert result["success"] is True
    assert result["record"]["title"] == "整理资料"
    assert result["record"]["durationSeconds"] == 45 * 60
    assert db.scalar(sal.select(sal.func.count(Item.id))) == before_items
    assert items.select_all(OWNER, None) == {"todayTask": [], "activeTask": []}
    report = records.get_time_line_summary(OWNER)
    assert report["counter"]["tomatoCounts"] == 1
    assert report["counter"]["totalMinutes"] == 45


def test_assistant_cannot_create_invalid_tomato_history(monkeypatch):
    tool, _, _, _, clock = _make_tool(monkeypatch)
    ended = clock["now"]

    def error_for(title: str, started, finished) -> dict:
        return json.loads(
            tool.record_tomato_session(
                json.dumps(
                    {
                        "title": title,
                        "started_at": started.strftime("%Y-%m-%d %H:%M:%S"),
                        "ended_at": finished.strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )
            )
        )

    assert error_for("", ended - timedelta(minutes=10), ended)["success"] is False
    assert error_for("测试", ended, ended)["success"] is False
    assert error_for("测试", ended - timedelta(minutes=10), ended + timedelta(minutes=1))[
        "success"
    ] is False
    malformed = json.loads(tool.record_tomato_session("not-json"))
    assert malformed["success"] is False
