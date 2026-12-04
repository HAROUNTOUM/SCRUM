"""Reader endpoint: POST /api/scan/ with header X-Reader-Token and JSON {"uid": "..."}."""
import json

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .scanning import process_scan

MAX_BODY_BYTES = 2048
MAX_UID_LENGTH = 64


def _extract_uid(request: HttpRequest) -> str | None:
    if len(request.body) > MAX_BODY_BYTES:
        return None
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (ValueError, UnicodeDecodeError):
            return None
        uid = data.get("uid") if isinstance(data, dict) else None
    else:
        uid = request.POST.get("uid")
    if not isinstance(uid, str) or not uid.strip() or len(uid) > MAX_UID_LENGTH:
        return None
    return uid


@csrf_exempt  # machine client authenticated by device token, no browser session
@require_POST
def scan(request: HttpRequest) -> JsonResponse:
    token = request.headers.get("X-Reader-Token", "")
    if not token:
        return JsonResponse({"ok": False, "code": "invalid_reader", "message": "Jeton de lecteur manquant."}, status=401)
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = MAX_BODY_BYTES + 1
    if declared > MAX_BODY_BYTES:
        return JsonResponse({"ok": False, "code": "bad_request", "message": "Requête trop volumineuse."}, status=413)
    uid = _extract_uid(request)
    if uid is None:
        return JsonResponse({"ok": False, "code": "bad_request", "message": "Requête invalide."}, status=400)
    result = process_scan(token, uid)
    if result.code == "invalid_reader":
        status = 401
    else:
        status = 200 if result.ok else 422
    return JsonResponse(
        {"ok": result.ok, "code": result.code, "message": result.message, "late": result.late}, status=status
    )
