from flask import Blueprint, Response, jsonify, make_response, request

from app import weather_manager
from app.views.authority import authority_check

settings_bp = Blueprint("settings", __name__)


def _success(owner: str) -> dict:
    return {"success": True, **weather_manager.get_settings_view(owner)}


def _failure(message: str) -> Response:
    return make_response(jsonify({"success": False, "message": message}), 400)


@settings_bp.get("/api/settings/weather")
@authority_check()
def get_weather_setting(owner: str):
    # get_settings_view only exposes hasApiKey; the key itself is write-only.
    return _success(owner)


@settings_bp.put("/api/settings/weather")
@authority_check()
def save_weather_setting(owner: str):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _failure("请求内容必须为 JSON 对象")
    enabled = data.get("enabled")
    if not isinstance(enabled, bool):
        return _failure("启用状态必须为布尔值")

    view, message = weather_manager.save_setting(
        owner,
        enabled=enabled,
        city_code=data.get("cityCode", ""),
        api_key=data.get("apiKey"),
    )
    if view is None:
        return _failure(message)
    return {"success": True, **view}


@settings_bp.delete("/api/settings/weather")
@authority_check()
def delete_weather_setting(owner: str):
    weather_manager.clear_setting(owner)
    return _success(owner)
