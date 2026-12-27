from app.models.item import Item
from app.services.clock_service import ClockService
from app.services.event_log_manager import EventManager
from app.services.item_manager import ItemManager
from app.services.rhythm_manager import RhythmManager
from app.services.tomato_manager import TomatoManager
from app.tests.services.make_db import make_new_db

owner = "user"
START_MS = 1_772_000_000_000


def make_managers():
    db = make_new_db()
    clock = {"now": START_MS}
    event_manager = EventManager(db)
    item_manager = ItemManager(event_manager)
    service = ClockService(db, item_manager, event_manager, time_ms=lambda: clock["now"])
    tomato_manager = TomatoManager(item_manager, service)
    rhythm_manager = RhythmManager(db, event_manager, service)
    return db, clock, item_manager, tomato_manager, rhythm_manager, service


def test_auto_cycle_and_history():
    _, clock, _, _, manager, _ = make_managers()
    state, message = manager.start_session(owner, "看视频")
    assert message == ""
    assert state is not None
    assert state["phase"] == "activity"
    assert state["remainingSeconds"] == 45 * 60

    clock["now"] += 46 * 60 * 1000
    state = manager.get_current(owner)
    assert state is not None
    assert state["phase"] == "rest"
    assert state["round"] == 1
    assert state["remainingSeconds"] == 9 * 60

    clock["now"] += 64 * 60 * 1000
    assert manager.get_current(owner) is None
    history = manager.get_history(owner)
    assert len(history) == 1
    assert history[0]["endReason"] == "completed"
    assert history[0]["completedRounds"] == 2
    assert history[0]["activitySeconds"] == 90 * 60
    assert history[0]["restSeconds"] == 20 * 60


def test_stop_and_recent_names():
    _, clock, _, _, manager, _ = make_managers()
    for name in ["看视频", "读论文", "看视频"]:
        assert manager.start_session(owner, name, 1, 1, 1)[0] is not None
        clock["now"] += 60 * 1000
        assert manager.stop_session(owner)
        clock["now"] += 60 * 1000

    assert manager.get_recent_names(owner, limit=8) == ["看视频", "读论文"]
    assert manager.get_history(owner)[0]["endReason"] == "stopped"


def test_tomato_and_rhythm_are_mutually_exclusive():
    _, _, item_manager, tomato_manager, rhythm_manager, _ = make_managers()
    item = Item(name="测试任务", owner=owner)
    item_manager.create(item)

    assert rhythm_manager.start_session(owner, "看视频", 1, 1, 1)[0] is not None
    _, message = tomato_manager.start_task(item.id, owner)
    assert "节律时钟" in message

    assert rhythm_manager.stop_session(owner)
    status, message = tomato_manager.start_task(item.id, owner)
    assert status is not None and message == ""
    state, message = rhythm_manager.start_session(owner, "读论文", 1, 1, 1)
    assert state is None and "番茄钟" in message
