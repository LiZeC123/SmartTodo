import gzip
import json
from uuid import uuid4

import pytest
import sqlalchemy as sal
from flask import Flask
from flask.testing import FlaskClient

import app.views.phone_dock as phone_dock_view
from app import db, engine, phone_dock_credential_manager
from app.models.base import Base
from app.models.clock import ClockRun
from app.models.exercise import ExerciseRecord
from app.models.phone_dock import (
    PhoneDockCredential,
    PhoneDockTrack,
    PhoneDockTrackComputedPoint,
    PhoneDockTrackEvent,
    PhoneDockTrackRawPoint,
    PhoneDockUpload,
)
from app.services.phone_dock_tracks import (
    classify_activity,
    format_distance_workload,
    validate_track_document,
)
from app.views.exercise import exercise_bp
from app.views.phone_dock import UPLOAD_PATH, phone_dock_bp

UPLOAD_ID = "34e7c4f8-a33d-4be0-8e4c-2d3c75b3b35e"
START_MS = 1_767_084_800_000


def make_track(
    *,
    distance_m: float = 2020.0,
    active_duration_ms: int = 600_000,
    average_pace: float | None = 297.03,
) -> dict:
    return {
        "format": "phonedock-track",
        "version": 1,
        "exportedAtMs": START_MS + 700_000,
        "coordinateSystem": "WGS84",
        "units": {"distance": "m", "speed": "m/s", "pace": "s/km", "time": "ms"},
        "algorithmVersion": 1,
        "session": {
            "id": 7,
            "startedAtMs": START_MS,
            "endedAtMs": START_MS + 650_000,
            "activeDurationMs": active_duration_ms,
            "distanceM": distance_m,
            "averagePaceSecPerKm": average_pace,
        },
        "events": [
            {
                "timeMs": START_MS,
                "elapsedRealtimeNanos": 1,
                "type": "start",
            },
            {
                "timeMs": START_MS + 300_000,
                "elapsedRealtimeNanos": 300_000_000_001,
                "type": "pause",
            },
            {
                "timeMs": START_MS + 330_000,
                "elapsedRealtimeNanos": 330_000_000_001,
                "type": "resume",
            },
            {
                "timeMs": START_MS + 650_000,
                "elapsedRealtimeNanos": 650_000_000_001,
                "type": "end",
            },
        ],
        "rawPoints": [
            {
                "seq": 0,
                "timeMs": START_MS,
                "receivedAtMs": START_MS + 1,
                "elapsedRealtimeNanos": 1,
                "latitude": 31.0,
                "longitude": 121.0,
                "accuracyM": 5.0,
                "altitudeM": None,
                "verticalAccuracyM": None,
                "speedMps": 2.0,
                "speedAccuracyMps": None,
                "bearingDeg": None,
                "bearingAccuracyDeg": None,
                "provider": "gps",
                "isMock": False,
            },
            {
                "seq": 1,
                "timeMs": START_MS + 60_000,
                "receivedAtMs": START_MS + 60_001,
                "elapsedRealtimeNanos": 60_000_000_001,
                "latitude": 31.001,
                "longitude": 121.001,
                "accuracyM": 6.0,
                "altitudeM": 12.5,
                "verticalAccuracyM": 4.0,
                "speedMps": 2.2,
                "speedAccuracyMps": 0.1,
                "bearingDeg": 45.0,
                "bearingAccuracyDeg": 10.0,
                "provider": "gps",
                "isMock": False,
            },
        ],
        "computedPoints": [
            {
                "rawIndex": 0,
                "accepted": True,
                "rejection": None,
                "segment": 0,
                "latitude": 31.0,
                "longitude": 121.0,
                "cumulativeDistanceM": 0.0,
                "smoothedSpeedMps": 2.0,
                "paceSecPerKm": 500.0,
                "state": "moving",
            },
            {
                "rawIndex": 1,
                "accepted": True,
                "rejection": None,
                "segment": 0,
                "latitude": 31.001,
                "longitude": 121.001,
                "cumulativeDistanceM": 100.0,
                "smoothedSpeedMps": 2.2,
                "paceSecPerKm": 454.0,
                "state": "moving",
            },
        ],
    }


def envelope(data: dict | None = None, *, revision: int = 1, upload_id: str = UPLOAD_ID) -> dict:
    return {
        "protocol": 1,
        "kind": "track",
        "id": upload_id,
        "revision": revision,
        "data": data if data is not None else make_track(),
    }


