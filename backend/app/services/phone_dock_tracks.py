"""Validation, bounded decoding and storage for PhoneDock track uploads."""

from __future__ import annotations

import json
import math
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sal
from sqlalchemy.exc import IntegrityError

from app.models.exercise import ExerciseRecord, ExerciseStatus
from app.models.phone_dock import (
    PhoneDockTrack,
    PhoneDockTrackComputedPoint,
    PhoneDockTrackEvent,
    PhoneDockTrackRawPoint,
    PhoneDockUpload,
)

TRACK_KIND = "track"
TRACK_FORMAT = "phonedock-track"
TRACK_VERSION = 1
SUPPORTED_REVISION = 1
MAX_RAW_POINTS = 200_000
MAX_EVENTS = 20_000
MAX_SHAPE_POINTS_PER_SEGMENT = 600
ACTIVITY_FALLBACK = "轨迹运动"
RUN_PACE_THRESHOLD_SEC_PER_KM = 300.0
BRISK_WALK_PACE_THRESHOLD_SEC_PER_KM = 600.0


class PhoneDockValidationError(ValueError):
    pass


def _mapping(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise PhoneDockValidationError(f"{field} 必须为对象")
    return value


def _list(value: Any, field: str) -> list:
    if not isinstance(value, list):
        raise PhoneDockValidationError(f"{field} 必须为数组")
    return value


def _int(value: Any, field: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PhoneDockValidationError(f"{field} 必须为整数")
    if minimum is not None and value < minimum:
        raise PhoneDockValidationError(f"{field} 不能小于 {minimum}")
    return value


def _number(
    value: Any,
    field: str,
    *,
    nullable: bool = False,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PhoneDockValidationError(f"{field} 必须为数字")
    result = float(value)
    if not math.isfinite(result):
        raise PhoneDockValidationError(f"{field} 必须为有限数字")
    if minimum is not None and result < minimum:
        raise PhoneDockValidationError(f"{field} 不能小于 {minimum}")
    if maximum is not None and result > maximum:
        raise PhoneDockValidationError(f"{field} 不能大于 {maximum}")
    return result


def _text(value: Any, field: str, *, max_length: int | None = None) -> str:
    if not isinstance(value, str):
        raise PhoneDockValidationError(f"{field} 必须为文本")
    if max_length is not None and len(value) > max_length:
        raise PhoneDockValidationError(f"{field} 过长")
    return value


def _bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise PhoneDockValidationError(f"{field} 必须为布尔值")
    return value


def parse_upload_envelope(payload: Any) -> tuple[str, int, dict]:
    """Validate the PhoneDock envelope before the track document is examined."""
    envelope = _mapping(payload, "请求体")
    if _int(envelope.get("protocol"), "protocol") != 1:
        raise PhoneDockValidationError("不支持的 protocol")
    if envelope.get("kind") != TRACK_KIND:
        raise PhoneDockValidationError("不支持的 kind")
    raw_id = _text(envelope.get("id"), "id")
    try:
        upload_id = str(uuid.UUID(raw_id))
    except (ValueError, AttributeError) as exc:
        raise PhoneDockValidationError("id 必须为 UUID") from exc
    if upload_id != raw_id:
        raise PhoneDockValidationError("id 必须为小写且不带装饰的标准 UUID")
    revision = _int(envelope.get("revision"), "revision", minimum=1)
    if revision != SUPPORTED_REVISION:
        raise PhoneDockValidationError("当前服务只支持 revision=1")
    data = _mapping(envelope.get("data"), "data")
    return upload_id, revision, data


@dataclass(frozen=True)
class ValidatedTrack:
    exported_at_ms: int
    algorithm_version: int
    source_session_id: int
    started_at_ms: int
    ended_at_ms: int
    active_duration_ms: int
    distance_m: float
    average_pace_sec_per_km: float | None
    raw_points: list[dict]
    computed_points: list[dict]
    events: list[dict]


def validate_track_document(data: Any) -> ValidatedTrack:
    document = _mapping(data, "data")
    if document.get("format") != TRACK_FORMAT:
        raise PhoneDockValidationError("不支持的轨迹 format")
    if _int(document.get("version"), "version") != TRACK_VERSION:
        raise PhoneDockValidationError("不支持的轨迹 version")
    if document.get("coordinateSystem") != "WGS84":
        raise PhoneDockValidationError("坐标系统必须为 WGS84")
    units = _mapping(document.get("units"), "units")
    expected_units = {"distance": "m", "speed": "m/s", "pace": "s/km", "time": "ms"}
    if any(units.get(key) != value for key, value in expected_units.items()):
        raise PhoneDockValidationError("轨迹单位不符合 PhoneDock v1")

    exported_at_ms = _int(document.get("exportedAtMs"), "exportedAtMs", minimum=0)
    algorithm_version = _int(document.get("algorithmVersion"), "algorithmVersion", minimum=1)
    session = _mapping(document.get("session"), "session")
    source_session_id = _int(session.get("id"), "session.id", minimum=0)
    started_at_ms = _int(session.get("startedAtMs"), "session.startedAtMs", minimum=0)
    ended_at_ms = _int(session.get("endedAtMs"), "session.endedAtMs", minimum=0)
    if ended_at_ms < started_at_ms:
        raise PhoneDockValidationError("session.endedAtMs 不能早于 startedAtMs")
    active_duration_ms = _int(session.get("activeDurationMs"), "session.activeDurationMs", minimum=0)
    distance_m = _number(session.get("distanceM"), "session.distanceM", minimum=0)
    assert distance_m is not None
    average_pace = _number(
        session.get("averagePaceSecPerKm"),
        "session.averagePaceSecPerKm",
        nullable=True,
        minimum=0,
    )

    raw_events = _list(document.get("events"), "events")
    raw_points = _list(document.get("rawPoints"), "rawPoints")
    raw_computed = _list(document.get("computedPoints"), "computedPoints")
    if len(raw_events) > MAX_EVENTS:
        raise PhoneDockValidationError("事件数量超过限制")
    if len(raw_points) > MAX_RAW_POINTS or len(raw_computed) > MAX_RAW_POINTS:
        raise PhoneDockValidationError("轨迹点数量超过限制")

    events: list[dict] = []
    for index, item in enumerate(raw_events):
        event = _mapping(item, f"events[{index}]")
        event_type = _text(event.get("type"), f"events[{index}].type", max_length=16)
        if event_type not in {"start", "pause", "resume", "end"}:
            raise PhoneDockValidationError(f"events[{index}].type 无效")
        events.append(
            {
                "seq": index,
                "time_ms": _int(event.get("timeMs"), f"events[{index}].timeMs"),
                "elapsed_realtime_ns": _int(
                    event.get("elapsedRealtimeNanos"),
                    f"events[{index}].elapsedRealtimeNanos",
                ),
                "type": event_type,
            }
        )

    points: list[dict] = []
    seqs: set[int] = set()
    for index, item in enumerate(raw_points):
        point = _mapping(item, f"rawPoints[{index}]")
        prefix = f"rawPoints[{index}]"
        seq = _int(point.get("seq"), f"{prefix}.seq", minimum=0)
        if seq in seqs:
            raise PhoneDockValidationError("rawPoints.seq 不能重复")
        seqs.add(seq)
        points.append(
            {
                "seq": seq,
                "time_ms": _int(point.get("timeMs"), f"{prefix}.timeMs"),
                "received_at_ms": _int(point.get("receivedAtMs"), f"{prefix}.receivedAtMs"),
                "elapsed_realtime_ns": _int(point.get("elapsedRealtimeNanos"), f"{prefix}.elapsedRealtimeNanos"),
                "latitude": _number(point.get("latitude"), f"{prefix}.latitude", minimum=-90, maximum=90),
                "longitude": _number(point.get("longitude"), f"{prefix}.longitude", minimum=-180, maximum=180),
                "accuracy_m": _number(point.get("accuracyM"), f"{prefix}.accuracyM", minimum=0),
                "altitude_m": _number(point.get("altitudeM"), f"{prefix}.altitudeM", nullable=True),
                "vertical_accuracy_m": _number(
                    point.get("verticalAccuracyM"),
                    f"{prefix}.verticalAccuracyM",
                    nullable=True,
                    minimum=0,
                ),
                "speed_mps": _number(point.get("speedMps"), f"{prefix}.speedMps", nullable=True, minimum=0),
                "speed_accuracy_mps": _number(
                    point.get("speedAccuracyMps"),
                    f"{prefix}.speedAccuracyMps",
                    nullable=True,
                    minimum=0,
                ),
                "bearing_deg": _number(point.get("bearingDeg"), f"{prefix}.bearingDeg", nullable=True),
                "bearing_accuracy_deg": _number(
                    point.get("bearingAccuracyDeg"),
                    f"{prefix}.bearingAccuracyDeg",
                    nullable=True,
                    minimum=0,
                ),
                "provider": _text(point.get("provider"), f"{prefix}.provider", max_length=32),
                "is_mock": _bool(point.get("isMock"), f"{prefix}.isMock"),
            }
        )

    computed: list[dict] = []
    raw_indices: set[int] = set()
    for index, item in enumerate(raw_computed):
        point = _mapping(item, f"computedPoints[{index}]")
        prefix = f"computedPoints[{index}]"
        raw_index = _int(point.get("rawIndex"), f"{prefix}.rawIndex", minimum=0)
        if raw_index in raw_indices:
            raise PhoneDockValidationError("computedPoints.rawIndex 不能重复")
        if raw_index not in seqs:
            raise PhoneDockValidationError("computedPoints.rawIndex 引用了不存在的原始点")
        raw_indices.add(raw_index)
        state = _text(point.get("state"), f"{prefix}.state", max_length=16)
        if state not in {"unknown", "moving", "stationary"}:
            raise PhoneDockValidationError(f"{prefix}.state 无效")
        computed.append(
            {
                "raw_index": raw_index,
                "accepted": _bool(point.get("accepted"), f"{prefix}.accepted"),
                "rejection": (
                    _text(point["rejection"], f"{prefix}.rejection", max_length=32)
                    if point.get("rejection") is not None
                    else None
                ),
                "segment": (
                    _int(point["segment"], f"{prefix}.segment", minimum=0) if point.get("segment") is not None else None
                ),
                "latitude": _number(
                    point.get("latitude"),
                    f"{prefix}.latitude",
                    nullable=True,
                    minimum=-90,
                    maximum=90,
                ),
                "longitude": _number(
                    point.get("longitude"),
                    f"{prefix}.longitude",
                    nullable=True,
                    minimum=-180,
                    maximum=180,
                ),
                "cumulative_distance_m": _number(
                    point.get("cumulativeDistanceM"),
                    f"{prefix}.cumulativeDistanceM",
                    minimum=0,
                ),
                "smoothed_speed_mps": _number(
                    point.get("smoothedSpeedMps"),
                    f"{prefix}.smoothedSpeedMps",
                    nullable=True,
                    minimum=0,
                ),
                "pace_sec_per_km": _number(
                    point.get("paceSecPerKm"),
                    f"{prefix}.paceSecPerKm",
                    nullable=True,
                    minimum=0,
                ),
                "state": state,
            }
        )
    if raw_indices != seqs:
        raise PhoneDockValidationError("每个原始点必须有一条对应的派生结果")

    return ValidatedTrack(
        exported_at_ms=exported_at_ms,
        algorithm_version=algorithm_version,
        source_session_id=source_session_id,
        started_at_ms=started_at_ms,
        ended_at_ms=ended_at_ms,
        active_duration_ms=active_duration_ms,
        distance_m=distance_m,
        average_pace_sec_per_km=average_pace,
        raw_points=points,
        computed_points=computed,
        events=events,
    )


def classify_activity(track: ValidatedTrack) -> str:
    pace = track.average_pace_sec_per_km
    if pace is None and track.distance_m > 0:
        pace = track.active_duration_ms / track.distance_m
    if pace is None:
        return ACTIVITY_FALLBACK
    if pace <= RUN_PACE_THRESHOLD_SEC_PER_KM:
        return "跑步"
    if pace <= BRISK_WALK_PACE_THRESHOLD_SEC_PER_KM:
        return "快走"
    return "走路"


def format_distance_workload(distance_m: float) -> str:
    return f"{distance_m / 1000:.2f}km"


class PhoneDockTrackManager:
    def __init__(self, db, time_ms: Callable[[], int] | None = None):
        self.db = db
        self.time_ms = time_ms or (lambda: time.time_ns() // 1_000_000)

    def find_upload(self, owner: str, kind: str, upload_id: str, revision: int) -> PhoneDockUpload | None:
        stmt = sal.select(PhoneDockUpload).where(
            PhoneDockUpload.owner == owner,
            PhoneDockUpload.kind == kind,
            PhoneDockUpload.upload_id == upload_id,
            PhoneDockUpload.revision == revision,
        )
        return self.db.scalar(stmt)

    def import_track(
        self,
        owner: str,
        credential_id: int,
        upload_id: str,
        track: ValidatedTrack,
        original_data: dict,
    ) -> str:
        """Store one accepted track atomically, or return ``duplicate``."""
        if self.find_upload(owner, TRACK_KIND, upload_id, SUPPORTED_REVISION) is not None:
            return "duplicate"

        now_ms = self.time_ms()
        start_time = datetime.fromtimestamp(track.started_at_ms / 1000)
        end_time = datetime.fromtimestamp(track.ended_at_ms / 1000)
        try:
            upload = PhoneDockUpload(
                owner=owner,
                credential_id=credential_id,
                kind=TRACK_KIND,
                upload_id=upload_id,
                revision=SUPPORTED_REVISION,
                received_at_ms=now_ms,
                raw_json=json.dumps(original_data, ensure_ascii=False, separators=(",", ":")),
            )
            self.db.add(upload)
            self.db.flush()

            exercise = ExerciseRecord(
                owner=owner,
                activity=classify_activity(track),
                start_time=start_time,
                end_time=end_time,
                duration_seconds=track.active_duration_ms // 1000,
                workload=format_distance_workload(track.distance_m),
                note="",
                status=ExerciseStatus.Completed,
            )
            self.db.add(exercise)
            self.db.flush()

            stored_track = PhoneDockTrack(
                upload_id=upload.id,
                exercise_record_id=exercise.id,
                exported_at_ms=track.exported_at_ms,
                algorithm_version=track.algorithm_version,
                source_session_id=track.source_session_id,
                started_at_ms=track.started_at_ms,
                ended_at_ms=track.ended_at_ms,
                active_duration_ms=track.active_duration_ms,
                distance_m=track.distance_m,
                average_pace_sec_per_km=track.average_pace_sec_per_km,
                raw_point_count=len(track.raw_points),
                computed_point_count=len(track.computed_points),
                event_count=len(track.events),
                created_at_ms=now_ms,
            )
            self.db.add(stored_track)
            self.db.flush()

            self.db.add_all([PhoneDockTrackRawPoint(track_id=stored_track.id, **point) for point in track.raw_points])
            self.db.add_all(
                [PhoneDockTrackComputedPoint(track_id=stored_track.id, **point) for point in track.computed_points]
            )
            self.db.add_all([PhoneDockTrackEvent(track_id=stored_track.id, **event) for event in track.events])
            self.db.commit()
            return "accepted"
        except IntegrityError:
            self.db.rollback()
            if self.find_upload(owner, TRACK_KIND, upload_id, SUPPORTED_REVISION) is not None:
                return "duplicate"
            raise
        except Exception:
            self.db.rollback()
            raise

    def annotate_exercises(self, owner: str, rows: list[dict]) -> None:
        ids = [row["id"] for row in rows if isinstance(row.get("id"), int)]
        if not ids:
            return
        tracks = self.db.execute(
            sal.select(PhoneDockTrack.exercise_record_id, PhoneDockTrack.id, PhoneDockTrack.details_deleted_at_ms)
            .join(PhoneDockUpload, PhoneDockUpload.id == PhoneDockTrack.upload_id)
            .where(
                PhoneDockUpload.owner == owner,
                PhoneDockTrack.exercise_record_id.in_(ids),
            )
        ).all()
        by_exercise = {exercise_id: (track_id, deleted_at) for exercise_id, track_id, deleted_at in tracks}
        for row in rows:
            track_info = by_exercise.get(row["id"])
            if track_info is None:
                row["hasTrack"] = False
                row["trackId"] = None
                row["trackDetailsAvailable"] = False
            else:
                row["hasTrack"] = True
                row["trackId"] = track_info[0]
                row["trackDetailsAvailable"] = track_info[1] is None

    def get_detail(self, owner: str, exercise_record_id: int) -> dict | None:
        row = self.db.execute(
            sal.select(PhoneDockTrack, PhoneDockUpload)
            .join(PhoneDockUpload, PhoneDockUpload.id == PhoneDockTrack.upload_id)
            .where(
                PhoneDockTrack.exercise_record_id == exercise_record_id,
                PhoneDockUpload.owner == owner,
            )
        ).first()
        if row is None:
            return None
        track, upload = row
        has_details = track.details_deleted_at_ms is None
        return {
            "id": track.id,
            "uploadId": upload.upload_id,
            "revision": upload.revision,
            "receivedAtMs": upload.received_at_ms,
            "exportedAtMs": track.exported_at_ms,
            "algorithmVersion": track.algorithm_version,
            "startedAtMs": track.started_at_ms,
            "endedAtMs": track.ended_at_ms,
            "activeDurationMs": track.active_duration_ms,
            "distanceM": track.distance_m,
            "averagePaceSecPerKm": track.average_pace_sec_per_km,
            "rawPointCount": track.raw_point_count,
            "computedPointCount": track.computed_point_count,
            "eventCount": track.event_count,
            "hasDetails": has_details,
            "hasRawData": upload.raw_json is not None,
            "detailsDeletedAtMs": track.details_deleted_at_ms,
            "shapeSegments": self._shape_segments(track.id) if has_details else [],
        }

    def delete_details(self, owner: str, exercise_record_id: int) -> str:
        row = self.db.execute(
            sal.select(PhoneDockTrack, PhoneDockUpload)
            .join(PhoneDockUpload, PhoneDockUpload.id == PhoneDockTrack.upload_id)
            .where(
                PhoneDockTrack.exercise_record_id == exercise_record_id,
                PhoneDockUpload.owner == owner,
            )
        ).first()
        if row is None:
            return "not_found"
        track, upload = row
        if track.details_deleted_at_ms is not None:
            return "already_deleted"

        now_ms = self.time_ms()
        for model in (PhoneDockTrackRawPoint, PhoneDockTrackComputedPoint, PhoneDockTrackEvent):
            self.db.execute(sal.delete(model).where(model.track_id == track.id))
        upload.raw_json = None
        upload.raw_deleted_at_ms = now_ms
        track.details_deleted_at_ms = now_ms
        self.db.commit()
        return "deleted"

    def _shape_segments(self, track_id: int) -> list[list[list[float]]]:
        points = self.db.execute(
            sal.select(
                PhoneDockTrackComputedPoint.segment,
                PhoneDockTrackComputedPoint.latitude,
                PhoneDockTrackComputedPoint.longitude,
            )
            .where(
                PhoneDockTrackComputedPoint.track_id == track_id,
                PhoneDockTrackComputedPoint.accepted.is_(True),
                PhoneDockTrackComputedPoint.latitude.is_not(None),
                PhoneDockTrackComputedPoint.longitude.is_not(None),
            )
            .order_by(PhoneDockTrackComputedPoint.raw_index.asc())
        ).all()
        grouped: dict[int, list[tuple[float, float]]] = {}
        for segment, latitude, longitude in points:
            if latitude is None or longitude is None or segment is None:
                continue
            grouped.setdefault(segment, []).append((float(latitude), float(longitude)))
        return self._normalise_segments(grouped)

    @staticmethod
    def _normalise_segments(grouped: dict[int, list[tuple[float, float]]]) -> list[list[list[float]]]:
        valid = {segment: points for segment, points in grouped.items() if len(points) >= 2}
        all_points = [point for points in valid.values() for point in points]
        if not all_points:
            return []
        mean_latitude = sum(point[0] for point in all_points) / len(all_points)
        latitude_scale = max(0.01, math.cos(math.radians(mean_latitude)))
        projected = {
            segment: [(longitude * latitude_scale, latitude) for latitude, longitude in points]
            for segment, points in valid.items()
        }
        xs = [point[0] for points in projected.values() for point in points]
        ys = [point[1] for points in projected.values() for point in points]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        width = max(max_x - min_x, 1e-9)
        height = max(max_y - min_y, 1e-9)
        result: list[list[list[float]]] = []
        for segment in sorted(projected):
            points = projected[segment]
            if len(points) > MAX_SHAPE_POINTS_PER_SEGMENT:
                step = (len(points) - 1) / (MAX_SHAPE_POINTS_PER_SEGMENT - 1)
                points = [points[round(index * step)] for index in range(MAX_SHAPE_POINTS_PER_SEGMENT)]
            result.append(
                [
                    [
                        round((x - min_x) / width * 100, 2),
                        round((max_y - y) / height * 100, 2),
                    ]
                    for x, y in points
                ]
            )
        return result
