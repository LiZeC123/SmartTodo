from flask import Blueprint, request

from app import clock_service
from app.views.authority import authority_check
from app.views.tool import get_xid_from_request

clock_bp = Blueprint("clock", __name__)


def _command_response(success: bool, message: str, snapshot: dict | None) -> dict:
    return {"success": success, "message": message, "snapshot": snapshot}


@clock_bp.get("/api/clocks/current")
@authority_check()
def get_current_clock(owner: str):
    return clock_service.snapshot(owner)


@clock_bp.post("/api/clocks/tomato/start")
@authority_check()
def start_tomato_clock(owner: str):
    item_id = get_xid_from_request()
    snapshot, message = clock_service.start_tomato(owner, item_id)
    if snapshot is None:
        snapshot = clock_service.snapshot(owner)
    return _command_response(not message, message, snapshot)


@clock_bp.post("/api/clocks/tomato/finish")
@authority_check()
def finish_tomato_clock(owner: str):
    data = request.get_json(silent=True) or {}
    success, message, snapshot = clock_service.finish_tomato(owner, data.get("clockId"))
    return _command_response(success, message, snapshot)


@clock_bp.post("/api/clocks/tomato/cancel")
@authority_check()
def cancel_tomato_clock(owner: str):
    data = request.get_json(silent=True) or {}
    reason = str(data.get("reason") or "").strip()
    if not reason:
        return _command_response(False, "请输入取消原因", clock_service.snapshot(owner))
    success, message, snapshot = clock_service.cancel_tomato(owner, data.get("clockId"), reason)
    return _command_response(success, message, snapshot)


@clock_bp.post("/api/clocks/rhythm/start")
@authority_check()
def start_rhythm_clock(owner: str):
    data = request.get_json(silent=True) or {}
    snapshot, message = clock_service.start_rhythm(
        owner,
        data.get("title", ""),
        data.get("activityMinutes", 45),
        data.get("restMinutes", 10),
        data.get("rounds", 2),
    )
    if snapshot is None:
        snapshot = clock_service.snapshot(owner)
    return _command_response(not message, message, snapshot)


@clock_bp.post("/api/clocks/rhythm/stop")
@authority_check()
def stop_rhythm_clock(owner: str):
    data = request.get_json(silent=True) or {}
    success, message, snapshot = clock_service.stop_rhythm(owner, data.get("clockId"))
    return _command_response(success, message, snapshot)
