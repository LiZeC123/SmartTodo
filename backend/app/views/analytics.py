from flask import Blueprint, jsonify, make_response, request

from app import analytics_manager
from app.services.analytics_manager import ALLOWED_DAYS
from app.views.authority import authority_check

analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.get("/api/analytics/overview")
@authority_check()
def analytics_overview(owner: str):
    try:
        days = int(request.args.get("days", 7))
    except (TypeError, ValueError):
        return make_response(jsonify({"message": "统计范围必须为 7 或 30 天"}), 400)
    if days not in ALLOWED_DAYS:
        return make_response(jsonify({"message": "统计范围必须为 7 或 30 天"}), 400)
    return analytics_manager.get_overview(owner, days)
