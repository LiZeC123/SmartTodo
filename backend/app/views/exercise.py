from flask import Blueprint, Response, jsonify, make_response, request

from app import clock_service, exercise_manager, phone_dock_track_manager
from app.models.exercise import ExerciseStatus
from app.services.exercise_manager import DEFAULT_RECORD_PAGE_SIZE
from app.views.authority import authority_check

exercise_bp = Blueprint("exercise", __name__)


def _failure(message: str, status: int = 400) -> Response:
    return make_response(jsonify({"success": False, "message": message}), status)


def _mutation_success(owner: str) -> dict:
    return {
        "success": True,
        "state": exercise_manager.get_state(owner),
        "snapshot": clock_service.snapshot(owner),
    }


def _clock_conflict(message: str, owner: str) -> Response:
    return make_response(
        jsonify(
            {
                "success": False,
                "message": message,
                "snapshot": clock_service.snapshot(owner),
            }
        ),
        409,
    )


@exercise_bp.get("/api/exercise/state")
@authority_check()
def get_state(owner: str):
    return exercise_manager.get_state(owner)


@exercise_bp.get("/api/exercise/records")
@authority_check()
def get_records(owner: str):
    try:
        offset = int(request.args.get("offset", 0))
        limit = int(request.args.get("limit", DEFAULT_RECORD_PAGE_SIZE))
    except (TypeError, ValueError):
        return _failure("分页参数必须为整数")

    page, message = exercise_manager.list_completed_records(owner, offset=offset, limit=limit)
    if page is None:
        return _failure(message)
    phone_dock_track_manager.annotate_exercises(owner, page["records"])
    return page


@exercise_bp.get("/api/exercise/records/<int:record_id>/track")
@authority_check()
def get_track_detail(owner: str, record_id: int):
    record = exercise_manager.get_record(owner, record_id)
    if record is None:
        return _failure("未找到对应的运动记录", 404)
    track = phone_dock_track_manager.get_detail(owner, record_id)
    if track is None:
        return _failure("该运动记录没有 PhoneDock 轨迹详情", 404)
    return {"success": True, "record": exercise_manager.to_dict(record), "track": track}


@exercise_bp.delete("/api/exercise/records/<int:record_id>/track/details")
@authority_check()
def delete_track_details(owner: str, record_id: int):
    status = phone_dock_track_manager.delete_details(owner, record_id)
    if status == "not_found":
        return _failure("未找到对应的 PhoneDock 轨迹", 404)
    track = phone_dock_track_manager.get_detail(owner, record_id)
    return {"success": True, "status": status, "track": track}


@exercise_bp.post("/api/exercise/start")
@authority_check()
def start_exercise(owner: str):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}

    active = exercise_manager.get_active(owner)
    if active is not None:
        return _clock_conflict(f"启动失败: 已有进行中的运动[{active.activity}]", owner)

    activity = data.get("activity")
    if not isinstance(activity, str):
        return _failure("运动类型必须为文本")

    record, message = exercise_manager.start_exercise(activity, owner)
    if record is None:
        active = exercise_manager.get_active(owner)
        if active is not None:
            return _clock_conflict(f"启动失败: 已有进行中的运动[{active.activity}]", owner)
        active_clock = clock_service.snapshot(owner)["active"]
        if active_clock is not None:
            return _clock_conflict(message or "启动失败: 当前存在其他活动时钟", owner)
        return _failure(message or "启动失败")
    return _mutation_success(owner)


@exercise_bp.post("/api/exercise/records/<int:record_id>/finish")
@authority_check()
def finish_exercise(owner: str, record_id: int):
    record = exercise_manager.get_record(owner, record_id)
    if record is None:
        return _failure("未找到对应的运动记录", 404)
    if record.status != ExerciseStatus.Active:
        return _clock_conflict("该运动记录已经结束", owner)

    finished, message = exercise_manager.finish_exercise(owner, record_id=record_id)
    if finished is None:
        return _clock_conflict(message or "该运动记录已经结束", owner)
    return _mutation_success(owner)
