"""Reader endpoint: POST /api/scan/ with header X-Reader-Token and JSON {"uid": "..."}."""
import json

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .scanning import process_scan

MAX_BODY_BYTES = 2048
MAX_UID_LENGTH = 64


def _extract_uid(request: HttpRequest) -> str | None:
    if len(request.body) > MAX_BODY_BYTES:
        return None
    charset = request.content_params.get("charset")
    if request.content_type != "application/json" or (
        charset and charset.lower() not in ("utf-8", "utf8")
    ):
        return None
    try:
        data = json.loads((request.body or b"{}").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    uid = data.get("uid") if isinstance(data, dict) else None
    if not isinstance(uid, str) or not uid.strip() or len(uid) > MAX_UID_LENGTH:
        return None
    return uid


def _error(code: str, message: str, status: int) -> JsonResponse:
    return JsonResponse(
        {"error": {"code": code, "message": message, "details": []}},
        status=status,
        content_type="application/json; charset=utf-8",
    )


@csrf_exempt  # machine client authenticated by device token, no browser session
def scan(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return _error("method_not_allowed", "Seule la méthode POST est acceptée.", 405)
    token = request.headers.get("X-Reader-Token", "")
    if not token:
        return _error("invalid_reader", "Jeton de lecteur manquant.", 401)
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = MAX_BODY_BYTES + 1
    if declared > MAX_BODY_BYTES:
        return _error("payload_too_large", "Requête trop volumineuse.", 413)
    uid = _extract_uid(request)
    if uid is None:
        return _error("bad_request", "Requête invalide.", 400)
    result = process_scan(token, uid)
    if result.code == "invalid_reader":
        return _error(result.code, result.message, 401)
    if not result.ok:
        return _error(result.code, result.message, 422)
    return JsonResponse(
        {"ok": True, "code": result.code, "message": result.message, "late": result.late},
        content_type="application/json; charset=utf-8",
    )