def upload(
    client: FlaskClient,
    token: str,
    payload: dict,
    *,
    encoding: str | None = "gzip",
):
    body = json.dumps(payload).encode("utf-8")
    headers = {"Authorization": f"Bearer {token}"}
    if encoding == "gzip":
        body = gzip.compress(body)
        headers["Content-Encoding"] = "gzip"
    elif encoding is not None:
        headers["Content-Encoding"] = encoding
    headers["Content-Type"] = "application/json"
    return client.post(UPLOAD_PATH, data=body, headers=headers)


@pytest.fixture
def phone_dock_client() -> FlaskClient:
    Base.metadata.create_all(engine)
    flask_app = Flask(__name__)
    flask_app.config.update(TESTING=True, SECRET_KEY="phone-dock-api-test")
    flask_app.register_blueprint(phone_dock_bp)
    flask_app.register_blueprint(exercise_bp)

    @flask_app.teardown_appcontext
    def remove_session(exception=None):
        if exception is None:
            db.commit()
        else:
            db.rollback()
        db.remove()

    client = flask_app.test_client()
    with client.session_transaction() as session:
        session["username"] = f"pd_{uuid4().hex[:12]}"
        session["role"] = ["ROLE_USER"]
    return client


def owner_of(client: FlaskClient) -> str:
    with client.session_transaction() as session:
        return session["username"]


def issue_key(client: FlaskClient) -> str:
    response = client.post("/api/settings/phonedock/sk")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["hasActive"] is True
    assert response.headers["Cache-Control"] == "no-store"
    value = payload["sk"]
    assert value.startswith("stsk_")
    return value


def test_key_is_shown_once_and_rotation_revokes_previous(
    phone_dock_client: FlaskClient,
):
    first = issue_key(phone_dock_client)
    owner = owner_of(phone_dock_client)
    assert phone_dock_client.get("/api/settings/phonedock").get_json()["hasActive"] is True
    assert first not in phone_dock_client.get("/api/settings/phonedock").get_data(as_text=True)
    credentials = db.execute(sal.select(PhoneDockCredential).where(PhoneDockCredential.owner == owner)).scalars().all()
    assert len(credentials) == 1
    assert credentials[0].token_hash != first
    assert len(credentials[0].token_hash) == 64

    second = issue_key(phone_dock_client)
    assert second != first
    credentials = (
        db.execute(
            sal.select(PhoneDockCredential).where(PhoneDockCredential.owner == owner).order_by(PhoneDockCredential.id)
        )
        .scalars()
        .all()
    )
    assert len(credentials) == 2
    assert sum(item.revoked_at_ms is None for item in credentials) == 1
    assert phone_dock_credential_manager.authenticate(first) is None
    assert phone_dock_credential_manager.authenticate(second) is not None

    assert upload(phone_dock_client, first, envelope()).status_code == 401
    assert upload(phone_dock_client, second, envelope()).status_code == 200

    revoked = phone_dock_client.delete("/api/settings/phonedock/sk")
    assert revoked.status_code == 200
    assert revoked.get_json()["hasActive"] is False
    assert phone_dock_client.get("/api/settings/phonedock").get_json()["hasActive"] is False
    assert upload(phone_dock_client, second, envelope()).status_code == 401


