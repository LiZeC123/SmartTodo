from datetime import datetime
from uuid import uuid4

import pytest
import sqlalchemy as sal
from flask import Flask
from flask.testing import FlaskClient

import app.views.llm as llm_view
import app.views.settings as settings_view
from app.models.assistant import History
from app.services.event_log_manager import EventManager
from app.services.weather_manager import WEATHER_API_KEY, WeatherManager
from app.tests.services.make_db import make_new_db
from app.tests.services.weather_test import FakeResponse, make_payload
from app.views.llm import llm_bp
from app.views.settings import settings_bp


@pytest.fixture
def weather_client(monkeypatch) -> tuple[FlaskClient, str, WeatherManager]:
    test_db = make_new_db()
    manager = WeatherManager(
        test_db,
        EventManager(test_db),
        http_get=lambda *args, **kwargs: FakeResponse(make_payload()),
        now=lambda: datetime(2026, 12, 29, 8, 0, 0),
    )
    monkeypatch.setattr(settings_view, "weather_manager", manager)
    monkeypatch.setattr(llm_view, "weather_manager", manager)

    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="weather-api-test")
    flask_app.register_blueprint(settings_bp)
    flask_app.register_blueprint(llm_bp)

    @flask_app.teardown_appcontext
    def remove_session(exception=None):
        if exception is None:
            test_db.commit()
        else:
            test_db.rollback()
        test_db.remove()

    owner = f"wx_{uuid4().hex[:12]}"
    client = flask_app.test_client()
    with client.session_transaction() as session:
        session["username"] = owner
        session["role"] = ["ROLE_USER"]
    return client, owner, manager


def test_weather_settings_api_is_write_only(weather_client):
    client, owner, manager = weather_client

    data = client.get("/api/settings/weather").get_json()
    assert data == {"success": True, "enabled": False, "cityCode": "", "hasApiKey": False}

    saved = client.put(
        "/api/settings/weather",
        json={"enabled": True, "cityCode": "110101", "apiKey": "secret-weather-key"},
    )
    assert saved.status_code == 200
    body = saved.get_data(as_text=True)
    data = saved.get_json()
    assert data["success"] is True and data["hasApiKey"] is True
    assert "secret-weather-key" not in body
    assert "apiKey" not in data
    assert manager.setting_manager.get_value(owner, WEATHER_API_KEY) == "secret-weather-key"

    # Omitting apiKey must not erase the existing key.
    updated = client.put(
        "/api/settings/weather",
        json={"enabled": True, "cityCode": "310101"},
    ).get_json()
    assert updated["success"] is True and updated["hasApiKey"] is True
    assert manager.setting_manager.get_value(owner, WEATHER_API_KEY) == "secret-weather-key"

    bad = client.put(
        "/api/settings/weather",
        json={"enabled": True, "cityCode": "3101"},
    )
    assert bad.status_code == 400
    assert bad.get_json()["success"] is False

    cleared = client.delete("/api/settings/weather").get_json()
    assert cleared == {"success": True, "enabled": False, "cityCode": "", "hasApiKey": False}
    assert manager.get_setting_values(owner) == {}


def test_debug_weather_command_does_not_write_history(weather_client, monkeypatch):
    client, owner, manager = weather_client
    monkeypatch.setattr(manager, "debug_weather", lambda owner: "DEBUG WEATHER RESULT")

    before = manager.db.scalar(sal.select(sal.func.count(History.id)).where(History.owner == owner))
    response = client.post("/api/stream/assistant/chat", json={"prompt": "/debug_weather"})
    assert response.status_code == 200
    assert "DEBUG WEATHER RESULT" in response.get_data(as_text=True)
    after = manager.db.scalar(sal.select(sal.func.count(History.id)).where(History.owner == owner))
    assert after == before
