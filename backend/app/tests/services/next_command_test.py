from datetime import timedelta

import sqlalchemy as sal

from app.models.assistant import History
from app.models.item import Item, ItemType, TomatoType
from app.services.assistant import AssistantManager
from app.services.checkin_manager import CheckinManager
from app.services.config_manager import ConfigManager
from app.services.event_log_manager import EventManager
from app.services.exercise_manager import ExerciseManager
from app.services.item_manager import ItemManager
from app.services.rhythm_manager import RhythmManager
from app.services.tomato_manager import TomatoManager, TomatoRecordManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

owner = "user"


def make_assistant():
    db = make_new_db()
    event_manager = EventManager(db)
    item_manager = ItemManager(event_manager)
    tomato_manager = TomatoManager(item_manager)
    config_manager = ConfigManager()
    checkin_manager = CheckinManager(config_manager, item_manager)
    assistant = AssistantManager(
        config_manager,
        TomatoRecordManager(tomato_manager),
        rhythm_manager=RhythmManager(db, event_manager),
        exercise_manager=ExerciseManager(db),
        checkin_manager=checkin_manager,
    )
    return db, event_manager, item_manager, checkin_manager, assistant


def test_next_injects_today_overdue_and_pending_checkin(monkeypatch):
    db, event_manager, item_manager, checkin_manager, assistant = make_assistant()
    item_manager.create(Item(name="今日任务", item_type=ItemType.Single, owner=owner, tomato_type=TomatoType.Today))
    item_manager.create(
        Item(
            name="逾期任务",
            item_type=ItemType.Single,
            owner=owner,
            deadline=now() - timedelta(days=1),
        )
    )
    item_manager.create(Item(name="每日阅读", item_type=ItemType.Single, owner=owner))
    item_manager.create(Item(name="每日运动", item_type=ItemType.Single, owner=owner))
    event_manager.add_event_log(owner, "用户完成每日阅读")

    def fake_generate(_owner):
        yield "建议先完成今日任务"

    monkeypatch.setattr(assistant, "generate", fake_generate)
    assert "".join(assistant.next_command(owner)) == "建议先完成今日任务"

    message = db.scalar(sal.select(History).order_by(History.id.desc()).limit(1))
    assert message is not None
    assert message.content == "/next"
    injected = message.system_inject_content
    assert "今日任务" in injected and "【今日待办】" in injected
    assert "逾期任务" in injected and "【逾期任务】" in injected
    assert "【待打卡事项】" in injected and "每日运动" in injected
    assert "推荐下一步" in injected and "建议休息" in injected
    assert checkin_manager.get_pending_checkin_items(owner) == ["每日运动"]


def test_next_omits_overdue_when_empty(monkeypatch):
    db, _, _, _, assistant = make_assistant()

    def fake_generate(_owner):
        yield "可以先休息"

    monkeypatch.setattr(assistant, "generate", fake_generate)
    assert "".join(assistant.next_command(owner)) == "可以先休息"

    message = db.scalar(sal.select(History).order_by(History.id.desc()).limit(1))
    assert message is not None
    assert "【今日待办】" in message.system_inject_content
    assert "【待打卡事项】" in message.system_inject_content
    assert "逾期任务" not in message.system_inject_content
    assert "建议休息" in message.system_inject_content


def test_exercise_command_without_tools_does_not_write_history():
    db, _, _, _, assistant = make_assistant()
    before = db.scalar(sal.select(sal.func.count()).select_from(History))

    output = "".join(assistant.exercise_command("我要去跑步了", owner))

    assert "当前模型不支持" in output
    assert db.scalar(sal.select(sal.func.count()).select_from(History)) == before
