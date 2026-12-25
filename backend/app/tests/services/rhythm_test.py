from datetime import datetime, timedelta

import app.services.rhythm_manager as rhythm_module
from app.models.item import Item
from app.services.clock_coordinator import ClockCoordinator
from app.services.event_log_manager import EventManager
from app.services.item_manager import ItemManager
from app.services.rhythm_manager import RhythmManager
from app.services.tomato_manager import TomatoManager
from app.tests.services.make_db import make_new_db

owner = "user"
START = datetime(2026, 3, 1, 9, 0, 0)


def make_managers():
    db = make_new_db()
    event_manager = EventManager(db)
    item_manager = ItemManager(event_manager)
    tomato_manager = TomatoManager(item_manager)
    rhythm_manager = RhythmManager(db, event_manager)
    coordinator = ClockCoordinator(tomato_manager, rhythm_manager)
    return db, item_manager, tomato_manager, rhythm_manager, coordinator


def test_auto_cycle_and_history(monkeypatch):
    _, _, _, manager, _ = make_managers()
    clock = {"now": START}
    monkeypatch.setattr(rhythm_module, "now", lambda: clock["now"])

    state, message = manager.start_session(owner, "看视频")
    assert message == ""
    assert state is not None
    assert state["phase"] == "activity"
    assert state["remainingSeconds"] == 45 * 60

    clock["now"] += timedelta(minutes=46)
    state = manager.get_current(owner)
    assert state is not None
    assert state["phase"] == "rest"
    assert state["round"] == 1
    assert state["remainingSeconds"] == 9 * 60

    clock["now"] += timedelta(minutes=64)
    assert manager.get_current(owner) is None
    history = manager.get_history(owner)
    assert len(history) == 1
    assert history[0]["endReason"] == "completed"
    assert history[0]["completedRounds"] == 2
    assert history[0]["activitySeconds"] == 90 * 60
    assert history[0]["restSeconds"] == 20 * 60


def test_stop_and_recent_names(monkeypatch):
    _, _, _, manager, _ = make_managers()
    clock = {"now": START}
    monkeypatch.setattr(rhythm_module, "now", lambda: clock["now"])

    for name in ["看视频", "读论文", "看视频"]:
        assert manager.start_session(owner, name, 1, 1, 1)[0] is not None
        clock["now"] += timedelta(minutes=1)
        assert manager.stop_session(owner)
        clock["now"] += timedelta(minutes=1)

    assert manager.get_recent_names(owner, limit=8) == ["看视频", "读论文"]
    assert manager.get_history(owner)[0]["endReason"] == "stopped"


def test_tomato_and_rhythm_are_mutually_exclusive(monkeypatch):
    _, item_manager, tomato_manager, rhythm_manager, coordinator = make_managers()
    monkeypatch.setattr(rhythm_module, "now", lambda: START)
    item = Item(name="测试任务", owner=owner)
    item_manager.create(item)

    assert coordinator.start_rhythm_session(owner, "看视频", 1, 1, 1)[0] is not None
    _, message = coordinator.start_tomato_task(item.id, owner)
    assert "节律时钟" in message

    assert rhythm_manager.stop_session(owner)
    status, message = coordinator.start_tomato_task(item.id, owner)
    assert status is not None and message == ""
    state, message = coordinator.start_rhythm_session(owner, "读论文", 1, 1, 1)
    assert state is None and "番茄钟" in message
