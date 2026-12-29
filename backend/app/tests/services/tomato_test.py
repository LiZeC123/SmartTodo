from datetime import timedelta

from app.models.item import Item, ItemType, TomatoType
from app.services.event_log_manager import EventManager
from app.services.item_manager import ItemManager
from app.services.tomato_manager import TomatoManager, TomatoRecordManager
from app.tests.services.make_db import make_new_db
from app.tools.time import now

db = make_new_db()
event_manager = EventManager(db)
item_manager = ItemManager(event_manager)
tomato_manager = TomatoManager(item_manager)
record_manager = TomatoRecordManager(tomato_manager)

owner = "user"
fake_owner = "fake"


def make_base_item(name, expected_tomato=1):
    return Item(
        name=name,
        item_type=ItemType.Single,
        tomato_type=TomatoType.Today,
        expected_tomato=expected_tomato,
        owner=owner,
    )


def test_start_and_query():
    item = make_base_item(name="Test")
    item_manager.create(item)
    assert tomato_manager.get_task(owner) is None
    tomato_manager.start_task(item.id, owner)
    assert tomato_manager.has_task(owner)
    task = tomato_manager.get_task(owner)
    assert task is not None
    assert task["itemId"] == item.id
    assert tomato_manager.finish_task(item.id, owner)


def test_finish():
    item = make_base_item(name="Test")
    item_manager.create(item)
    tomato_manager.start_task(item.id, owner)
    assert not tomato_manager.finish_task(item.id, fake_owner)
    assert not tomato_manager.finish_task(item.id + 2, owner)
    assert tomato_manager.finish_task(item.id, owner)
    assert not tomato_manager.finish_task(item.id, owner)


def test_clean():
    item = make_base_item(name="Test")
    item_manager.create(item)
    tomato_manager.start_task(item.id, owner)
    assert not tomato_manager.clear_task(item.id, reason="测试", owner=fake_owner)
    assert not tomato_manager.clear_task(item.id + 2, reason="测试", owner=owner)
    assert tomato_manager.clear_task(item.id, reason="测试", owner=owner)
    assert not tomato_manager.clear_task(item.id, reason="测试", owner=owner)


def test_start_twice():
    items = [make_base_item(name=f"Test-{i}") for i in range(2)]
    assert item_manager.create(items[0])
    assert item_manager.create(items[1])
    _, message = tomato_manager.start_task(items[0].id, owner)
    assert message == ""
    _, message = tomato_manager.start_task(items[1].id, owner)
    assert message == "启动失败: 当前存在正在执行的番茄钟"
    assert tomato_manager.finish_task(items[0].id, owner)
    _, message = tomato_manager.start_task(items[0].id, owner)
    assert message != ""


def test_add_tomato_record():
    finished = now()
    started = finished - timedelta(minutes=30)
    record, message = tomato_manager.record_tomato_session(
        owner, "测试手动添加任务", started, finished
    )
    assert message == ""
    assert record is not None
    assert record.title == "测试手动添加任务"
    assert record.planned_seconds == 30 * 60


def test_tomato_record_base():
    item_a = make_base_item(name="ItemA")
    item_manager.create(item_a)
    item_b = make_base_item(name="ItemB")
    item_b.parent = item_a.id
    item_b.used_tomato = 1
    item_manager.create(item_b)
    assert record_manager.get_time_line_summary(owner)
    assert record_manager.get_long_term_stat(owner)
    # 没有活动番茄钟时不注入任何番茄钟状态文本。
    assert record_manager.get_tomato_state(owner) == ""