def test_upload_creates_exercise_and_full_detail_and_is_idempotent(
    phone_dock_client: FlaskClient,
):
    token = issue_key(phone_dock_client)
    owner = owner_of(phone_dock_client)
    response = upload(phone_dock_client, token, envelope())
    assert response.status_code == 200
    assert response.get_json() == {"status": "accepted", "id": UPLOAD_ID, "revision": 1}

    records = phone_dock_client.get("/api/exercise/records").get_json()
    assert records["totalCount"] == 1
    record = records["records"][0]
    assert record["activity"] == "跑步"
    assert record["durationSeconds"] == 600
    assert record["workload"] == "2.02km"
    assert record["hasTrack"] is True
    assert record["trackDetailsAvailable"] is True
    assert record["trackId"] is not None
    assert db.scalar(sal.select(sal.func.count(ClockRun.id)).where(ClockRun.owner == owner)) == 0

    track = db.scalar(sal.select(PhoneDockTrack).where(PhoneDockTrack.exercise_record_id == record["id"]))
    assert track is not None
    assert track.raw_point_count == 2
    assert track.computed_point_count == 2
    assert track.event_count == 4
    upload_row = db.get(PhoneDockUpload, track.upload_id)
    assert upload_row is not None
    upload_row_id = upload_row.id
    assert upload_row.raw_json is not None
    assert (
        len(db.scalars(sal.select(PhoneDockTrackRawPoint).where(PhoneDockTrackRawPoint.track_id == track.id)).all())
        == 2
    )
    assert (
        len(
            db.scalars(
                sal.select(PhoneDockTrackComputedPoint).where(PhoneDockTrackComputedPoint.track_id == track.id)
            ).all()
        )
        == 2
    )
    assert len(db.scalars(sal.select(PhoneDockTrackEvent).where(PhoneDockTrackEvent.track_id == track.id)).all()) == 4
    detail = phone_dock_client.get(f"/api/exercise/records/{record['id']}/track")
    assert detail.status_code == 200
    assert detail.get_json()["track"]["hasDetails"] is True
    assert detail.get_json()["track"]["shapeSegments"]

    # A changed export timestamp still represents the same upload identity.
    changed = envelope(make_track() | {"exportedAtMs": START_MS + 800_000})
    duplicate = upload(phone_dock_client, token, changed)
    assert duplicate.status_code == 200
    assert duplicate.get_json()["status"] == "duplicate"
    assert phone_dock_client.get("/api/exercise/records").get_json()["totalCount"] == 1
    upload_row = db.get(PhoneDockUpload, upload_row_id)
    assert upload_row is not None and upload_row.raw_json is not None

    # Rotating the key resets PhoneDock's local ledger; re-upload is still a
    # duplicate because deduplication is bound to the user, not to a key row.
    new_token = issue_key(phone_dock_client)
    rotated_duplicate = upload(phone_dock_client, new_token, envelope())
    assert rotated_duplicate.get_json()["status"] == "duplicate"
    assert phone_dock_client.get("/api/exercise/records").get_json()["totalCount"] == 1
    upload_row = db.get(PhoneDockUpload, upload_row_id)
    assert upload_row is not None
    assert upload_row.credential_id != db.scalar(
        sal.select(PhoneDockCredential.id).where(
            PhoneDockCredential.owner == owner,
            PhoneDockCredential.revoked_at_ms.is_(None),
        )
    )
    original_credential = db.get(PhoneDockCredential, upload_row.credential_id)
    assert original_credential is not None
    assert original_credential.owner == owner
    assert original_credential.revoked_at_ms is not None


def test_deleting_detail_keeps_summary_and_blocks_reimport(
    phone_dock_client: FlaskClient,
):
    token = issue_key(phone_dock_client)
    assert upload(phone_dock_client, token, envelope()).status_code == 200
    record = phone_dock_client.get("/api/exercise/records").get_json()["records"][0]
    track = db.scalar(sal.select(PhoneDockTrack).where(PhoneDockTrack.exercise_record_id == record["id"]))
    assert track is not None
    upload_row = db.get(PhoneDockUpload, track.upload_id)
    assert upload_row is not None
    upload_row_id = upload_row.id
    track_id = track.id

    response = phone_dock_client.delete(f"/api/exercise/records/{record['id']}/track/details")
    assert response.status_code == 200
    assert response.get_json()["status"] == "deleted"
    assert response.get_json()["track"]["hasDetails"] is False
    upload_row = db.get(PhoneDockUpload, upload_row_id)
    track = db.get(PhoneDockTrack, track_id)
    assert upload_row is not None and track is not None
    assert upload_row.raw_json is None
    assert track.details_deleted_at_ms is not None
    assert track.raw_point_count == 2
    assert (
        db.scalar(
            sal.select(sal.func.count(PhoneDockTrackRawPoint.id)).where(PhoneDockTrackRawPoint.track_id == track_id)
        )
        == 0
    )
    assert (
        db.scalar(
            sal.select(sal.func.count(PhoneDockTrackComputedPoint.id)).where(
                PhoneDockTrackComputedPoint.track_id == track_id
            )
        )
        == 0
    )
    assert (
        db.scalar(sal.select(sal.func.count(PhoneDockTrackEvent.id)).where(PhoneDockTrackEvent.track_id == track_id))
        == 0
    )
    assert db.get(ExerciseRecord, record["id"]) is not None
    summary = phone_dock_client.get("/api/exercise/records").get_json()["records"][0]
    assert summary["workload"] == "2.02km"
    assert summary["hasTrack"] is True
    assert summary["trackDetailsAvailable"] is False

    again = upload(phone_dock_client, token, envelope())
    assert again.status_code == 200
    assert again.get_json()["status"] == "duplicate"
    upload_row = db.get(PhoneDockUpload, upload_row_id)
    track = db.get(PhoneDockTrack, track_id)
    assert upload_row is not None and track is not None
    assert upload_row.raw_json is None
    assert track.details_deleted_at_ms is not None
    assert (
        db.scalar(
            sal.select(sal.func.count(PhoneDockTrackRawPoint.id)).where(PhoneDockTrackRawPoint.track_id == track_id)
        )
        == 0
    )

    repeated = phone_dock_client.delete(f"/api/exercise/records/{record['id']}/track/details")
    assert repeated.status_code == 200
    assert repeated.get_json()["status"] == "already_deleted"


