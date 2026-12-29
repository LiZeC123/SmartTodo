from app.services.user_setting_manager import UserSettingManager
from app.tests.services.make_db import make_new_db


def test_user_setting_manager_is_generic_key_value_storage():
    db = make_new_db()
    manager = UserSettingManager(db)

    manager.set_values("user-a", {"feature.enabled": "1", "feature.name": "示例"})
    assert manager.get_value("user-a", "feature.enabled") == "1"
    assert manager.get_values("user-a", ["feature.enabled", "missing"]) == {
        "feature.enabled": "1"
    }
    assert manager.get_value("user-a", "missing", "fallback") == "fallback"

    manager.set_values("user-a", {"feature.enabled": "0"})
    assert manager.get_value("user-a", "feature.enabled") == "0"
    assert manager.list_owners("feature.enabled", "0") == ["user-a"]

    manager.set_values("user-b", {"feature.enabled": "0"})
    assert sorted(manager.list_owners("feature.enabled", "0")) == ["user-a", "user-b"]

    manager.delete_values("user-a", ["feature.enabled"])
    assert manager.get_value("user-a", "feature.enabled") is None
    assert manager.get_value("user-a", "feature.name") == "示例"
