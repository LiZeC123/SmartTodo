from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import clock_service, db, engine
from app.models.base import Base
from app.views.clock import clock_bp
from app.views.item import item_bp


@pytest.fixture
def clock_client() -> FlaskClient:
    Base.metadata.create_all(engine)
    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="clock-api-test")
    flask_app.register_blueprint(clock_bp)
    flask_app.register_blueprint(item_bp)

    @flask_app.teardown_appcontext
    def remove_session(exception=None):
        if exception is None:
            db.commit()
        else:
            db.rollback()
        db.remove()

    owner = f"ck_{uuid4().hex[:12]}"
    client = flask_app.test_client()
    with client.session_transaction() as session:
        session["username"] = owner
        session["role"] = ["ROLE_USER"]
    return client


def test_clock_api_start_sync_finish_and_conflict(clock_client: FlaskClient, monkeypatch):
    now = {"value": 1_800_000_000_000}
    monkeypatch.setattr(clock_service, "time_ms", lambda: now["value"])

    response = clock_client.post("/api/clocks/current", json={})
    assert response.status_code == 405
    assert clock_client.get("/api/clocks/current").get_json()["active"] is None

    response = clock_client.post(
        "/api/item/create",
        json={"name": "API 番茄任务", "itemType": "single", "priority": "p0", "tomato_count": 2},
    )
    assert response.status_code == 200
    tasks = clock_client.post("/api/item/getAll", json={}).get_json()
    item_id = tasks["todayTask"][0]["id"]

    response = clock_client.post("/api/clocks/tomato/start", json={"id": item_id})
    payload = response.get_json()
    assert payload["success"] is True
    active = payload["snapshot"]["active"]
    assert active["kind"] == "tomato"
    assert active["phase"] == "focus"
    clock_id = active["id"]

    # Starting another clock while one is active is a business failure, not a
    # second active row.
    conflict = clock_client.post(
        "/api/clocks/rhythm/start",
        json={"title": "冲突", "activityMinutes": 1, "restMinutes": 1, "rounds": 1},
    ).get_json()
    assert conflict["success"] is False
    assert "番茄钟" in conflict["message"]
    assert clock_client.get("/api/clocks/current").get_json()["active"]["id"] == clock_id

    now["value"] += 3 * 60 * 1000
    active_now = clock_client.get("/api/clocks/current").get_json()["active"]
    assert 0 < active_now["remainingMs"] < 25 * 60 * 1000

    response = clock_client.post("/api/clocks/tomato/finish", json={"clockId": clock_id})
    payload = response.get_json()
    assert payload["success"] is True
    assert payload["snapshot"]["active"] is None
    # Replaying a stale action cannot affect a later clock.
    replay = clock_client.post("/api/clocks/tomato/finish", json={"clockId": clock_id}).get_json()
    assert replay["success"] is False


def test_rhythm_api_validation_and_stop(clock_client: FlaskClient, monkeypatch):
    now = {"value": 1_800_000_000_000}
    monkeypatch.setattr(clock_service, "time_ms", lambda: now["value"])

    invalid = clock_client.post(
        "/api/clocks/rhythm/start",
        json={"title": "", "activityMinutes": 1, "restMinutes": 1, "rounds": 1},
    ).get_json()
    assert invalid["success"] is False
    assert "活动名称" in invalid["message"]

    payload = clock_client.post(
        "/api/clocks/rhythm/start",
        json={"title": " 读论文 ", "activityMinutes": 2, "restMinutes": 1, "rounds": 1},
    ).get_json()
    assert payload["success"] is True
    active = payload["snapshot"]["active"]
    assert active["title"] == "读论文"
    assert active["phase"] == "focus"

    now["value"] += 2 * 60 * 1000
    current = clock_client.get("/api/clocks/current").get_json()["active"]
    assert current["phase"] == "rest"
    stopped = clock_client.post("/api/clocks/rhythm/stop", json={"clockId": active["id"]}).get_json()
    assert stopped["success"] is True
    assert stopped["snapshot"]["active"] is None