def test_upload_protocol_validation_and_authentication(phone_dock_client: FlaskClient):
    assert phone_dock_client.get(UPLOAD_PATH).status_code == 405
    assert upload(phone_dock_client, "bad", envelope()).status_code == 401
    token = issue_key(phone_dock_client)
    assert upload(phone_dock_client, token, envelope(revision=2)).status_code == 422
    assert upload(phone_dock_client, token, envelope(), encoding=None).status_code == 415
    assert upload(phone_dock_client, token, envelope(), encoding="br").status_code == 415

    bad_bytes = phone_dock_client.post(
        UPLOAD_PATH,
        data=b"not gzip",
        headers={"Authorization": f"Bearer {token}", "Content-Encoding": "gzip"},
    )
    assert bad_bytes.status_code == 422

    invalid = envelope()
    invalid["data"]["session"]["distanceM"] = -1
    assert upload(phone_dock_client, token, invalid).status_code == 422
    assert phone_dock_client.get("/api/exercise/records").get_json()["totalCount"] == 0

    # Same upload ID in another owner's account is independent.
    original_owner = owner_of(phone_dock_client)
    with phone_dock_client.session_transaction() as session:
        session["username"] = f"pd_{uuid4().hex[:12]}"
    other_token = issue_key(phone_dock_client)
    assert upload(phone_dock_client, other_token, envelope()).status_code == 200
    with phone_dock_client.session_transaction() as session:
        session["username"] = original_owner
    assert upload(phone_dock_client, token, envelope()).status_code == 200


def test_activity_classification_boundary_and_workload_format():
    run = validate_track_document(make_track(active_duration_ms=600_000, distance_m=2000.0, average_pace=300.0))
    assert classify_activity(run) == "跑步"
    brisk_walk = validate_track_document(make_track(average_pace=300.01))
    assert classify_activity(brisk_walk) == "快走"
    brisk_walk = validate_track_document(make_track(average_pace=600.0))
    assert classify_activity(brisk_walk) == "快走"
    walk = validate_track_document(make_track(average_pace=600.01))
    assert classify_activity(walk) == "走路"
    unknown = validate_track_document(make_track(distance_m=0.0, average_pace=None))
    assert classify_activity(unknown) == "轨迹运动"

    computed = validate_track_document(make_track(distance_m=850.0, average_pace=None))
    assert classify_activity(computed) == "走路"
    computed_brisk_walk = validate_track_document(make_track(distance_m=1000.0, average_pace=None))
    assert classify_activity(computed_brisk_walk) == "快走"
    assert format_distance_workload(850.0) == "0.85km"


def test_upload_limits_reject_compressed_and_expanded_payloads(phone_dock_client: FlaskClient, monkeypatch):
    token = issue_key(phone_dock_client)
    monkeypatch.setattr(phone_dock_view, "MAX_COMPRESSED_BYTES", 100)
    assert upload(phone_dock_client, token, envelope()).status_code == 413

    monkeypatch.setattr(phone_dock_view, "MAX_COMPRESSED_BYTES", 16 * 1024 * 1024)
    monkeypatch.setattr(phone_dock_view, "MAX_DECOMPRESSED_BYTES", 10)
    assert upload(phone_dock_client, token, envelope()).status_code == 413
