from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient

import app.services.exercise_manager as exercise_module
from app import clock_service, db, engine, exercise_manager
from app.models.base import Base
from app.views.clock import clock_bp
from app.views.exercise import exercise_bp


@pytest.fixture
def exercise_app() -> Flask:
    Base.metadata.create_all(engine)
    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="exercise-api-test")
    flask_app.register_blueprint(exercise_bp)
    flask_app.register_blueprint(clock_bp)

    @flask_app.teardown_appcontext
    def remove_session(exception=None):
        if exception is None:
            db.commit()
        else:
            db.rollback()
        db.remove()

    return flask_app


@pytest.fixture
def owner() -> str:
    return f"ex_{uuid4().hex[:12]}"


@pytest.fixture
def client(exercise_app: Flask, owner: str) -> FlaskClient:
    test_client = exercise_app.test_client()
    with test_client.session_transaction() as session:
        session["username"] = owner
        session["role"] = ["ROLE_USER"]
    return test_client


def login(client: FlaskClient, username: str) -> None:
    with client.session_transaction() as session:
        session["username"] = username
        session["role"] = ["ROLE_USER"]


def test_start_state_and_finish_flow(monkeypatch, client: FlaskClient):
    clock = {"now": datetime(2026, 1, 2, 9, 0, 0)}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])
    monkeypatch.setattr(clock_service, "time_ms", lambda: int(clock["now"].timestamp() * 1000))

    response = client.get("/api/exercise/state")
    assert response.status_code == 200
    assert response.get_json() == {"recentActivities": []}

    response = client.post("/api/exercise/start", json={"activity": " 跑步  训练 "})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["success"] is True
    active = payload["snapshot"]["active"]
    assert active["kind"] == "exercise"
    assert active["title"] == "跑步 训练"
    assert active["elapsedMs"] == 0
    assert payload["state"]["recentActivities"] == ["跑步 训练"]

    current = client.get("/api/clocks/current").get_json()
    assert current["active"]["kind"] == "exercise"
    assert current["active"]["mode"] == "countup"
    assert current["active"]["exerciseRecordId"] == active["exerciseRecordId"]
    assert current["active"]["title"] == "跑步 训练"

    response = client.post("/api/exercise/start", json={"activity": "游泳"})
    assert response.status_code == 409
    conflict = response.get_json()
    assert conflict["success"] is False
    assert "已有进行中的运动[跑步 训练]" in conflict["message"]
    assert conflict["snapshot"]["active"]["kind"] == "exercise"

    clock["now"] += timedelta(minutes=30)
    current = client.get("/api/clocks/current").get_json()
    assert current["active"]["exerciseRecordId"] == active["exerciseRecordId"]
    assert current["active"]["elapsedMs"] == 30 * 60 * 1000

    response = client.post(f"/api/exercise/records/{active['exerciseRecordId']}/finish")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["success"] is True
    assert payload["state"]["recentActivities"] == ["跑步 训练"]
    assert payload["snapshot"]["active"] is None
    assert client.get("/api/clocks/current").get_json()["active"] is None

    response = client.get("/api/exercise/records")
    assert response.status_code == 200
    page = response.get_json()
    assert page["totalCount"] == 1
    assert page["records"][0]["activity"] == "跑步 训练"
    assert page["records"][0]["durationSeconds"] == 30 * 60
    assert page["records"][0]["durationMinutes"] == 30.0


def test_finish_requires_own_active_record(client: FlaskClient, owner: str):
    response = client.post("/api/exercise/start", json={"activity": "跑步"})
    record_id = response.get_json()["snapshot"]["active"]["exerciseRecordId"]

    login(client, f"ex_{uuid4().hex[:12]}")
    response = client.post(f"/api/exercise/records/{record_id}/finish")
    assert response.status_code == 404
    assert client.get("/api/clocks/current").get_json()["active"] is None

    login(client, owner)
    assert client.get("/api/clocks/current").get_json()["active"]["exerciseRecordId"] == record_id
    assert client.post(f"/api/exercise/records/{record_id}/finish").status_code == 200
    assert client.post(f"/api/exercise/records/{record_id}/finish").status_code == 409
    assert client.post("/api/exercise/records/999999999/finish").status_code == 404


def test_records_and_recent_types_are_shared_with_assistant(
    monkeypatch,
    client: FlaskClient,
    owner: str,
):
    clock = {"now": datetime(2026, 1, 2, 9, 0, 0)}
    monkeypatch.setattr(exercise_module, "now", lambda: clock["now"])
    monkeypatch.setattr(exercise_module, "today_begin", lambda: datetime(2026, 1, 2, 0, 0, 0))

    for activity in ["散步", "跑步", "散步"]:
        record, message = exercise_manager.record_exercise(owner, activity, duration_minutes=10)
        assert record is not None
        assert message == ""
        clock["now"] += timedelta(minutes=20)
    db.commit()

    other_owner = f"ex_{uuid4().hex[:12]}"
    exercise_manager.record_exercise(other_owner, "骑行", duration_minutes=10)
    db.commit()

    response = client.post("/api/exercise/start", json={"activity": "游泳"})
    assert response.status_code == 200
    start_payload = response.get_json()
    state = start_payload["state"]
    record_id = start_payload["snapshot"]["active"]["exerciseRecordId"]
    assert state["recentActivities"] == ["游泳", "散步", "跑步"]
    assert "骑行" not in state["recentActivities"]

    response = client.get("/api/exercise/records?offset=0&limit=2")
    page = response.get_json()
    assert page["totalCount"] == 3
    assert [record["activity"] for record in page["records"]] == ["散步", "跑步"]
    assert all(record["status"] == "completed" for record in page["records"])

    response = client.get("/api/exercise/records?offset=2&limit=2")
    assert [record["activity"] for record in response.get_json()["records"]] == ["散步"]
    assert client.get("/api/exercise/records?offset=0&limit=51").status_code == 400
    assert client.get("/api/exercise/records?offset=-1").status_code == 400
    assert client.get("/api/exercise/records?offset=bad").status_code == 400

    clock["now"] += timedelta(minutes=20)
    assert client.post(f"/api/exercise/records/{record_id}/finish").status_code == 200
    assistant_result, message = exercise_manager.query_exercise(owner)
    assert message == ""
    assert assistant_result is not None
    assert assistant_result["records"][0]["activity"] == "游泳"
    assert assistant_result["totalCount"] == 4


def test_exercise_api_requires_login_and_validates_start(exercise_app: Flask, client: FlaskClient):
    response = exercise_app.test_client().get("/api/exercise/state")
    assert response.status_code == 401

    assert client.post("/api/exercise/start", json={}).status_code == 400
    assert client.post("/api/exercise/start", json={"activity": "   "}).status_code == 400
    assert client.post("/api/exercise/start", json={"activity": "跑" * 81}).status_code == 400
    assert client.get("/api/exercise/state").get_json() == {"recentActivities": []}
    assert client.get("/api/clocks/current").get_json()["active"] is None


def test_exercise_start_conflict_with_rhythm_returns_current_snapshot(client: FlaskClient):
    rhythm = client.post(
        "/api/clocks/rhythm/start",
        json={"title": "阅读", "activityMinutes": 5, "restMinutes": 1, "rounds": 1},
    )
    assert rhythm.status_code == 200
    assert rhythm.get_json()["success"] is True

    response = client.post("/api/exercise/start", json={"activity": "跑步"})
    assert response.status_code == 409
    assert response.get_json()["success"] is False
    assert response.get_json()["snapshot"]["active"]["kind"] == "rhythm"
