from flask import Blueprint, jsonify, make_response, request

from app import item_manager
from app.models.exception import NoteVersionConflictException
from app.views.authority import authority_check
from app.views.tool import get_xid_from_request

note_bp = Blueprint('note', __name__)


@note_bp.post('/api/note/content')
@authority_check()
def note_content(owner: str):
    nid = get_xid_from_request()
    return item_manager.get_note(nid, owner=owner)


@note_bp.post('/api/note/update')
@authority_check()
def note_update(owner: str):
    nid = get_xid_from_request()
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return make_response(jsonify({"success": False, "message": "请求内容必须为 JSON 对象"}), 400)

    content = data.get("content")
    base_version = data.get("baseVersion")
    if not isinstance(content, str):
        return make_response(jsonify({"success": False, "message": "便签正文必须为文本"}), 400)
    if isinstance(base_version, bool) or not isinstance(base_version, int) or base_version < 1:
        return make_response(jsonify({"success": False, "message": "缺少有效的便签版本号"}), 400)

    try:
        version = item_manager.update_note(
            nid,
            owner=owner,
            content=content,
            base_version=base_version,
        )
    except NoteVersionConflictException:
        return make_response(
            jsonify(
                {
                    "success": False,
                    "code": "NOTE_VERSION_CONFLICT",
                    "message": "便签已被其他页面或设备更新，请刷新后再编辑",
                }
            ),
            409,
        )
    return {"success": True, "version": version}
