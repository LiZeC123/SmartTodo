from __future__ import annotations

import gzip
import io
import json
import zlib

from flask import Blueprint, Response, jsonify, make_response, request

from app import phone_dock_credential_manager, phone_dock_track_manager
from app.services.phone_dock_tracks import (
    PhoneDockValidationError,
    parse_upload_envelope,
    validate_track_document,
)
from app.views.authority import authority_check

phone_dock_bp = Blueprint("phone_dock", __name__)

MAX_COMPRESSED_BYTES = 16 * 1024 * 1024
MAX_DECOMPRESSED_BYTES = 64 * 1024 * 1024
UPLOAD_PATH = "/api/integrations/phonedock/uploads"


def _failure(message: str, status: int) -> Response:
    return make_response(jsonify({"status": "rejected", "message": message}), status)


def _unauthorized() -> Response:
    response = _failure("上传密钥无效或已注销", 401)
    response.headers["WWW-Authenticate"] = "Bearer"
    return response


def _bearer_token() -> str | None:
    value = request.headers.get("Authorization", "")
    scheme, separator, token = value.partition(" ")
    if not separator or scheme.lower() != "bearer":
        return None
    token = token.strip()
    if not token or any(character.isspace() for character in token):
        return None
    return token


def _read_limited_body() -> bytes | None:
    length = request.content_length
    if length is not None and length > MAX_COMPRESSED_BYTES:
        return None
    body = bytearray()
    while True:
        chunk = request.stream.read(64 * 1024)
        if not chunk:
            break
        body.extend(chunk)
        if len(body) > MAX_COMPRESSED_BYTES:
            return None
    return bytes(body)


class _GzipDecodeError(ValueError):
    pass


class _GzipTooLargeError(ValueError):
    pass


def _decode_gzip(body: bytes) -> bytes:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(body), mode="rb") as compressed:
            decoded = compressed.read(MAX_DECOMPRESSED_BYTES + 1)
    except (OSError, EOFError, zlib.error):
        raise _GzipDecodeError from None
    if len(decoded) > MAX_DECOMPRESSED_BYTES:
        raise _GzipTooLargeError
    return decoded


def _reject_constants(value: str):
    raise ValueError(f"不支持的 JSON 常量: {value}")


@phone_dock_bp.get("/api/settings/phonedock")
@authority_check()
def phone_dock_settings(owner: str):
    return {
        "success": True,
        **phone_dock_credential_manager.get_status(owner),
        "uploadPath": UPLOAD_PATH,
    }


@phone_dock_bp.post("/api/settings/phonedock/sk")
@authority_check()
def phone_dock_generate_key(owner: str):
    key, credential = phone_dock_credential_manager.rotate(owner)
    response = make_response(
        jsonify(
            {
                "success": True,
                "hasActive": True,
                "sk": key,
                "keyHint": credential.token_hint,
                "createdAtMs": credential.created_at_ms,
                "uploadPath": UPLOAD_PATH,
            }
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@phone_dock_bp.delete("/api/settings/phonedock/sk")
@authority_check()
def phone_dock_revoke_key(owner: str):
    phone_dock_credential_manager.revoke(owner)
    return {
        "success": True,
        **phone_dock_credential_manager.get_status(owner),
        "uploadPath": UPLOAD_PATH,
    }


@phone_dock_bp.post(UPLOAD_PATH)
def upload_phone_dock_track():
    token = _bearer_token()
    credential = phone_dock_credential_manager.authenticate(token) if token else None
    if credential is None:
        return _unauthorized()

    if request.headers.get("Content-Encoding", "").strip().lower() != "gzip":
        return _failure("只支持 gzip 编码的请求体", 415)

    compressed = _read_limited_body()
    if compressed is None:
        return _failure("上传内容超过大小限制", 413)
    try:
        decoded = _decode_gzip(compressed)
    except _GzipTooLargeError:
        return _failure("解压后的上传内容超过大小限制", 413)
    except _GzipDecodeError:
        return _failure("gzip 数据无效", 422)
    try:
        text = decoded.decode("utf-8")
        payload = json.loads(text, parse_constant=_reject_constants)
    except (UnicodeDecodeError, ValueError):
        return _failure("请求体不是有效的 UTF-8 JSON", 422)

    try:
        upload_id, revision, data = parse_upload_envelope(payload)
    except PhoneDockValidationError as exc:
        return _failure(str(exc), 422)

    existing = phone_dock_track_manager.find_upload(credential.owner, "track", upload_id, revision)
    if existing is not None:
        return {"status": "duplicate", "id": upload_id, "revision": revision}

    try:
        track = validate_track_document(data)
    except PhoneDockValidationError as exc:
        return _failure(str(exc), 422)

    status = phone_dock_track_manager.import_track(
        credential.owner,
        credential.id,
        upload_id,
        track,
        data,
    )
    return {"status": status, "id": upload_id, "revision": revision}
