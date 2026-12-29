from datetime import datetime

import requests
import sqlalchemy as sal

from app.models.event import EventLog
from app.services.event_log_manager import EventManager
from app.services.weather_manager import (
    WEATHER_API_KEY,
    WEATHER_CITY_KEY,
    WEATHER_ENABLED_KEY,
    WeatherManager,
)
from app.tests.services.make_db import make_new_db

OWNER = "weather-user"
TODAY = datetime(2026, 12, 29, 8, 0, 0)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def make_payload(casts=None, city="北京市", adcode="110101"):
    if casts is None:
        casts = [
            {
                "date": "2026-12-29",
                "week": "2",
                "dayweather": "晴",
                "nightweather": "多云",
                "daytemp": "5",
                "nighttemp": "-2",
                "daywind": "北",
                "nightwind": "北",
                "daypower": "≤3",
                "nightpower": "≤3",
            },
            {
                "date": "2026-12-30",
                "week": "3",
                "dayweather": "雨",
                "nightweather": "雨",
                "daytemp": "4",
                "nighttemp": "0",
                "daywind": "东",
                "nightwind": "东",
                "daypower": "1-2",
                "nightpower": "1-2",
            },
        ]
    return {
        "status": "1",
        "count": "1",
        "info": "OK",
        "infocode": "10000",
        "forecasts": [
            {
                "province": "北京市",
                "city": city,
                "adcode": adcode,
                "reporttime": "2026-12-29 08:00:00",
                "casts": casts,
            }
        ],
    }


def make_manager(db, http_get):
    events = EventManager(db)
    return WeatherManager(db, events, http_get=http_get, now=lambda: TODAY), events


def test_settings_are_per_user_and_key_is_write_only():
    db = make_new_db()
    manager, _ = make_manager(db, lambda *args, **kwargs: FakeResponse(make_payload()))

    view, message = manager.save_setting(
        OWNER, enabled=True, city_code="110101", api_key="secret-amap-key"
    )
    assert message == ""
    assert view is not None
    assert view == {"enabled": True, "cityCode": "110101", "hasApiKey": True}
    assert "apiKey" not in view
    assert "secret-amap-key" not in repr(view)
    assert manager.setting_manager.get_value(OWNER, WEATHER_API_KEY) == "secret-amap-key"
    assert manager.setting_manager.get_value(OWNER, WEATHER_ENABLED_KEY) == "1"
    assert manager.setting_manager.get_value(OWNER, WEATHER_CITY_KEY) == "110101"

    # Empty/omitted apiKey keeps the existing write-only key.
    view, message = manager.save_setting(OWNER, enabled=False, city_code="310101", api_key=None)
    assert view is not None
    assert message == "" and view["cityCode"] == "310101"
    assert manager.setting_manager.get_value(OWNER, WEATHER_API_KEY) == "secret-amap-key"

    assert manager.save_setting(OWNER, enabled=False, city_code="1101", api_key=None)[0] is None
    assert manager.save_setting("other", enabled=True, city_code="110101", api_key=None)[0] is None

    view = manager.clear_setting(OWNER)
    assert view == {"enabled": False, "cityCode": "", "hasApiKey": False}
    assert manager.get_setting_values(OWNER) == {}


def test_daily_task_writes_one_weather_event_per_enabled_user():
    db = make_new_db()
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append((url, params, timeout))
        return FakeResponse(make_payload())

    manager, events = make_manager(db, fake_get)
    manager.save_setting("user-a", enabled=True, city_code="110101", api_key="key-a")
    manager.save_setting("user-b", enabled=True, city_code="110101", api_key="key-b")
    manager.save_setting("user-c", enabled=False, city_code="110101", api_key="key-c")
    db.flush()

    manager.write_daily_weather()

    rows = db.scalars(sal.select(EventLog).order_by(EventLog.owner)).all()
    assert [row.owner for row in rows] == ["user-a", "user-b"]
    assert all("今日天气（高德，北京市，12月29日）" in row.msg for row in rows)
    assert "白天晴，夜间多云" in rows[0].msg
    assert "5℃" in rows[0].msg and "-2℃" in rows[0].msg
    assert len(calls) == 2
    assert all(params["key"] in {"key-a", "key-b"} for _, params, _ in calls)
    assert all(params["city"] == "110101" for _, params, _ in calls)
    assert all(params["extensions"] == "all" for _, params, _ in calls)
    assert all(params["output"] == "JSON" for _, params, _ in calls)


def test_today_cast_is_selected_by_date_not_by_position():
    db = make_new_db()
    casts = make_payload()["forecasts"][0]["casts"]
    casts = [casts[1], casts[0]]
    manager, _ = make_manager(
        db, lambda *args, **kwargs: FakeResponse(make_payload(casts=casts))
    )
    report = manager.fetch_report("key", "110101")
    assert report.date == "2026-12-29"
    assert report.day_weather == "晴"
    assert report.night_weather == "多云"


def test_bad_weather_response_does_not_write_event_or_raise():
    db = make_new_db()

    def fake_get(*args, **kwargs):
        return FakeResponse({"status": "0", "info": "INVALID_USER_KEY", "infocode": "10001"})

    manager, _ = make_manager(db, fake_get)
    manager.save_setting(OWNER, enabled=True, city_code="110101", api_key="bad")
    db.flush()

    manager.write_daily_weather()

    assert db.scalar(sal.select(sal.func.count(EventLog.id))) == 0


def test_network_error_does_not_leak_key_or_write_event():
    db = make_new_db()

    def fake_get(url, params=None, timeout=None):
        raise requests.RequestException(f"failed {url}?key={(params or {})['key']}")

    manager, _ = make_manager(db, fake_get)
    manager.save_setting(OWNER, enabled=True, city_code="110101", api_key="secret-key")
    db.flush()

    manager.write_daily_weather()

    assert db.scalar(sal.select(sal.func.count(EventLog.id))) == 0
    assert "secret-key" not in manager.debug_weather(OWNER)
    assert "天气调试失败" in manager.debug_weather(OWNER)


def test_debug_weather_returns_data_without_writing_event_log():
    db = make_new_db()
    manager, _ = make_manager(
        db, lambda *args, **kwargs: FakeResponse(make_payload())
    )
    manager.save_setting(OWNER, enabled=True, city_code="110101", api_key="debug-key")
    db.flush()

    text = manager.debug_weather(OWNER)

    assert "天气调试成功" in text
    assert "今日天气（高德，北京市，12月29日）" in text
    assert "debug-key" not in text
    assert "高德原始返回" in text
    assert db.scalar(sal.select(sal.func.count(EventLog.id))) == 0
    assert manager.setting_manager.get_value(OWNER, WEATHER_API_KEY) == "debug-key"
    assert len(manager.get_setting_values(OWNER)) == 3


def test_debug_weather_reports_missing_configuration():
    db = make_new_db()
    manager, _ = make_manager(db, lambda *args, **kwargs: FakeResponse(make_payload()))
    assert "请先在设置页" in manager.debug_weather(OWNER)
