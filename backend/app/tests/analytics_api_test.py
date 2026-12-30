from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.views.analytics import analytics_bp


@pytest.fixture
def analytics_client() -> FlaskClient:
    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="analytics-api-test")
    flask_app.register_blueprint(analytics_bp)
    client = flask_app.test_client()
    with client.session_transaction() as session:
        session["username"] = f"an_{uuid4().hex[:12]}"
        session["role"] = ["ROLE_USER"]
    return client


def test_analytics_overview_contract_and_range_validation(analytics_client: FlaskClient):
    response = analytics_client.get("/api/analytics/overview")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["range"]["days"] == 7
    assert payload["range"]["timezone"] == "Asia/Shanghai"
    assert set(payload["sources"]) == {"tomato", "rhythm", "exercise"}
    assert len(payload["sources"]["tomato"]["trend"]) == 7
    assert payload["sources"]["tomato"]["summary"] == {
        "completedCount": 0,
        "focusSeconds": 0,
    }

    assert analytics_client.get("/api/analytics/overview?days=30").get_json()["range"]["days"] == 30
    assert analytics_client.get("/api/analytics/overview?days=14").status_code == 400
    assert analytics_client.get("/api/analytics/overview?days=bad").status_code == 400


def test_analytics_requires_login():
    flask_app = Flask(__name__)
    flask_app.register_blueprint(analytics_bp)
    assert flask_app.test_client().get("/api/analytics/overview").status_code == 401
