from flask import Blueprint, request

from app import clock_coordinator, rhythm_manager
from app.services.rhythm_manager import (
    DEFAULT_ACTIVITY_MINUTES,
    DEFAULT_REST_MINUTES,
    DEFAULT_ROUNDS,
)
from app.views.authority import authority_check

rhythm_bp = Blueprint("rhythm", __name__)


@rhythm_bp.post("/api/rhythm/start")
@authority_check()
def start_rhythm(owner: str):
    data: dict = request.get_json(silent=True) or {}
    state, message = clock_coordinator.start_rhythm_session(
        owner,
        data.get("title", ""),
        data.get("activityMinutes", DEFAULT_ACTIVITY_MINUTES),
        data.get("restMinutes", DEFAULT_REST_MINUTES),
        data.get("rounds", DEFAULT_ROUNDS),
    )
    if state is None:
        return {"success": False, "message": message}
    return {"success": True, "state": state}


@rhythm_bp.get("/api/rhythm/current")
@authority_check()
def get_rhythm(owner: str):
    return rhythm_manager.get_current(owner)


@rhythm_bp.post("/api/rhythm/stop")
@authority_check()
def stop_rhythm(owner: str):
    return rhythm_manager.stop_session(owner)


@rhythm_bp.get("/api/rhythm/recent-names")
@authority_check()
def get_recent_names(owner: str):
    return rhythm_manager.get_recent_names(owner)


@rhythm_bp.get("/api/rhythm/history")
@authority_check()
def get_history(owner: str):
    return rhythm_manager.get_history(owner)
