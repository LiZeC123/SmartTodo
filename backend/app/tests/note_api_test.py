from uuid import uuid4

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import db, engine, item_manager
from app.models.base import Base
from app.models.item import Item, ItemType
from app.views.note import note_bp


@pytest.fixture
def note_client() -> FlaskClient:
    Base.metadata.create_all(engine)
    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="note-api-test")
    flask_app.register_blueprint(note_bp)

    @flask_app.teardown_appcontext
    def remove_session(exception=None):
        if exception is None:
            db.commit()
        else:
            db.rollback()
        db.remove()

    client = flask_app.test_client()
    with client.session_transaction() as session:
        session["username"] = f"nt_{uuid4().hex[:12]}"
        session["role"] = ["ROLE_USER"]
    return client


def make_note(owner: str) -> int:
    item = Item(name="版本测试便签", item_type=ItemType.Note, owner=owner)
    item_manager.create(item)
    db.commit()
    return item.id


def test_note_version_rejects_a_stale_device(note_client: FlaskClient):
    with note_client.session_transaction() as session:
        owner = session["username"]
    note_id = make_note(owner)

    initial = note_client.post("/api/note/content", json={"id": note_id}).get_json()
    assert initial["version"] == 1
    assert initial["content"]

    saved_a = note_client.post(
        "/api/note/update",
        json={"id": note_id, "content": "A 的内容", "baseVersion": 1},
    )
    assert saved_a.status_code == 200
    assert saved_a.get_json() == {"success": True, "version": 2}

    # Device B still has version 1 from before A saved.  Its write must be
    # rejected as a whole and must not replace A's content.
    stale = note_client.post(
        "/api/note/update",
        json={"id": note_id, "content": "B 的旧页面内容", "baseVersion": 1},
    )
    assert stale.status_code == 409
    assert stale.get_json()["code"] == "NOTE_VERSION_CONFLICT"
    assert stale.get_json()["message"]
    latest = note_client.post("/api/note/content", json={"id": note_id}).get_json()
    assert latest == {"content": "A 的内容", "version": 2}

    saved_b = note_client.post(
        "/api/note/update",
        json={"id": note_id, "content": "B 刷新后的内容", "baseVersion": 2},
    )
    assert saved_b.status_code == 200
    assert saved_b.get_json()["version"] == 3
    assert note_client.post("/api/note/content", json={"id": note_id}).get_json()["content"] == "B 刷新后的内容"


def test_note_update_requires_valid_version_and_content(note_client: FlaskClient):
    with note_client.session_transaction() as session:
        note_id = make_note(session["username"])

    for payload in (
        {"id": note_id, "content": "内容"},
        {"id": note_id, "content": "内容", "baseVersion": "1"},
        {"id": note_id, "content": "内容", "baseVersion": True},
        {"id": note_id, "content": "内容", "baseVersion": 0},
        {"id": note_id, "content": 123, "baseVersion": 1},
    ):
        response = note_client.post("/api/note/update", json=payload)
        assert response.status_code == 400

    assert note_client.post("/api/note/content", json={"id": note_id}).get_json()["version"] == 1
